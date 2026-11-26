from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.message import EmailMessage

import pytest

from backend.db import transaction
from backend.domain import SEOUL
from backend.models import Invoice
from test_api import bank, login, ok, post
from test_work_plans import prepare, confirm


def record(client, token, kind, values):
    preview = ok(client, token, kind+"-preview", values)
    result = ok(client, token, kind+"-confirm", {"id": preview["id"]})
    assert ok(client, token, kind+"-confirm", {"id": preview["id"]}) == result
    return result


def invoice(client, token, identifier="INV-205", amount=1000):
    return record(client, token, "invoice", {"invoiceId": identifier, "customer": "새 기업 고객", "amount": amount, "due": "2026-12-31"})


def deposit(client, token, amount=1000, reference="INV-205"):
    return record(client, token, "deposit", {"payer": "새 입금자", "amount": amount, "invoice": reference, "receivedDate": datetime.now(SEOUL).date().isoformat()})


def test_records_dates_money_roles_ownership_and_stale_preview(bank):
    a, b, personal = login(bank, "business"), login(bank, "business", "business-2"), login(bank)
    values = {"invoiceId": "INV-205", "customer": "고객", "amount": 1000, "due": "2026-02-30"}
    assert post(bank, a, "invoice-preview", values).status_code == 400
    values["due"] = "2026-12-31"
    assert post(bank, personal, "invoice-preview", values).status_code == 403
    assert post(bank, a, "invoice-preview", {**values, "amount": True}).status_code == 422
    preview = ok(bank, a, "invoice-preview", values)
    assert post(bank, b, "invoice-confirm", {"id": preview["id"]}).status_code == 409
    deposit(bank, a, reference="")
    assert post(bank, a, "invoice-confirm", {"id": preview["id"]}).status_code == 409
    invoice(bank, a)
    assert post(bank, a, "invoice-preview", values).status_code == 409
    assert len(ok(bank, b, "state")["invoices"]) == 1
    assert post(bank, a, "deposit-preview", {"payer": "고객", "amount": 1, "receivedDate": "2999-01-01"}).status_code == 400


def test_multiple_invoice_match_rules_manual_reason_and_correction(bank):
    token = login(bank, "business")
    invoice(bank, token)
    incoming = deposit(bank, token, 700)
    missing = deposit(bank, token, 300, "")
    assert post(bank, token, "match-preview", {"ids": [incoming["id"], missing["id"]]}).status_code == 400
    values = {"ids": [incoming["id"], missing["id"]], "invoiceId": "INV-205"}
    assert post(bank, token, "match-preview", values).status_code == 400
    preview = ok(bank, token, "match-preview", {**values, "overrideReason": "계약서 대조 완료"})
    assert preview["remaining"] == 0 and preview["exceptionIds"] == [missing["id"]]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ok(bank, token, "match-confirm", {"id": preview["id"]}), range(2)))
    assert results[0] == results[1]
    state = ok(bank, token, "state")
    assert next(i for i in state["invoices"] if i["id"] == "INV-204")["paid"] == 0
    report = next(r for r in state["settlements"] if r["id"] == results[0]["settlementId"])
    assert report["invoiceId"] == "INV-205" and report["overrideReason"] == "계약서 대조 완료"
    correction = ok(bank, token, "settlement-correction-preview", {"settlementId": report["id"], "reason": "대조 재검토"})
    ok(bank, token, "settlement-correction-confirm", {"id": correction["id"]})
    state = ok(bank, token, "state")
    assert all(i["paid"] == 0 for i in state["invoices"])
    assert not any(d.get("matched") for d in state["deposits"])


