from copy import deepcopy
from datetime import datetime
import hashlib

import pytest

from backend import advice_analysis
from backend.advice_analysis import analyze, bind_review
from backend.business_records import advice_candidates
from backend.domain import SEOUL
from test_api import bank, login, ok, post
from test_business_records import record


@pytest.mark.parametrize("source,methods", [
    ("📨 송금 안내\r\nINV-205에 1,650원, INV-206에 700원을 보냈습니다.", {"explicit-pair"}),
    ("INV-205\n배분액: 1,650원\nINV-206\n이번 배분금액은 700원", {"labelled-block"}),
    ('청구서 번호,배분액(원),청구액\nINV-205,"1,650",3000\nINV-206,700,1000', {"allocation-column"}),
    ('청구서 번호,이번 배분액(원),누적 배분액\nINV-205,"1,650",3000\nINV-206,700,1000', {"allocation-column"}),
    ('청구서 번호,이번 배분액,"메모 | 참고\t권한"\nINV-205,"1,650",확인\nINV-206,700,확인', {"allocation-column"}),
    ('청구서 번호,이번 배분액,누적 배분액\nINV-205,"1,650",3000\nINV-206,700,1000\n합계,"2,350",4000', {"allocation-column"}),
    ('청구서 번호\t과거 정산액\t이번 정산액(원)\nINV-205\t3000\t1650\nINV-206\t1000\t700', {"allocation-column"}),
    ('Invoice ID\tAmount (KRW)\tTax\nINV-205\t1,650원\t150\nINV-206\t700\t0', {"allocation-column"}),
    ('| 청구서 번호 | 배분액 | 청구액 |\n| --- | ---: | ---: |\n| INV-205 | 1,650원 | 3000 |\n| INV-206 | 700원 | 1000 |', {"allocation-column"}),
    ('INV-205 청구액 3,000원 / 배분액 1,650원\nINV-206 청구액 1,000원 / 배분액 700원', {"labelled-amount"}),
    ('INV-205 이전: 배분액 100원 / 이번 배분액 1,650원\nINV-206 기존: 배분액 200원 / 이번 배분액 700원', {"labelled-amount"}),
    ('INV-205\n기존: 배분액 100원\n이번 배분액 1,650원\nINV-206\n이전: 배분액 200원\n이번 배분액 700원', {"labelled-block"}),
])
def test_explicit_evidence_supports_tables_blocks_and_original_unicode_offsets(source, methods):
    result = analyze(source)
    assert result["canApply"] and result["requiresReview"]
    assert [(row["invoiceId"], row["amount"]) for row in result["suggestions"]] == [("INV-205", 1650), ("INV-206", 700)]
    assert {row["method"] for row in result["suggestions"]} == methods
    assert result["offsetUnit"] == "unicode-codepoint"
    for row in result["suggestions"]:
        for field in ("source", "headerSource"):
            if field in row:
                evidence = row[field]
                assert result["sourceText"][evidence["start"]:evidence["end"]] == evidence["quote"]
                assert evidence["lineStart"] <= evidence["lineEnd"]


def test_multiline_csv_quotes_and_preserves_physical_row_evidence():
    source = ('청구서 번호,이번 배분액,메모\r\n'
              'INV-205,"1,650","오전 확인\r\n두 번째 줄"\r\n'
              'INV-206,700,"담당자 확인"')
    result = analyze(source)
    assert result["canApply"]
    first, second = result["suggestions"]
    assert first["amount"] == 1650 and second["amount"] == 700
    evidence = first["source"]
    assert (evidence["lineStart"], evidence["lineEnd"]) == (2, 3)
    assert evidence["quote"] == 'INV-205,"1,650","오전 확인\r\n두 번째 줄"'
    assert source[evidence["start"]:evidence["end"]] == evidence["quote"]
    assert second["source"]["lineStart"] == 4


def test_invalid_table_row_cannot_turn_later_rows_into_free_text():
    source = ('청구서 번호\t이번 배분액\t메모\n'
              '누락\t100원\t담당 확인\n'
              'INV-205\t500원\t입금\nINV-206\t700원\t입금')
    result = analyze(source)
    assert result["canApply"] is False
    assert [warning["code"] for warning in result["warnings"]] == ["unsupported-table-row"]
    assert result["warnings"][0]["source"]["lineStart"] == 2
    assert [row["method"] for row in result["suggestions"]] == ["allocation-column", "allocation-column"]


