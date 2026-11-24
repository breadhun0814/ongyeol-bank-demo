from datetime import date, datetime, timedelta

from backend.db import transaction
from backend.domain import SEOUL
from backend.models import CardPayment
from test_api import bank, login, ok, post


def test_projection_matches_actual_clock_with_failed_and_successful_plans(bank):
    token, admin = login(bank), login(bank, "admin")
    day = date.fromisoformat(ok(bank, token, "state")["clockDate"])
    repeat = ok(bank, token, "recurring-preview", {"recipient": "반복", "amount": 100, "unit": "day", "interval": 1, "firstDate": (day+timedelta(days=1)).isoformat(), "remainingRuns": 3})
    ok(bank, token, "recurring-confirm", {"id": repeat["id"]})
    one = ok(bank, token, "schedule-preview", {"recipient": "한도 초과 계획", "amount": 4000000, "days": 1})
    ok(bank, token, "schedule-confirm", {"id": one["id"]})
    result = ok(bank, token, "financial-summary", {"horizon": 7})
    p = result["projection"]
    assert p["count"] == 4 and p["insufficientCount"] == 1 and p["payableTotal"] == 300
    assert p["events"][0]["kind"] == "schedule"
    assert ok(bank, token, "state")["balance"] == 3850000
    ok(bank, admin, "clock", {"days": 7})
    assert ok(bank, token, "state")["balance"] == p["projectedBalance"] == 3849700


def test_refund_in_later_month_can_have_negative_card_net(bank):
    token = login(bank)
    p = ok(bank, token, "card-payment-preview", {"merchant": "월 경계 합성 상점", "amount": 1000, "category": "other"})
    charge = ok(bank, token, "card-payment-confirm", {"id": p["id"]})
    c = ok(bank, token, "card-cancel-preview", {"id": charge["id"]})
    ok(bank, token, "card-cancel-confirm", {"id": c["id"]})
    prior = datetime.now(SEOUL).replace(day=1)-timedelta(days=1)
    with transaction(bank.app.state.engine) as s:
        row = s.get(CardPayment, charge["id"])
        row.body = {**row.body, "at": prior.isoformat()}
    current = ok(bank, token, "financial-summary")
    previous = ok(bank, token, "financial-summary", {"period": "last-month"})
    assert current["cardNet"] == -1000 and current["categories"]["other"] == -1000
    assert previous["cardNet"] == 1000 and previous["cardRefunded"] == 0
    assert ok(bank, token, "state")["balance"] == 3850000


def test_summary_is_scoped_and_strict(bank):
    a, b, business = login(bank), login(bank, username="personal-2"), login(bank, "business")
    p = ok(bank, a, "schedule-preview", {"recipient": "비공개 계획", "amount": 100, "days": 1})
    ok(bank, a, "schedule-confirm", {"id": p["id"]})
    assert ok(bank, b, "financial-summary")["projection"]["count"] == 0
    assert post(bank, a, "financial-summary", {"owner": "customer-2"}).status_code == 422
    assert post(bank, a, "financial-summary", {"horizon": "30"}).status_code == 422
    assert post(bank, business, "financial-summary").status_code == 403