def test_business_plan_selector_snapshot_template_new_targets_and_report(bank):
    token = login(bank, "business")
    invoice(bank, token, amount=3000)
    first = deposit(bank, token, 1000)
    parsed = ok(bank, token, "work-parse", {"text": "INV-205 미처리 입금 정산하고 미수금 알려줘 그리고 정산 보고서 열어줘"})
    plan = ok(bank, token, "work-create", {"name": parsed["name"], "steps": parsed["steps"]})
    assert plan["steps"][0]["resolvedIds"] == [first["id"]]
    second = deposit(bank, token, 1000)
    preview = prepare(bank, token, plan)
    assert preview["proposal"]["ids"] == [first["id"]]
    assert post(bank, token, "match-confirm", {"id": preview["proposal"]["id"]}).status_code == 403
    plan = confirm(bank, token, preview)["plan"]
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    assert plan["steps"][1]["result"]["remaining"] == 752000
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    assert plan["steps"][2]["result"]["id"] == plan["steps"][0]["result"]["settlementId"]
    template = ok(bank, token, "template-save", {"id": plan["id"], "revision": plan["revision"], "name": "월말 기업 업무"})
    again = ok(bank, token, "template-run", {"id": template["id"], "revision": template["revision"]})
    assert again["steps"][0]["resolvedIds"] == [second["id"]]
    for _ in range(3):
        again = confirm(bank, token, prepare(bank, token, again))["plan"]
    assert again["steps"][2]["result"]["id"] != plan["steps"][2]["result"]["id"]
    saved = ok(bank, token, "work-get", {"id": plan["id"]})
    assert saved["steps"][1]["result"]["remaining"] == 752000


def test_business_steps_cross_role_owner_and_reference_validation(bank):
    a, b, personal = login(bank, "business"), login(bank, "business", "business-2"), login(bank)
    invoice(bank, a)
    incoming = deposit(bank, a)
    step = {"kind": "settlement", "invoiceId": "INV-205", "selection": "explicit", "ids": [incoming["id"]]}
    values = {"name": "기업 업무", "steps": [step]}
    assert post(bank, personal, "work-create", values).status_code == 403
    assert post(bank, b, "work-create", values).status_code == 404
    assert post(bank, a, "work-create", {"name": "참조 오류", "steps": [{"kind": "settlement-report", "sourceStep": 2}, step]}).status_code == 422
    plan = ok(bank, a, "work-create", values)
    assert post(bank, b, "work-get", {"id": plan["id"]}).status_code == 404
    assert ok(bank, b, "work-list")["plans"] == []


def test_multiple_invoice_rule_candidates_and_overpayment_are_not_auto_confirmed(bank):
    token = login(bank, "business")
    invoice(bank, token, amount=1000)
    first, second = deposit(bank, token, 300), deposit(bank, token, 700)
    missing = deposit(bank, token, 200, "")
    p = ok(bank, token, "rule-test", {"text": "청구서 번호와 입금 합계 일치", "amountMode": "exact"})
    assert "INV-205" in p["candidate"] and "INV-204" in p["candidate"]
    by_id = {r["id"]: r["invoiceId"] for r in p["currentCandidates"]}
    assert by_id[first["id"]] == by_id[second["id"]] == "INV-205" and missing["id"] not in by_id
    ok(bank, token, "rule-approve", {"id": p["id"]})
    assert all(i["paid"] == 0 for i in ok(bank, token, "state")["invoices"])
    assert post(bank, token, "match-preview", {"ids": [first["id"], second["id"], missing["id"]], "invoiceId": "INV-205", "overrideReason": "합성 확인"}).status_code == 400
    assert post(bank, token, "match-preview", {"ids": [first["id"], first["id"]], "invoiceId": "INV-205"}).status_code == 400


def test_manual_mismatched_reference_is_preserved_after_correction(bank):
    token = login(bank, "business")
    invoice(bank, token)
    incoming = deposit(bank, token, 100, "INV-204")
    p = ok(bank, token, "match-preview", {"ids": [incoming["id"]], "invoiceId": "INV-205", "overrideReason": "원본 번호 오기를 계약서로 대조"})
    settled = ok(bank, token, "match-confirm", {"id": p["id"]})
    p = ok(bank, token, "settlement-correction-preview", {"settlementId": settled["settlementId"], "reason": "다시 검토"})
    ok(bank, token, "settlement-correction-confirm", {"id": p["id"]})
    current = next(d for d in ok(bank, token, "state")["deposits"] if d["id"] == incoming["id"])
    assert current["invoice"] == "INV-204" and not current.get("matched")


