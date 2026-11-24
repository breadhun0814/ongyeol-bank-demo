from datetime import date, timedelta
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from backend.db import transaction, seed
from backend.models import Meta, RecurringExecution
from backend.recurring import occurrence_date
from test_api import bank, login, ok, post, transfer


def params(client, token, **updates):
    today = date.fromisoformat(ok(client, token, "state")["clockDate"])
    return {"recipient": "반복 고객", "amount": 100, "unit": "day", "interval": 1,
            "firstDate": (today + timedelta(days=1)).isoformat(), "remainingRuns": 3, **updates}


def register(client, token, **updates):
    p = ok(client, token, "recurring-preview", params(client, token, **updates))
    return ok(client, token, "recurring-confirm", {"id": p["id"]})


def test_calendar_anchor_returns_to_31_and_leap_year():
    assert occurrence_date("2027-01-31", "month", 1, 1) == date(2027, 2, 28)
    assert occurrence_date("2027-01-31", "month", 1, 2) == date(2027, 3, 31)
    assert occurrence_date("2028-01-31", "month", 1, 1) == date(2028, 2, 29)
    assert occurrence_date("2027-12-31", "month", 2, 1) == date(2028, 2, 29)
    assert occurrence_date("2027-12-31", "week", 2, 1) == date(2028, 1, 14)


def test_month_end_execution_and_existing_clock_backfill(bank):
    token, admin = login(bank), login(bank, "admin")
    engine = bank.app.state.engine
    with transaction(engine) as s:
        s.get(Meta, "clock").body = {"day": 0, "baseDate": "2027-01-30"}
    plan = register(bank, token, unit="month", firstDate="2027-01-31", remainingRuns=3)
    ok(bank, admin, "clock", {"days": 60})
    history = ok(bank, token, "recurring-history", {"planId": plan["id"]})
    assert [e["dueDate"] for e in reversed(history["executions"])] == ["2027-01-31", "2027-02-28", "2027-03-31"]
    with transaction(engine) as s:
        s.get(Meta, "clock").body = {"day": 60}
    seed(engine)
    state = ok(bank, token, "state")
    assert state["day"] == 60 and date.fromisoformat(state["clockDate"])


def test_one_off_precedes_repeat_on_same_date(bank):
    token, admin = login(bank), login(bank, "admin")
    plan = register(bank, token, amount=2000000, remainingRuns=1)
    preview = ok(bank, token, "schedule-preview", {"recipient": "일회 고객", "amount": 2000000, "days": 1})
    ok(bank, token, "schedule-confirm", {"id": preview["id"]})
    ok(bank, admin, "clock", {"days": 1})
    assert ok(bank, token, "state")["transfers"][0]["recipient"] == "일회 고객"
    assert ok(bank, token, "recurring-history", {"planId": plan["id"]})["executions"][0]["status"] == "실패 · 잔액 부족"


def test_lifecycle_and_snapshot_history(bank):
    a, admin = login(bank), login(bank, "admin")
    plan = register(bank, a)
    ok(bank, admin, "clock", {"days": 1})
    history = ok(bank, a, "recurring-history", {"planId": plan["id"]})
    assert [e["occurrence"] for e in history["executions"]] == [1]
    assert history["executions"][0]["amount"] == 100
    preview = ok(bank, a, "recurring-update-preview", {**params(bank, a, amount=200, remainingRuns=2), "planId": plan["id"]})
    changed = ok(bank, a, "recurring-update-confirm", {"id": preview["id"]})
    assert changed["processed"] == 1 and changed["remainingRuns"] == 2
    ok(bank, admin, "clock", {"days": 2})
    history = ok(bank, a, "recurring-history", {"planId": plan["id"]})
    assert history["plan"]["status"] == "완료"
    assert [e["amount"] for e in history["executions"]] == [200, 200, 100]
    assert [c["action"] for c in history["changes"]] == ["변경", "등록"]
    assert ok(bank, a, "state")["balance"] == 3850000 - 500


