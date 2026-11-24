import pytest
from sqlalchemy import event
from test_api import bank, login, ok, post, transfer


def create(client, token, kind="balance-below", threshold=3800000, **extra):
    return ok(client, token, "alert-create", {"name": "나의 기준", "kind": kind, "threshold": threshold, **extra})


def test_balance_crossing_only_once_per_crossing_and_no_retroactive_alert(bank):
    token = login(bank)
    rule = create(bank, token)
    p = ok(bank, token, "transfer-preview", {"recipient": "합성", "amount": 50001})
    result = ok(bank, token, "transfer-confirm", {"id": p["id"]})
    assert ok(bank, token, "transfer-confirm", {"id": p["id"]}) == result
    transfer(bank, token, 1)
    events = ok(bank, token, "alert-list")["events"]
    assert len(events) == 1 and events[0]["balanceAfter"] == 3799999
    create(bank, token, threshold=4000000)
    assert len(ok(bank, token, "alert-list")["events"]) == 1
    assert any("맞춤 알림" in n["text"] for n in ok(bank, token, "state")["notifications"])
    p = ok(bank, token, "card-payment-preview", {"merchant": "합성", "amount": 100000, "category": "other"})
    charge = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    p = ok(bank, token, "card-cancel-preview", {"id": charge["id"]})
    ok(bank, token, "card-cancel-confirm", {"id": p["id"]})
    assert len(ok(bank, token, "alert-list")["events"]) == 1


def test_large_outgoing_filters_card_savings_and_disabled_app_notifications(bank):
    token = login(bank)
    create(bank, token, "large-outgoing", 10000, sourceKind="card")
    transfer(bank, token, 10000)
    assert ok(bank, token, "alert-list")["events"] == []
    ok(bank, token, "preferences-update", {"accountAlias": "온결", "notifications": False})
    before = len(ok(bank, token, "state")["notifications"])
    p = ok(bank, token, "card-payment-preview", {"merchant": "합성", "amount": 10000, "category": "food"})
    ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    history = ok(bank, token, "alert-list")["events"]
    assert len(history) == 1 and not history[0]["noticeCreated"]
    assert len(ok(bank, token, "state")["notifications"]) == before
    create(bank, token, "large-outgoing", 10000, sourceKind="savings")
    p = ok(bank, token, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 10000})
    ok(bank, token, "savings-open-confirm", {"id": p["id"]})
    assert len(ok(bank, token, "alert-list")["events"]) == 2


def test_alert_ownership_revision_disable_delete_and_schema(bank):
    a, b, business = login(bank), login(bank, username="personal-2"), login(bank, "business")
    rule = create(bank, a, "large-outgoing", 100)
    assert post(bank, business, "alert-list").status_code == 403
    assert ok(bank, b, "alert-list")["rules"] == []
    assert post(bank, b, "alert-delete", {"id": rule["id"], "revision": 1}).status_code == 404
    values = {key: rule[key] for key in ("id", "revision", "name", "kind", "threshold", "sourceKind", "enabled")}
    updated = ok(bank, a, "alert-update", {**values, "enabled": False})
    assert post(bank, a, "alert-update", values).status_code == 409
    transfer(bank, a)
    assert not ok(bank, a, "alert-list")["events"]
    ok(bank, a, "alert-delete", {"id": rule["id"], "revision": updated["revision"]})
    assert not ok(bank, a, "alert-list")["rules"]
    assert post(bank, a, "alert-create", {"name": "오류", "kind": "balance-below", "threshold": True}).status_code == 422
    assert post(bank, a, "alert-create", {"name": "오류", "kind": "balance-below", "threshold": 100, "sourceKind": "card"}).status_code == 422


def test_scheduled_outflow_triggers_only_owner_and_retains_deleted_rule_events(bank):
    a, b, admin = login(bank), login(bank, username="personal-2"), login(bank, "admin")
    rule = create(bank, a, "large-outgoing", 10)
    p = ok(bank, a, "schedule-preview", {"recipient": "예약", "amount": 10, "days": 1})
    ok(bank, a, "schedule-confirm", {"id": p["id"]})
    assert ok(bank, a, "alert-list")["events"] == []
    ok(bank, admin, "clock", {"days": 1})
    assert len(ok(bank, a, "alert-list")["events"]) == 1
    assert ok(bank, b, "alert-list")["events"] == []
    ok(bank, a, "alert-delete", {"id": rule["id"], "revision": 1})
    assert len(ok(bank, a, "alert-list")["events"]) == 1


def test_balance_can_cross_again_after_refund_but_not_at_exact_threshold(bank):
    token = login(bank)
    create(bank, token, threshold=3800000)
    transfer(bank, token, 50000)
    assert ok(bank, token, "alert-list")["events"] == []
    p = ok(bank, token, "card-payment-preview", {"merchant": "경계 검사", "amount": 100, "category": "other"})
    payment = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    assert len(ok(bank, token, "alert-list")["events"]) == 1
    p = ok(bank, token, "card-cancel-preview", {"id": payment["id"]})
    ok(bank, token, "card-cancel-confirm", {"id": p["id"]})
    assert len(ok(bank, token, "alert-list")["events"]) == 1
    transfer(bank, token, 1)
    assert len(ok(bank, token, "alert-list")["events"]) == 2


def test_alert_storage_failure_rolls_back_financial_change(bank):
    token = login(bank)
    create(bank, token, "large-outgoing", 100)
    p = ok(bank, token, "transfer-preview", {"recipient": "롤백", "amount": 100})
    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO notification_events"):
            raise RuntimeError("synthetic alert insertion failure")
    event.listen(bank.app.state.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError):
            ok(bank, token, "transfer-confirm", {"id": p["id"]})
    finally:
        event.remove(bank.app.state.engine, "before_cursor_execute", fail)
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and not state["transfers"] and not state["notifications"]
    ok(bank, token, "transfer-confirm", {"id": p["id"]})
    assert len(ok(bank, token, "alert-list")["events"]) == 1