def test_split_deposit_carryover_and_selective_correction(bank):
    token, other = login(bank, "business"), login(bank, "business", "business-2")
    invoice(bank, token, amount=1000)
    invoice(bank, token, "INV-206", 500)
    incoming = deposit(bank, token, 1500)["id"]
    first_values = {"ids": [incoming], "invoiceId": "INV-205", "amounts": {incoming: 1000}}
    assert post(bank, other, "match-preview", first_values).status_code == 409
    assert post(bank, token, "match-preview", {**first_values, "amounts": {"D-101": 1000}}).status_code == 400
    assert post(bank, token, "match-preview", {**first_values, "amounts": {incoming: 1000.5}}).status_code == 422
    first = ok(bank, token, "match-preview", first_values)
    stale = ok(bank, token, "match-preview", first_values)
    assert first["allocations"] == [{"id": incoming, "amount": 1000, "available": 1500}]
    first_result = ok(bank, token, "match-confirm", {"id": first["id"]})
    assert ok(bank, token, "match-confirm", {"id": first["id"]}) == first_result
    assert post(bank, token, "match-confirm", {"id": stale["id"]}).status_code == 409
    second_values = {"ids": [incoming], "invoiceId": "INV-206", "overrideReason": "합성 계약서에서 두 청구서 대조"}
    assert post(bank, token, "match-preview", {**second_values, "amounts": {incoming: 501}}).status_code == 400
    second = ok(bank, token, "match-preview", second_values)
    assert second["total"] == 500
    second_result = ok(bank, token, "match-confirm", {"id": second["id"]})
    reversal = ok(bank, token, "settlement-correction-preview", {"settlementId": first_result["settlementId"], "reason": "첫 번째 배분만 정정"})
    ok(bank, token, "settlement-correction-confirm", {"id": reversal["id"]})
    state = ok(bank, token, "state")
    remaining = next(item for item in state["deposits"] if item["id"] == incoming)
    assert remaining["amount"] == 1500 and remaining["available"] == 1000
    assert remaining["allocations"] == [{"invoiceId": "INV-206", "settlementId": second_result["settlementId"], "amount": 500}]
    assert {i["id"]: i["paid"] for i in state["invoices"] if i["id"] != "INV-204"} == {"INV-205": 0, "INV-206": 500}
    original = next(r for r in state["settlements"] if r["id"] == first_result["settlementId"])
    assert original["included"] == [{"id": incoming, "amount": 1000}]
    assert original["carryover"] == [{"id": incoming, "amount": 500}]
    assert original["reversedBy"]