def test_owned_approval_stop_and_history(bank):
    a, b, admin = login(bank), login(bank, username="personal-2"), login(bank, "admin")
    p = ok(bank, a, "recurring-preview", params(bank, a))
    assert post(bank, b, "recurring-confirm", {"id": p["id"]}).status_code == 409
    plan = ok(bank, a, "recurring-confirm", {"id": p["id"]})
    assert ok(bank, a, "recurring-confirm", {"id": p["id"]}) == plan
    for endpoint in ("recurring-history", "recurring-stop-preview"):
        assert post(bank, b, endpoint, {"planId": plan["id"]}).status_code == 404
    assert post(bank, b, "recurring-update-preview", {**params(bank, b), "planId": plan["id"]}).status_code == 404
    stop = ok(bank, a, "recurring-stop-preview", {"planId": plan["id"]})
    ok(bank, a, "recurring-stop-confirm", {"id": stop["id"]})
    ok(bank, admin, "clock", {"days": 30})
    history = ok(bank, a, "recurring-history", {"planId": plan["id"]})
    assert history["executions"] == [] and history["plan"]["status"] == "해지 완료"
    assert [c["action"] for c in history["changes"]] == ["해지", "등록"]
    assert ok(bank, b, "state")["recurringPlans"] == []


def test_execution_invalidates_old_change_and_stop_previews(bank):
    a, admin = login(bank), login(bank, "admin")
    plan = register(bank, a)
    update = ok(bank, a, "recurring-update-preview", {**params(bank, a), "planId": plan["id"]})
    stop = ok(bank, a, "recurring-stop-preview", {"planId": plan["id"]})
    ok(bank, admin, "clock", {"days": 1})
    assert post(bank, a, "recurring-update-confirm", {"id": update["id"]}).status_code == 409
    assert post(bank, a, "recurring-stop-confirm", {"id": stop["id"]}).status_code == 409


def test_insufficient_funds_attempts_once_and_moves_forward(bank):
    a, admin = login(bank), login(bank, "admin")
    plan = register(bank, a, amount=2000000, remainingRuns=3)
    ok(bank, admin, "clock", {"days": 3}, key="clock-once")
    ok(bank, admin, "clock", {"days": 3}, key="clock-once")
    history = ok(bank, a, "recurring-history", {"planId": plan["id"]})
    assert [e["status"] for e in reversed(history["executions"])] == ["처리 완료", "실패 · 잔액 부족", "실패 · 잔액 부족"]
    assert len(ok(bank, a, "state")["transfers"]) == 1
    assert history["plan"]["processed"] == 3
    assert all(e["transferId"] is None for e in history["executions"][:2])


def test_strict_inputs_and_clock_passed_approval(bank):
    a, admin = login(bank), login(bank, "admin")
    for field, value in [("interval", True), ("interval", 0), ("remainingRuns", 61), ("remainingRuns", "3"), ("unit", "year")]:
        assert post(bank, a, "recurring-preview", params(bank, a, **{field: value})).status_code == 422
    assert post(bank, a, "recurring-preview", params(bank, a, firstDate="2027-02-30")).status_code == 400
    p = ok(bank, a, "recurring-preview", params(bank, a))
    ok(bank, admin, "clock", {"days": 1})
    assert post(bank, a, "recurring-confirm", {"id": p["id"]}).status_code == 409


def test_history_pagination_and_concurrent_clock_retry(bank):
    a, admin = login(bank), login(bank, "admin")
    plan = register(bank, a, remainingRuns=60, amount=1)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ok(bank, admin, "clock", {"days": 60}, key="parallel-clock"), range(2)))
    assert results == [{"day": 60}, {"day": 60}]
    first = ok(bank, a, "recurring-history", {"planId": plan["id"]})
    second = ok(bank, a, "recurring-history", {"planId": plan["id"], "beforeOccurrence": first["beforeOccurrence"]})
    assert len(first["executions"]) == 50 and len(second["executions"]) == 10
    assert [e["occurrence"] for e in first["executions"] + second["executions"]] == list(range(60, 0, -1))
    assert len(ok(bank, a, "state")["transfers"]) == 60
