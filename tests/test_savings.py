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


def test_term_deposit_certificate_is_owned_read_only_and_reflects_payout(bank):
    token, admin = login(bank), login(bank, "admin")
    other = login(bank, "personal", "personal-2")
    row = open_deposit(bank, token)
    data = {"kind": "term-deposit", "depositId": row["id"]}
    before = ok(bank, token, "state")
    cert = ok(bank, token, "statement", data)
    assert cert["principal"] == 1000000 and cert["contract"] == row["contract"]
    assert cert["status"] == "운용 중" and cert["payout"] is None
    assert cert["asOf"] == before["clockDate"]
    assert post(bank, other, "statement", data).status_code == 404
    assert post(bank, admin, "statement", data).status_code == 403
    assert post(bank, token, "statement", {"kind": "term-deposit"}).status_code == 400
    assert ok(bank, token, "state")["accountVersion"] == before["accountVersion"]
    ok(bank, admin, "clock", {"days": row["days"]})
    paid = ok(bank, token, "statement", data)
    assert paid["status"] == "만기 지급" and paid["payout"]["interest"] == row["estimatedInterest"]
    assert paid["principal"] == cert["principal"] and paid["revision"] > cert["revision"]


def test_foreign_account_draft_keeps_owned_balances_and_ledger_unchanged(bank):
    token, other, business = login(bank), login(bank, "personal", "personal-2"), login(bank, "business")
    data = {"currency": "USD", "destination": "US", "amountMinor": 1050, "recipient": "가상 수취인", "purpose": "생활비"}
    before = ok(bank, token, "state")
    assert {row["currency"]: row["balanceMinor"] for row in before["foreignExchange"]["accounts"]}["USD"] == 125000
    assert post(bank, token, "remittance-draft-create", {**data, "destination": "JP"}).status_code == 400
    assert post(bank, token, "remittance-draft-create", {**data, "amountMinor": 10.5}).status_code == 422
    assert post(bank, token, "remittance-draft-create", {**data, "amountMinor": 125001}).status_code == 409
    assert post(bank, business, "remittance-draft-create", data).status_code == 403
    draft = ok(bank, token, "remittance-draft-create", data, key="fx-draft-1")
    assert ok(bank, token, "remittance-draft-create", data, key="fx-draft-1") == draft
    assert draft["amountMinor"] == 1050 and draft["digits"] == 2 and draft["status"] == "시연용 초안"
    assert ok(bank, token, "remittance-draft-get", {"id": draft["id"]}) == draft
    assert post(bank, other, "remittance-draft-get", {"id": draft["id"]}).status_code == 404
    assert ok(bank, other, "state")["foreignExchange"]["drafts"] == []
    after = ok(bank, token, "state")
    assert after["foreignExchange"]["drafts"] == [draft]
    assert after["foreignExchange"]["accounts"] == before["foreignExchange"]["accounts"]
    assert after["balance"] == before["balance"] and after["ledger"]["total"] == before["ledger"]["total"]


def test_chat_remittance_draft_requires_owned_confirmation_and_preserves_balances(bank):
    owner = login(bank)
    other = login(bank, "personal", "personal-2")
    before = ok(bank, owner, "state")
    prompt = ok(bank, owner, "chat", {"text": "가상 해외송금 신청서 초안을 작성해 주세요"})
    assert prompt["remittanceForm"] is True
    unsupported = ok(bank, owner, "chat", {"text": "이정원에게 2만 원 해외 송금 보내줘"})
    assert "proposal" not in unsupported and "가상 초안" in unsupported["text"]
    data = {"currency": "JPY", "destination": "JP", "amountMinor": 400, "recipient": "가상 고객", "purpose": "학비"}
    preview = ok(bank, owner, "remittance-draft-preview", data)
    assert preview["digits"] == 0
    assert post(bank, other, "remittance-draft-confirm", {"id": preview["id"]}).status_code == 409
    assert ok(bank, owner, "state")["foreignExchange"]["drafts"] == []
    draft = ok(bank, owner, "remittance-draft-confirm", {"id": preview["id"]})
    assert ok(bank, owner, "remittance-draft-confirm", {"id": preview["id"]}) == draft
    state = ok(bank, owner, "state")
    assert state["foreignExchange"]["drafts"] == [draft]
    assert state["foreignExchange"]["accounts"] == before["foreignExchange"]["accounts"]
    assert state["ledger"]["total"] == before["ledger"]["total"]
    assert len([m for m in state["messages"] if m.get("remittanceDraftId") == draft["id"]]) == 1
    assert post(bank, other, "remittance-draft-get", {"id": draft["id"]}).status_code == 404