@pytest.mark.parametrize("footer,code", [
    ("합계\t3000원", "table-total-mismatch"),
    ("합계\t2350원\n합계\t2350원", "unsupported-table-row"),
    ("합계\t2350원\nINV-207\t900원", "unsupported-table-row"),
])
def test_invalid_table_footer_requires_review(footer,code):
    source="청구서 번호\t이번 배분액\nINV-205\t1650원\nINV-206\t700원\n"+footer
    result=analyze(source)
    assert not result["canApply"]
    assert [(row["invoiceId"],row["amount"]) for row in result["suggestions"]]==[("INV-205",1650),("INV-206",700)]
    assert result["warnings"][0]["code"]==code
    assert result["warnings"][0]["source"]["quote"]==source.splitlines()[-1]


@pytest.mark.parametrize("source", [
    '청구서 번호,이번 배분액,메모\nINV-205,1650,"닫히지 않은 메모\nINV-206,700,다음 행',
    '청구서 번호,이번 배분액,메모\nINV-205,1650,"첫 줄\n참고 청구서 INV-999"\nINV-206,700,메모',
    "청구서 번호\t누적 배분액\t과거 정산액\nINV-205\t1650원\t500원\nINV-206\t700원\t200원",
    "청구서 번호\t이번 배분액\t이번 정산액\nINV-205\t1650원\t500원\nINV-206\t700원\t200원",
    "청구서 번호,이번 배분액,메모|청구서 번호|이번 배분액\nINV-205,1650,메모|INV-205|500\nINV-206,700,메모|INV-206|200",
    "이번 안내는 지급하지 않습니다.\nINV-205 500원\nINV-206 700원",
    "조건: 확인되면 지급\nINV-205 500원\nINV-206 700원",
    "예시\nINV-205 500원\nINV-206 700원",
    "INV-205 500원, INV-206 700원은 취소",
    "INV-205와 INV-206에 각각 500원과 700원",
    "INV-205 500원과 100원, INV-206 700원",
    "INV-205 1e5원, INV-206 700원",
    "INV-205 ７50원, INV-206 700원",
    "INV-205 5만500원, INV-206 700원",
    "INV-205 -500원, INV-206 700원",
    "INV-205 −500원, INV-206 700원",
    "INV-205 $500원, INV-206 700원",
    "INV-205 7,00원, INV-206 700원",
    "INV-205 0원, INV-206 700원",
    "INV-205 100,000,001원, INV-206 700원",
    "INV-205 500원\nINV-205 700원",
    "청구서 번호,배분액\nINV-205,1,650\nINV-206,700",
    "청구서 번호,청구액\nINV-205,500\nINV-206,700",
    "청구서 번호,청구액\nINV-205,500원\nINV-206,700원",
    "INV-205 미배분액 500원\nINV-206 미배분액 700원",
    "INV-205 미수금 500원\nINV-206 청구액 700원",
    "INV-205 기존 배분액 500원\nINV-206 이전 배분액 700원",
    "INV-205 기존: 배분액 500원\nINV-206 이전: 배분액 700원",
    "INV-205 기존： 배분액 500원\nINV-206 과거=배분액 700원",
    "INV-205 기배분액 500원\nINV-206 누적배분액 700원",
    "INV-205 지난 배분액 500원\nINV-206 이미: 정산액 700원",
])
def test_ambiguous_conditional_or_unsupported_source_is_never_applied(source):
    result = analyze(source)
    assert advice_candidates(source) == []
    assert result["canApply"] is False and result["warnings"]
    with pytest.raises(ValueError):
        bind_review(source, [{"invoiceId": "INV-205", "amount": 500}, {"invoiceId": "INV-206", "amount": 700}], result["sourceSHA256"])


def test_source_hash_and_selected_amounts_are_bound_and_exclusions_preserved():
    source = "INV-205에 500원\nINV-206에 700원\nINV-207에 100원"
    result = analyze(source)
    targets = [{"invoiceId": "INV-205", "amount": 500}, {"invoiceId": "INV-206", "amount": 700}]
    bound = bind_review(source, targets, result["sourceSHA256"])
    assert bound["sourceSHA256"] == hashlib.sha256(source.encode()).hexdigest()
    assert [row["invoiceId"] for row in bound["notSelected"]] == ["INV-207"]
    changed = deepcopy(targets); changed[0]["amount"] = 400
    with pytest.raises(ValueError): bind_review(source, changed, result["sourceSHA256"])
    with pytest.raises(ValueError): bind_review(source.replace("500", "501"), targets, result["sourceSHA256"])


