from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

from backend.domain import SEOUL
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