def test_batch_match_is_atomic_idempotent_and_individually_reversible(bank):
    token, other = login(bank, "business"), login(bank, "business", "business-2")
    invoice(bank, token, amount=1000)
    invoice(bank, token, "INV-206", 500)
    incoming = deposit(bank, token, 1600)["id"]
    targets = [{"invoiceId": "INV-205", "amount": 1000}, {"invoiceId": "INV-206", "amount": 500}]
    data = {"depositId": incoming, "targets": targets, "overrideReason": "합성 계약서로 복수 청구서 대조"}
    assert post(bank, token, "batch-match-preview", {**data, "overrideReason": ""}).status_code == 400
    assert post(bank, token, "batch-match-preview", {**data, "targets": [targets[0]]*2}).status_code == 400
    assert post(bank, other, "batch-match-preview", data).status_code == 409
    preview = ok(bank, token, "batch-match-preview", data)
    assert (preview["total"], preview["carryover"]) == (1500, 100)
    with transaction(bank.app.state.engine) as session:
        session.get(Invoice, ("org-1", "INV-206")).paid = 1
    assert post(bank, token, "batch-match-confirm", {"id": preview["id"]}).status_code == 409
    state = ok(bank, token, "state")
    assert next(i for i in state["invoices"] if i["id"] == "INV-205")["paid"] == 0
    assert next(d for d in state["deposits"] if d["id"] == incoming)["available"] == 1600
    assert state["settlements"] == []
    with transaction(bank.app.state.engine) as session:
        session.get(Invoice, ("org-1", "INV-206")).paid = 0
    preview = ok(bank, token, "batch-match-preview", data)
    confirm_request = {"id": preview["id"]}
    assert post(bank, other, "batch-match-confirm", confirm_request).status_code == 409
    result = ok(bank, token, "batch-match-confirm", confirm_request)
    assert ok(bank, token, "batch-match-confirm", confirm_request) == result
    reports = ok(bank, token, "state")["settlements"]
    assert len(reports) == 2 and all(r["batchId"] == result["batchId"] and r["batchCarryover"] == 100 for r in reports)
    reversed_preview = ok(bank, token, "settlement-correction-preview", {
        "settlementId": result["settlements"][0]["settlementId"], "reason": "첫 청구서 배분만 정정",
    })
    ok(bank, token, "settlement-correction-confirm", {"id": reversed_preview["id"]})
    state = ok(bank, token, "state")
    assert next(i for i in state["invoices"] if i["id"] == "INV-206")["paid"] == 500
    assert next(d for d in state["deposits"] if d["id"] == incoming)["available"] == 1100


def test_batch_work_template_uses_fresh_approval_and_links_all_reports(bank):
    token, other = login(bank, "business"), login(bank, "business", "business-2")
    invoice(bank, token, amount=4000)
    invoice(bank, token, "INV-206", 4000)
    incoming = deposit(bank, token, 5000)["id"]
    step = {"kind": "batch-settlement", "depositId": incoming, "overrideReason": "합성 증빙과 대조",
            "targets": [{"invoiceId": "INV-205", "amount": 1000}, {"invoiceId": "INV-206", "amount": 500}]}
    request = {"name": "문서가 연결된 일괄 업무", "steps": [step, {"kind": "settlement-report", "sourceStep": 1}]}
    assert post(bank, other, "work-create", request).status_code == 404
    assert post(bank, login(bank), "work-create", request).status_code == 403
    plan = ok(bank, token, "work-create", request)
    preview = prepare(bank, token, plan)
    assert preview["proposal"]["carryover"] == 3500
    assert post(bank, token, "batch-match-confirm", {"id": preview["proposal"]["id"]}).status_code == 403
    plan = confirm(bank, token, preview)["plan"]
    plan = confirm(bank, token, prepare(bank, token, plan))["plan"]
    reports = plan["steps"][1]["result"]
    assert reports["total"] == 1500
    assert {item["invoiceId"] for item in reports["reports"]} == {"INV-205", "INV-206"}
    template = ok(bank, token, "template-save", {"id": plan["id"], "revision": plan["revision"], "name": "고정 배분"})
    repeat = ok(bank, token, "template-run", {"id": template["id"], "revision": template["revision"]})
    new_preview = prepare(bank, token, repeat)
    assert new_preview["id"] != preview["id"] and new_preview["proposal"]["carryover"] == 2000
    assert len(ok(bank, token, "state")["settlements"]) == 2
    repeat = confirm(bank, token, new_preview)["plan"]
    repeat = confirm(bank, token, prepare(bank, token, repeat))["plan"]
    assert repeat["steps"][1]["result"]["batchId"] != reports["batchId"]
    assert repeat["steps"][1]["result"]["total"] == reports["total"]