def test_analyzer_is_owned_read_only_and_read_keys_do_not_cache_old_text(bank):
    owner, other, personal, staff = login(bank, "business"), login(bank, "business", "business-2"), login(bank), login(bank, "staff")
    source = "INV-205에 500원\nINV-206에 700원"
    before = ok(bank, owner, "state")
    for token in (personal, staff): assert post(bank, token, "advice-analyze", {"text": source}).status_code == 403
    first = ok(bank, owner, "advice-analyze", {"text": source}, key="read-only-reused")
    second = ok(bank, owner, "advice-analyze", {"text": source.replace("500", "501")}, key="read-only-reused")
    assert first["sourceSHA256"] != second["sourceSHA256"]
    assert ok(bank, other, "advice-analyze", {"text": source}) == first
    after = ok(bank, owner, "state")
    assert before == after


def test_provenance_survives_registration_batch_approval_and_correction(bank, monkeypatch):
    owner, other = login(bank, "business"), login(bank, "business", "business-2")
    for identifier in ("INV-205", "INV-206"):
        record(bank, owner, "invoice", {"invoiceId": identifier, "customer": "합성 송금 기업", "amount": 1000, "due": "2026-12-31"})
    source = "청구서 번호\t배분액(원)\nINV-205\t500\nINV-206\t700"
    state = ok(bank, owner, "state")
    with monkeypatch.context() as previous:
        previous.setattr(advice_analysis, "VERSION", "explicit-remittance-v1.1")
        analyzed = ok(bank, owner, "advice-analyze", {"text": source})
        data = {"payer": "합성 송금 기업", "amount": 1500, "invoice": "", "receivedDate": datetime.now(SEOUL).date().isoformat(),
                "remittanceAdvice": source, "reviewedAdviceLines": "INV-205=500\nINV-206=700", "adviceSourceSHA256": analyzed["sourceSHA256"]}
        intake = ok(bank, owner, "deposit-preview", data)
    assert intake["adviceReview"]["parserVersion"] == "explicit-remittance-v1.1"
    assert ok(bank, owner, "advice-analyze", {"text": source})["parserVersion"] == advice_analysis.VERSION
    assert intake["adviceReview"]["selected"][0]["source"]["quote"] == "INV-205\t500"
    assert ok(bank, owner, "state") == state
    assert post(bank, other, "deposit-confirm", {"id": intake["id"]}).status_code == 409
    deposit = ok(bank, owner, "deposit-confirm", {"id": intake["id"]})
    assert deposit["adviceReview"] == intake["adviceReview"]
    batch = ok(bank, owner, "advice-match-preview", {"id": deposit["id"]})
    assert batch["adviceBasis"]["adviceReview"] == intake["adviceReview"]
    result = ok(bank, owner, "batch-match-confirm", {"id": batch["id"]})
    again = ok(bank, owner, "batch-match-confirm", {"id": batch["id"]})
    assert again == result
    reports = [row for row in ok(bank, owner, "state")["settlements"] if row.get("batchId") == result["batchId"]]
    assert len(reports) == 2 and all(row["adviceBasis"]["adviceReview"] == intake["adviceReview"] for row in reports)
    correction = ok(bank, owner, "settlement-correction-preview", {"settlementId": reports[0]["id"], "reason": "합성 경로 검사"})
    ok(bank, owner, "settlement-correction-confirm", {"id": correction["id"]})
    assert next(row for row in ok(bank, owner, "state")["deposits"] if row["id"] == deposit["id"])["adviceReview"] == intake["adviceReview"]


def test_forged_or_stale_source_evidence_is_rejected_without_recording(bank):
    owner = login(bank, "business")
    source = "INV-205에 500원\nINV-206에 700원"
    analyzed = ok(bank, owner, "advice-analyze", {"text": source})
    data = {"payer": "합성 송금 기업", "amount": 1500, "receivedDate": datetime.now(SEOUL).date().isoformat(),
            "remittanceAdvice": source, "reviewedAdviceLines": "INV-205=500\nINV-206=700", "adviceSourceSHA256": analyzed["sourceSHA256"]}
    before = ok(bank, owner, "state")
    for changed in ({"remittanceAdvice": source.replace("500", "501")}, {"reviewedAdviceLines": "INV-205=400\nINV-206=700"}, {"reviewedAdviceLines": ""}):
        assert post(bank, owner, "deposit-preview", {**data, **changed}).status_code == 400
    assert post(bank, owner, "deposit-preview", {**data, "adviceReview": {"selected": []}}).status_code == 422
    assert ok(bank, owner, "state") == before