def test_monthly_savings_month_end_skipped_payment_and_maturity_projection(bank):
    token, admin, other = login(bank), login(bank, "admin"), login(bank, "personal", "personal-2")
    with transaction(bank.app.state.engine) as session:
        session.get(Meta, "clock").body = {"day": 0, "baseDate": "2026-01-31"}
    plan = open_deposit(bank, token, 1000000, "DEMO-MONTHLY-3")
    assert plan["maturityDate"] == "2026-04-30" and plan["principal"] == 1000000
    assert plan["payments"] == [{"date": "2026-01-31", "amount": 1000000, "status": "납입 완료"}]
    preview = ok(bank, token, "schedule-preview", {"recipient": "납입 전 예약", "amount": 1400000, "days": 59})
    ok(bank, token, "schedule-confirm", {"id": preview["id"]})
    forecast = ok(bank, token, "financial-summary", {"horizon": 90})["projection"]
    debits = [entry for entry in forecast["events"] if entry["kind"] == "savings-installment"]
    assert [(e["date"], e["projectedStatus"]) for e in debits] == [("2026-02-28", "실행 가능"), ("2026-03-31", "잔액 부족 예상")]
    assert [e["kind"] for e in forecast["events"] if e["date"] == "2026-03-31"] == ["schedule", "savings-installment"]
    ok(bank, admin, "clock", {"days": 90})
    state = ok(bank, token, "state")
    closed = state["savings"]["deposits"][0]
    assert closed["principal"] == 2000000 and closed["payments"][-1]["status"] == "잔액 부족"
    expected = interest(1000000, 280, 89) + interest(1000000, 280, 61)
    assert closed["payout"]["interest"] == expected and closed["status"] == "만기 지급"
    assert state["balance"] == forecast["projectedBalance"]
    assert ok(bank, other, "state")["savings"]["deposits"] == []
    assert ok(bank, token, "ledger-search", {"kind": "savings"})["total"] == 3
    ok(bank, admin, "clock", {"days": 30})
    assert ok(bank, token, "state")["balance"] == state["balance"]


@pytest.mark.parametrize("skip_payment", [False, True])
def test_completion_bonus_matches_maturity_projection_and_certificate(bank, skip_payment):
    token, admin = login(bank), login(bank, "admin")
    with transaction(bank.app.state.engine) as session:
        session.get(Meta, "clock").body = {"day": 0, "baseDate": "2026-01-31"}
    deposit = open_deposit(bank, token, 1000000, "DEMO-MONTHLY-3-COMPLETE")
    early = ok(bank, token, "savings-close-preview", {"id": deposit["id"]})
    assert early["appliedBps"] == 50
    assert deposit["estimatedInterest"] > deposit["estimatedBaseInterest"]
    if skip_payment:
        preview = ok(bank, token, "schedule-preview", {"recipient": "가상 출금", "amount": 1400000, "days": 59})
        ok(bank, token, "schedule-confirm", {"id": preview["id"]})
    projection = ok(bank, token, "financial-summary", {"horizon": 90})["projection"]
    maturity = next(item for item in projection["events"] if item["kind"] == "savings-maturity")
    ok(bank, admin, "clock", {"days": 90})
    state = ok(bank, token, "state")
    closed = state["savings"]["deposits"][0]
    expected_bps = 280 if skip_payment else 320
    elapsed_dates = [89, 61] if skip_payment else [89, 61, 30]
    expected_interest = sum(interest(1000000, expected_bps, days) for days in elapsed_dates)
    assert closed["payout"]["appliedBps"] == expected_bps
    assert closed["payout"]["interest"] == expected_interest
    assert closed["payout"]["payout"] == maturity["amount"]
    assert state["balance"] == projection["projectedBalance"]
    certificate = ok(bank, token, "statement", {"kind": "term-deposit", "depositId": deposit["id"]})
    assert certificate["payout"] == closed["payout"] and certificate["contract"]["completionBonusBps"] == 40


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
