from datetime import date, timedelta

from backend.db import transaction
from backend.models import Transfer
from test_api import bank, login, ok, post, transfer


def test_unified_card_approval_cancel_and_transfer_reconcile(bank):
    token = login(bank)
    transfer(bank, token, 100, "지인 고객")
    p = ok(bank, token, "card-payment-preview", {"merchant": "가상 마트", "amount": 1000, "category": "shopping"})
    charge = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    cancel = ok(bank, token, "card-cancel-preview", {"id": charge["id"]})
    ok(bank, token, "card-cancel-confirm", {"id": cancel["id"]})
    ledger = ok(bank, token, "ledger-search")
    assert ledger["total"] == 3 and ledger["debitTotal"] == 1100 and ledger["creditTotal"] == 1000
    assert 3850000 - ledger["debitTotal"] + ledger["creditTotal"] == ok(bank, token, "state")["balance"]
    assert ok(bank, token, "ledger-search", {"kind": "card", "direction": "credit"})["total"] == 1
    assert ok(bank, token, "ledger-search", {"name": "지인", "minAmount": 100, "maxAmount": 100})["total"] == 1
    assert ok(bank, token, "ledger-search", {"name": "없는 거래"})["total"] == 0
    second = login(bank, username="personal-2")
    assert ok(bank, second, "ledger-search")["transactions"] == []
    assert post(bank, second, "ledger-search", {"owner": "customer-1"}).status_code == 422


def test_dates_use_korea_time_and_invalid_ranges_rejected(bank):
    token = login(bank)
    t = transfer(bank, token)
    with transaction(bank.app.state.engine) as s:
        row = s.get(Transfer, t["id"])
        row.body = {**row.body, "at": "2026-12-31T16:00:00Z"}
    assert ok(bank, token, "ledger-search", {"fromDate": "2027-01-01", "toDate": "2027-01-01"})["total"] == 1
    assert ok(bank, token, "ledger-search", {"toDate": "2026-12-31"})["total"] == 0
    for data in [{"fromDate": "2027-02-30"}, {"fromDate": "2027-02-01", "toDate": "2027-01-01"}, {"minAmount": 200, "maxAmount": 100}]:
        assert post(bank, token, "ledger-search", data).status_code == 400
    assert post(bank, token, "ledger-search", {"minAmount": True}).status_code == 422


def test_history_pagination_rejects_mixed_ledger_versions(bank):
    token, admin = login(bank), login(bank, "admin")
    today = date.fromisoformat(ok(bank, token, "state")["clockDate"])
    p = ok(bank, token, "recurring-preview", {"recipient": "회차 고객", "amount": 1, "unit": "day", "interval": 1, "firstDate": (today+timedelta(days=1)).isoformat(), "remainingRuns": 55})
    ok(bank, token, "recurring-confirm", {"id": p["id"]})
    ok(bank, admin, "clock", {"days": 55})
    first = ok(bank, token, "ledger-search")
    assert len(first["transactions"]) == 50 and first["nextOffset"] == 50
    last = ok(bank, token, "ledger-search", {"offset": 50, "version": first["version"]})
    assert len(last["transactions"]) == 5 and len({r["id"] for r in first["transactions"]+last["transactions"]}) == 55
    transfer(bank, token)
    assert post(bank, token, "ledger-search", {"offset": 50, "version": first["version"]}).status_code == 409


def test_recipient_favorites_owned_unique_and_idempotent(bank):
    a, b = login(bank), login(bank, username="personal-2")
    p = ok(bank, a, "payee-create", {"name": "김온결", "alias": "생활비"}, key="save-payee")
    assert ok(bank, a, "payee-create", {"name": "김온결", "alias": "생활비"}, key="save-payee") == p
    assert post(bank, a, "payee-create", {"name": "김온결"}).status_code == 409
    assert ok(bank, b, "state")["payees"] == []
    assert post(bank, b, "payee-delete", {"id": p["id"]}).status_code == 404
    ok(bank, a, "payee-delete", {"id": p["id"]})
    assert ok(bank, a, "state")["payees"] == []