def test_carryover_rule_recommends_only_matching_funds_and_requires_confirmation(bank):
    token, other = login(bank, "business"), login(bank, "business", "business-2")
    invoice(bank, token, amount=1000)
    early = record(bank, token, "deposit", {"payer": "먼저 입금", "amount": 600, "invoice": "INV-205", "receivedDate": "2020-01-01"})
    later = deposit(bank, token, 600)
    deposit(bank, token, 500, "")
    trial = ok(bank, token, "rule-test", {"text": "청구서 번호가 맞으면 초과금 이월을 추천해 줘"})
    picks = [item for item in trial["currentCandidates"] if item["invoiceId"] == "INV-205"]
    assert [(item["id"], item["amount"], item["carryover"]) for item in picks] == [(early["id"], 600, 0), (later["id"], 400, 200)]
    assert any(case["id"] == "SYN-OVER" and case["candidate"] for case in trial["testCases"])
    assert post(bank, token, "rule-match-preview", {"id": "INV-205"}).status_code == 409
    ok(bank, token, "rule-approve", {"id": trial["id"]})
    preview = ok(bank, token, "rule-match-preview", {"id": "INV-205"})
    assert post(bank, other, "match-confirm", {"id": preview["id"]}).status_code == 409
    assert ok(bank, token, "state")["settlements"] == []
    result = ok(bank, token, "match-confirm", {"id": preview["id"]})
    assert result["total"] == 1000 and result["remaining"] == 0
    state = ok(bank, token, "state")
    assert next(d for d in state["deposits"] if d["id"] == later["id"])["available"] == 200
    assert not any(item["invoiceId"] == "INV-205" for item in state["ruleRecommendations"])


def test_payer_carryover_checks_names_and_keeps_the_approved_document(bank):
    company, admin = login(bank, "business"), login(bank, "admin")
    invoice(bank, company)
    unmatched = deposit(bank, company, 1000)
    date = datetime.now(SEOUL).date().isoformat()
    funds = record(bank, company, "deposit", {
        "payer": "새  기업 고객", "amount": 1100, "invoice": "INV-205", "receivedDate": date,
    })
    rule = ok(bank, company, "rule-test", {"text": "청구서 번호와 입금자명이 맞으면 초과금 이월 추천"})
    assert rule["definition"]["amountMode"] == "payer-carryover"
    assert [item["id"] for item in rule["currentCandidates"] if item["invoiceId"] == "INV-205"] == [funds["id"]]
    assert not next(item for item in rule["testCases"] if item["id"] == "SYN-PAYER")["candidate"]
    assert rule["document"]["id"] == "BIZ-PAYER-MATCH-v1"
    ok(bank, company, "rule-approve", {"id": rule["id"]})
    stale = ok(bank, company, "rule-match-preview", {"id": "INV-205"})
    change = ok(bank, admin, "policy-publish-preview", {
        "id": rule["document"]["id"], "text": rule["document"]["text"] + " 정산 시 규칙 버전을 기록합니다.",
        "reason": "가상 근거 안내 보완",
    })
    ok(bank, admin, "policy-publish-confirm", {"id": change["id"]})
    assert post(bank, company, "match-confirm", {"id": stale["id"]}).status_code == 409
    assert ok(bank, company, "state")["settlements"] == []
    preview = ok(bank, company, "rule-match-preview", {"id": "INV-205"})
    assert preview["ids"] == [funds["id"]] and preview["total"] == 1000
    assert preview["ruleBasis"]["revision"] == 1
    assert preview["ruleBasis"]["document"]["id"] == "BIZ-PAYER-MATCH-v2"
    ok(bank, company, "match-confirm", {"id": preview["id"]})
    state = ok(bank, company, "state")
    report = state["settlements"][0]
    assert report["ruleBasis"] == preview["ruleBasis"]
    assert report["carryover"] == [{"id": funds["id"], "amount": 100}]
    assert next(item for item in state["deposits"] if item["id"] == unmatched["id"])["available"] == 1000


