from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from sqlalchemy import event

from backend.savings import interest
from backend.db import transaction
from backend.models import Meta
from test_api import bank, login, ok, post, transfer


def open_deposit(client, token, amount=1000000, product="DEMO-FIXED-6"):
    preview = ok(client, token, "savings-open-preview", {"productId": product, "amount": amount})
    result = ok(client, token, "savings-open-confirm", {"id": preview["id"]})
    assert ok(client, token, "savings-open-confirm", {"id": preview["id"]}) == result
    return result


def test_integer_interest_and_calendar_contract(bank):
    assert interest(1000000, 300, 365) == 30000
    assert interest(10000, 50, 1) == 0
    token = login(bank)
    preview = ok(bank, token, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 1000000})
    assert ok(bank, token, "state")["balance"] == 3850000
    row = ok(bank, token, "savings-open-confirm", {"id": preview["id"]})
    elapsed = (date.fromisoformat(row["maturityDate"])-date.fromisoformat(row["openedDate"])).days
    assert row["estimatedInterest"] == 1000000*300*elapsed//3650000
    state = ok(bank, token, "state")
    assert state["balance"] == 2850000 and state["savings"]["activePrincipal"] == 1000000
    assert state["savings"]["totalAssets"] == 3850000
    ledger = ok(bank, token, "ledger-search", {"kind": "savings"})
    assert ledger["total"] == 1 and ledger["debitTotal"] == 1000000
    assert ok(bank, token, "statement", {"kind": "transactions"})["transfers"] == []


def test_early_close_stale_clock_and_payment_snapshot(bank):
    token, admin = login(bank), login(bank, "admin")
    row = open_deposit(bank, token)
    early = ok(bank, token, "savings-close-preview", {"id": row["id"]})
    ok(bank, admin, "clock", {"days": 30})
    assert post(bank, token, "savings-close-confirm", {"id": early["id"]}).status_code == 409
    preview = ok(bank, token, "savings-close-preview", {"id": row["id"]})
    assert preview["interest"] == 1000000*50*30//3650000 and not preview["mature"]
    result = ok(bank, token, "savings-close-confirm", {"id": preview["id"]})
    assert result["status"] == "중도 해지"
    assert ok(bank, token, "savings-close-confirm", {"id": preview["id"]}) == result
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000+preview["interest"] and state["savings"]["activePrincipal"] == 0
    assert ok(bank, token, "financial-summary")["cardRefunded"] == 0
    assert post(bank, token, "savings-close-preview", {"id": row["id"]}).status_code == 409


def test_maturity_precedes_same_day_transfer_projection_and_no_double_payout(bank):
    token, admin = login(bank), login(bank, "admin")
    row = open_deposit(bank, token, amount=3850000)
    days = row["days"]
    ok(bank, admin, "clock", {"days": days-5})
    p = ok(bank, token, "schedule-preview", {"recipient": "만기일 수취인", "amount": 3850000, "days": 5})
    ok(bank, token, "schedule-confirm", {"id": p["id"]})
    projection = ok(bank, token, "financial-summary", {"horizon": 7})["projection"]
    assert projection["events"][0]["kind"] == "savings-maturity"
    assert projection["insufficientCount"] == 0 and projection["projectedBalance"] == row["estimatedInterest"]
    ok(bank, admin, "clock", {"days": 7})
    state = ok(bank, token, "state")
    assert state["balance"] == projection["projectedBalance"] and state["savings"]["deposits"][0]["status"] == "만기 지급"
    assert state["savings"]["deposits"][0]["payout"]["days"] == days
    ok(bank, admin, "clock", {"days": 365})
    assert ok(bank, token, "state")["balance"] == row["estimatedInterest"]
    assert ok(bank, token, "ledger-search", {"kind": "savings", "direction": "credit"})["total"] == 1


def test_savings_permissions_strict_money_and_concurrent_confirm(bank):
    a, b, business = login(bank), login(bank, username="personal-2"), login(bank, "business")
    values = {"productId": "DEMO-FIXED-6", "amount": 10000}
    assert post(bank, business, "savings-open-preview", values).status_code == 403
    for amount in [True, 9999, 10000001, 1.5, "10000"]:
        assert post(bank, a, "savings-open-preview", {**values, "amount": amount}).status_code in {400, 422}
    preview = ok(bank, a, "savings-open-preview", values)
    assert post(bank, b, "savings-open-confirm", {"id": preview["id"]}).status_code == 409
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: ok(bank, a, "savings-open-confirm", {"id": preview["id"]}), range(2)))
    assert results[0] == results[1]
    assert post(bank, b, "savings-close-preview", {"id": results[0]["id"]}).status_code == 404
    assert ok(bank, b, "state")["savings"]["deposits"] == []
    stale = ok(bank, a, "savings-close-preview", {"id": results[0]["id"]})
    transfer(bank, a, 1)
    assert post(bank, a, "savings-close-confirm", {"id": stale["id"]}).status_code == 409


def test_savings_funding_failure_rolls_back_balance_and_account(bank):
    token = login(bank)
    preview = ok(bank, token, "savings-open-preview", {"productId": "DEMO-FIXED-6", "amount": 10000})
    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO savings_entries"):
            raise RuntimeError("synthetic failure after balance update")
    event.listen(bank.app.state.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError):
            ok(bank, token, "savings-open-confirm", {"id": preview["id"]})
    finally:
        event.remove(bank.app.state.engine, "before_cursor_execute", fail)
    state = ok(bank, token, "state")
    assert state["balance"] == 3850000 and not state["savings"]["deposits"]
    result = ok(bank, token, "savings-open-confirm", {"id": preview["id"]})
    assert result["status"] == "운용 중" and ok(bank, token, "state")["balance"] == 3840000


@pytest.mark.parametrize("opened,maturity", [("2024-02-29", "2025-02-28"), ("2027-08-31", "2028-08-31")])
def test_savings_calendar_year_end_and_leap_days(bank, opened, maturity):
    token = login(bank)
    with transaction(bank.app.state.engine) as session:
        clock = session.get(Meta, "clock")
        clock.body = {"baseDate": opened, "day": 0}
    row = open_deposit(bank, token, product="DEMO-FIXED-12")
    assert row["maturityDate"] == maturity
    days = (date.fromisoformat(maturity)-date.fromisoformat(opened)).days
    assert row["days"] == days and row["estimatedInterest"] == 1000000*340*days//3650000


def test_savings_close_failure_rolls_back_status_and_payout(bank):
    token = login(bank)
    row = open_deposit(bank, token, amount=10000)
    preview = ok(bank, token, "savings-close-preview", {"id": row["id"]})
    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO savings_entries"):
            raise RuntimeError("synthetic payout insertion failure")
    event.listen(bank.app.state.engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError):
            ok(bank, token, "savings-close-confirm", {"id": preview["id"]})
    finally:
        event.remove(bank.app.state.engine, "before_cursor_execute", fail)
    state = ok(bank, token, "state")
    assert state["balance"] == 3840000 and state["savings"]["deposits"][0]["status"] == "운용 중"
    ok(bank, token, "savings-close-confirm", {"id": preview["id"]})
    assert ok(bank, token, "state")["balance"] == 3850000
