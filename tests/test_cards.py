from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import event

from test_api import bank, login, ok, post, transfer


def preview(client, token, amount=1000):
    return ok(client, token, "card-payment-preview", {"merchant": "합성 상점", "amount": amount, "category": "living"})


def test_payment_approval_cancel_and_ledger_balance(bank):
    token = login(bank)
    p = preview(bank, token)
    assert ok(bank, token, "state")["balance"] == 3850000
    entry = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    assert ok(bank, token, "card-payment-confirm", {"id": p["id"]}) == entry
    state = ok(bank, token, "state")
    assert state["balance"] == 3849000 and state["card"]["todaySpent"] == 1000
    assert state["transfers"] == []
    cancel = ok(bank, token, "card-cancel-preview", {"id": entry["id"]})
    cancelled = ok(bank, token, "card-cancel-confirm", {"id": cancel["id"]})
    assert cancelled["status"] == "취소 완료"
    assert ok(bank, token, "card-cancel-confirm", {"id": cancel["id"]}) == cancelled
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and state["card"]["todaySpent"] == 0
    assert len(state["card"]["payments"]) == 1 and len(state["card"]["history"]) == 2
    assert post(bank, token, "card-cancel-preview", {"id": entry["id"]}).status_code == 409


def test_limit_day_boundary_and_strict_input(bank):
    token, admin = login(bank), login(bank, "admin")
    limit = ok(bank, token, "card-limit-preview", {"dailyLimit": 1500})
    ok(bank, token, "card-limit-confirm", {"id": limit["id"]})
    payment = preview(bank, token)
    ok(bank, token, "card-payment-confirm", {"id": payment["id"]})
    assert post(bank, token, "card-payment-preview", {"merchant": "상점", "amount": 501, "category": "other"}).status_code == 409
    assert post(bank, token, "card-limit-preview", {"dailyLimit": 999}).status_code == 409
    for value in [True, 0, -1, 10000001, "1000"]:
        assert post(bank, token, "card-limit-preview", {"dailyLimit": value}).status_code == 422
    pending = preview(bank, token, 100)
    ok(bank, admin, "clock", {"days": 1})
    assert post(bank, token, "card-payment-confirm", {"id": pending["id"]}).status_code == 409
    assert ok(bank, token, "state")["card"]["todayRemaining"] == 1500


def test_loss_blocks_unlock_and_replacement_requires_admin(bank):
    token, admin = login(bank), login(bank, "admin")
    original = ok(bank, token, "state")["card"]["demoCardNumber"]
    lost = ok(bank, token, "card-lost-preview")
    assert not ok(bank, token, "state")["card"]["lost"]
    ok(bank, token, "card-lost-confirm", {"id": lost["id"]})
    assert ok(bank, token, "state")["locked"]
    assert post(bank, token, "card-preview").status_code == 409
    assert post(bank, token, "card-payment-preview", {"merchant": "상점", "amount": 1, "category": "other"}).status_code == 409
    request = ok(bank, token, "card-replacement-preview")
    ok(bank, token, "card-replacement-confirm", {"id": request["id"]})
    assert post(bank, token, "card-replacement-preview").status_code == 409
    assert post(bank, token, "card-reissue-preview", {"customerId": "customer-1"}).status_code == 403
    reissue = ok(bank, admin, "card-reissue-preview", {"customerId": "customer-1"})
    ok(bank, admin, "card-reissue-confirm", {"id": reissue["id"]})
    state = ok(bank, token, "state")
    assert not state["card"]["lost"] and state["locked"] and state["card"]["reissues"] == 1
    assert state["card"]["demoCardNumber"] != original
    assert "demoCardNumber" not in ok(bank, admin, "state")["cards"][0]
    unlock = ok(bank, token, "card-preview")
    ok(bank, token, "card-confirm", {"id": unlock["id"]})
    assert not ok(bank, token, "state")["locked"]


def test_card_product_issue_has_new_number_and_preserves_payment_history(bank):
    customer = login(bank)
    other = login(bank, username="personal-2")
    staff = login(bank, role="staff")
    original = ok(bank, customer, "state")["card"]
    other_number = ok(bank, other, "state")["card"]["demoCardNumber"]
    assert original["demoCardNumber"].startswith("OG-CARD-")
    assert original["demoCardNumber"] != other_number
    p = preview(bank, customer)
    payment = ok(bank, customer, "card-payment-confirm", {"id": p["id"]})
    choice = {"productId": "CHECK-DAILY"}
    assert post(bank, staff, "card-issue-preview", choice).status_code == 403
    p = ok(bank, customer, "card-issue-preview", choice)
    request = {"id": p["id"]}
    assert ok(bank, customer, "state")["card"]["demoCardNumber"] == original["demoCardNumber"]
    assert post(bank, other, "card-issue-confirm", request).status_code == 409
    assert post(bank, customer, "card-product-confirm", request).status_code == 409
    issued = ok(bank, customer, "card-issue-confirm", request)
    assert ok(bank, customer, "card-issue-confirm", request) == issued
    card = ok(bank, customer, "state")["card"]
    assert card["demoCardNumber"] == issued["demoCardNumber"] != original["demoCardNumber"]
    assert card["benefits"]["product"]["id"] == "CHECK-DAILY"
    assert card["sourceAccount"]["number"] == original["sourceAccount"]["number"]
    assert card["payments"][0] == payment
    assert payment["cardNumberSuffix"] == original["demoCardNumber"][-4:]
    assert ok(bank, other, "state")["card"]["demoCardNumber"] == other_number


def test_ownership_stale_preview_and_concurrent_approval(bank):
    a, b = login(bank), login(bank, username="personal-2")
    p = preview(bank, a)
    assert post(bank, b, "card-payment-confirm", {"id": p["id"]}).status_code == 409
    transfer(bank, a, 100)
    assert post(bank, a, "card-payment-confirm", {"id": p["id"]}).status_code == 409
    p = preview(bank, a)
    with ThreadPoolExecutor(max_workers=2) as pool:
        entries = list(pool.map(lambda _: ok(bank, a, "card-payment-confirm", {"id": p["id"]}), range(2)))
    assert entries[0] == entries[1]
    assert post(bank, b, "card-cancel-preview", {"id": entries[0]["id"]}).status_code == 404
    assert ok(bank, b, "state")["card"]["payments"] == []
    assert ok(bank, a, "state")["balance"] == 3848900


def test_card_payment_rollback_keeps_all_ledgers_consistent(bank):
    token = login(bank)
    p = preview(bank, token)
    engine = bank.app.state.engine
    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO idempotency"):
            raise RuntimeError("합성 결제 저장 실패")
    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="합성 결제 저장 실패"):
            post(bank, token, "card-payment-confirm", {"id": p["id"]})
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and state["card"]["payments"] == [] and state["card"]["history"] == []