def test_advice_eml_import_returns_only_plain_body_without_saving(bank):
    owner, personal = login(bank, "business"), login(bank)
    message = EmailMessage()
    message["Subject"] = "합성 송금 안내"
    body = "입금 안내입니다. INV-205에 600원, INV-206에 700원을 보냈습니다."
    message.set_content(body)
    message.add_alternative("<img src='https://example.invalid/external'>", subtype="html")
    message.add_attachment(b"a" * 16000, maintype="application", subtype="octet-stream", filename="attachment.bin")
    payload = {"payload": b64encode(message.as_bytes()).decode("ascii")}
    assert 16000 < len(payload["payload"]) <= 32768
    before = ok(bank, owner, "state")
    assert post(bank, personal, "advice-mail", payload).status_code == 403
    assert ok(bank, owner, "advice-mail", payload, key="mail-read") == {"text": body}
    html = EmailMessage()
    html["Subject"] = "HTML 전용"
    html.set_content("<p>파일 내용</p>", subtype="html")
    for data in (html.as_bytes(), b"not an EML", b"Subject: test\n\n" + b"a" * 1201):
        assert post(bank, owner, "advice-mail", {"payload": b64encode(data).decode("ascii")}, key="mail-read").status_code == 400
    assert post(bank, owner, "advice-mail", {"payload": "%%%%"}).status_code == 400
    assert ok(bank, owner, "state")["deposits"] == before["deposits"]


def test_advice_eml_does_not_silently_drop_a_second_inline_plain_body(bank):
    token=login(bank,"business")
    before=ok(bank,token,"state")["deposits"]
    message=EmailMessage()
    message["Subject"]="복수 본문"
    message.set_content("INV-205에 600원을 보냈습니다.")
    message.make_mixed()
    second=EmailMessage()
    second.set_content("INV-206에 700원을 보냈습니다.")
    message.attach(second)
    def payload():
        return {"payload":b64encode(message.as_bytes()).decode("ascii")}
    response=post(bank,token,"advice-mail",payload())
    assert response.status_code==400 and "본문이 여러 개" in response.text
    second.add_header("Content-Disposition","attachment",filename="other.txt")
    assert ok(bank,token,"advice-mail",payload())=={"text":"INV-205에 600원을 보냈습니다."}
    assert ok(bank,token,"state")["deposits"]==before


def test_advice_candidates_are_read_only_and_require_explicit_unique_pairs(bank):
    owner, personal = login(bank, "business"), login(bank)
    text = "안녕하세요. 입금 내역입니다.\nINV-205 건에 1,650원을 보냈습니다.\nINV-206 배분액은 700원입니다."
    assert post(bank, personal, "advice-candidates", {"text": text}).status_code == 403
    before = ok(bank, owner, "state")
    targets = ok(bank, owner, "advice-candidates", {"text": text}, key="read-only")["targets"]
    assert targets == [{"invoiceId": "INV-205", "amount": 1650}, {"invoiceId": "INV-206", "amount": 700}]
    for ambiguous in ("INV-205와 INV-206에 각각 600원과 700원", "INV-205 600원, INV-205 700원",
                      "INV-205 600원, INV-206 700원은 취소", "INV-205 600원, INV-206 7,00원",
                      "INV-205 600원과 100원, INV-206 700원", "INV-205 -600원, INV-206 700원"):
        assert ok(bank, owner, "advice-candidates", {"text": ambiguous}, key="read-only") == {"targets": []}
    after = ok(bank, owner, "state")
    assert (after["deposits"], after["settlements"]) == (before["deposits"], before["settlements"])


@pytest.mark.parametrize(("source", "reviewed_lines"), [
    ("송금 안내:\n청구서 INV-205: 1,650원\n\nINV-206=700", ""),
    ("송금 안내:\n청구서 INV-205에 1,650원과 INV-206에 700원을 배분해 주세요.", ""),
    ("안녕하세요. 지난주 문의한 두 건의 송금입니다. 청구서 INV-205에 1,650원, INV-206에 700원입니다.",
     "INV-205: 1,650원\nINV-206: 700원"),
])
def test_remittance_advice_uses_exact_amounts_without_bypassing_confirmation(bank, source, reviewed_lines):
    owner, other = login(bank, "business"), login(bank, "business", "business-2")
    invoice(bank, owner, amount=2000)
    invoice(bank, owner, "INV-206")
    values = {"payer": "새 기업 고객", "amount": 2500, "invoice": "",
              "receivedDate": datetime.now(SEOUL).date().isoformat(), "remittanceAdvice": source}
    for invalid in ("INV-205=100", "INV-205=650\nINV-205=700", "INV-205=2000\nINV-206=1000",
                    "INV-205=16,50원\nINV-206=700", "INV-205=1650.00원\nINV-206=700",
                    "INV-205=1650 USD\nINV-206=700", "임의 메모\nINV-205=1650\nINV-206=700",
                    "INV-205에 1,650원과 INV-206에 700원을 배분하지 마세요.",
                    "내일 INV-205에 1,650원과 INV-206에 700원을 배분해 주세요.",
                    "INV-205에 1,650원과 INV-206에 700원을 배분해 주세요. 잔액은 별도 처리"):
        assert post(bank, owner, "deposit-preview", {**values, "remittanceAdvice": invalid}).status_code == 400
    if reviewed_lines:
        assert post(bank, owner, "deposit-preview", values).status_code == 400
        assert post(bank, owner, "deposit-preview", {**values, "remittanceAdvice": "",
                                                     "reviewedAdviceLines": reviewed_lines}).status_code == 400
        assert post(bank, owner, "deposit-preview", {**values, "reviewedAdviceLines": "INV-205=2000\nINV-206=1000"}).status_code == 400
        values["reviewedAdviceLines"] = reviewed_lines
    intake = ok(bank, owner, "deposit-preview", values)
    assert intake["adviceTargets"] == [{"invoiceId": "INV-205", "amount": 1650},
                                      {"invoiceId": "INV-206", "amount": 700}]
    advice = record(bank, owner, "deposit", values)
    identifier = {"id": advice["id"]}
    assert post(bank, other, "advice-match-preview", identifier).status_code == 409
    mismatch = record(bank, owner, "deposit", {**values, "payer": "다른 입금자"})
    assert post(bank, owner, "advice-match-preview", {"id": mismatch["id"]}).status_code == 409
    manual = {"depositId": advice["id"], "targets": [{"invoiceId": "INV-205", "amount": 650},
                                                    {"invoiceId": "INV-206", "amount": 700}]}
    assert post(bank, owner, "batch-match-preview", manual).status_code == 400
    preview = ok(bank, owner, "advice-match-preview", identifier)
    assert preview["total"] == 2350 and preview["carryover"] == 150
    assert preview["adviceBasis"]["text"] == source
    assert preview["adviceBasis"].get("reviewedAdviceLines", "") == reviewed_lines
    assert ok(bank, owner, "state")["settlements"] == []
    legacy = ok(bank, owner, "chat", {"text": "송금 안내 정산 " + advice["id"]})
    assert legacy["proposal"]["adviceBasis"] == preview["adviceBasis"]
    confirm = {"id": preview["id"]}
    result = ok(bank, owner, "batch-match-confirm", confirm)
    assert ok(bank, owner, "batch-match-confirm", confirm) == result
    assert post(bank, owner, "batch-match-confirm", {"id": legacy["proposal"]["id"]}).status_code == 409
    state = ok(bank, owner, "state")
    reports = state["settlements"]
    assert sorted(item["total"] for item in reports) == [700, 1650]
    assert all(item["adviceBasis"] == preview["adviceBasis"] for item in reports)
    assert next(item["available"] for item in state["deposits"] if item["id"] == advice["id"]) == 150
