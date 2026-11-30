"""An edit belongs to one future occurrence; cash moves only when that occurrence runs."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_funding_accounts import balance
from test_next_banking import chat, approve as resume


def due(client, token, days):
    return (date.fromisoformat(ok(client, token, "state")["clockDate"])+timedelta(days=days)).isoformat()


def schedule(client, token, source=MAIN, days=2):
    return approve(client, token, "schedule", {"recipient": "합성 받는분", "amount": 100, "days": days, "sourceAccountId": source})


def detail(client, token, row):
    return ok(client, token, "schedule-detail", {"id": row["id"]})


def request(client, token, row, source=MAIN, amount=200, days=3):
    current = detail(client, token, row)["schedule"]
    return {"id": row["id"], "revision": current["revision"], "sourceAccountId": source,
            "amount": amount, "scheduledDate": due(client, token, days), "reason": "예약 1건 명시 변경"}


def test_preview_has_no_cash_or_schedule_change_confirm_once_preserves_original(bank):
    token = login(bank); row = schedule(bank, token); before = ok(bank, token, "state")
    p = ok(bank, token, "schedule-update-preview", request(bank, token, row))
    assert detail(bank, token, row)["schedule"]["amount"] == 100
    result = ok(bank, token, "schedule-update-confirm", {"id": p["id"]})
    assert ok(bank, token, "schedule-update-confirm", {"id": p["id"]}) == result
    assert result["schedule"]["amount"] == 200 and result["schedule"]["revision"] == 2
    assert result["originalSchedule"]["amount"] == 100 and len(result["changes"]) == 1
    assert result["changes"][0]["before"]["amount"] == 100 and result["changes"][0]["after"]["amount"] == 200
    after = ok(bank, token, "state")
    assert before["balance"] == after["balance"] and before["transfers"] == after["transfers"]


def test_changed_date_and_account_run_only_new_occurrence_and_release_old_account(bank):
    token, admin = login(bank), login(bank, "admin")
    old, target = opened(bank, token), opened(bank, token, "새 예약 출금"); move(bank, token, target["id"], 1000)
    row = schedule(bank, token, old["id"], days=1)
    approve(bank, token, "schedule-update", request(bank, token, row, target["id"], 250, 3))
    approve(bank, token, "checking-close", {"id": old["id"]})
    forecast = ok(bank, token, "financial-summary", {"horizon": 7})["projection"]
    assert forecast["events"][0]["accountId"] == target["id"] and forecast["events"][0]["amount"] == 250
    ok(bank, admin, "clock", {"days": 2}); assert balance(bank, token, target["id"]) == 1000
    ok(bank, admin, "clock", {"days": 5})
    current = detail(bank, token, row)
    assert current["schedule"]["status"] == "처리 완료" and balance(bank, token, target["id"]) == 750
    assert {p["id"]: p["projectedBalance"] for p in forecast["accountProjections"]} == {
        a["id"]: a["balance"] for a in ok(bank, token, "checking-list")["accounts"]}
    receipt = ok(bank, token, "receipt", {"id": current["transferId"]})
    assert receipt["amount"] == 250 and receipt["sourceAccountId"] == target["id"]
    assert current["originalSchedule"]["sourceAccountId"] == old["id"]


def test_old_cancel_preview_cannot_cancel_new_conditions_but_fresh_cancel_can(bank):
    token = login(bank); row = schedule(bank, token)
    stale = ok(bank, token, "cancel-preview", {"scheduleId": row["id"]})
    approve(bank, token, "schedule-update", request(bank, token, row))
    assert post(bank, token, "cancel-confirm", {"id": stale["id"]}).status_code == 409
    fresh = ok(bank, token, "cancel-preview", {"scheduleId": row["id"]})
    assert fresh["amount"] == 200 and fresh["scheduleRevision"] == 2
    done = ok(bank, token, "cancel-confirm", {"id": fresh["id"]})
    assert done["status"] == "취소 완료" and len(detail(bank, token, row)["changes"]) == 1


@pytest.mark.parametrize("change", ["clock", "cash", "source-rename", "source-close", "cancel", "execute"])
def test_stale_approval_never_changes_current_conditions(bank, change):
    token = login(bank); target = opened(bank, token); row = schedule(bank, token, days=1 if change == "execute" else 2)
    p = ok(bank, token, "schedule-update-preview", request(bank, token, row, target["id"]))
    if change in {"clock", "execute"}:
        ok(bank, login(bank, "admin"), "clock", {"days": 1})
    elif change == "cash": move(bank, token, target["id"], 10)
    elif change == "source-rename":
        ok(bank, token, "checking-rename", {"id": target["id"], "revision": target["revision"], "name": "바뀐 출금"})
    elif change == "source-close": approve(bank, token, "checking-close", {"id": target["id"]})
    else: approve(bank, token, "cancel", {"scheduleId": row["id"]})
    assert post(bank, token, "schedule-update-confirm", {"id": p["id"]}).status_code == 409
    assert detail(bank, token, row)["schedule"]["amount"] == 100
    assert not detail(bank, token, row)["changes"]


def test_two_concurrent_edits_have_one_winner_and_one_change_record(bank):
    token = login(bank); row = schedule(bank, token)
    previews = [ok(bank, token, "schedule-update-preview", request(bank, token, row, amount=amount)) for amount in (200, 300)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda p: post(bank, token, "schedule-update-confirm", {"id": p["id"]}), previews))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert len(detail(bank, token, row)["changes"]) == 1


@pytest.mark.parametrize("role", ["business", "staff", "admin"])
def test_personal_scope_is_required(bank, role):
    token = login(bank); row = schedule(bank, token); actor = login(bank, role)
    assert post(bank, actor, "schedule-detail", {"id": row["id"]}).status_code == 403
    assert post(bank, actor, "schedule-update-preview", request(bank, token, row)).status_code == 403


def test_foreign_schedule_and_foreign_funding_account_are_not_visible_or_editable(bank):
    token, other = login(bank), login(bank, username="personal-2")
    row = schedule(bank, token); target = opened(bank, other)
    assert post(bank, other, "schedule-detail", {"id": row["id"]}).status_code == 404
    assert post(bank, other, "schedule-update-preview", request(bank, token, row)).status_code == 404
    assert post(bank, token, "schedule-update-preview", request(bank, token, row, target["id"])).status_code == 404


@pytest.mark.parametrize("bad", [{"amount": True}, {"amount": 0}, {"amount": 1.5}, {"amount": 100000001},
                                 {"reason": " "}, {"reason": None}, {"revision": True}, {"recipient": "다른 수취인"}])
def test_strict_fields_and_fixed_recipient(bank, bad):
    token = login(bank); row = schedule(bank, token)
    assert post(bank, token, "schedule-update-preview", {**request(bank, token, row), **bad}).status_code == 422


@pytest.mark.parametrize("days", [0, -1, 366])
def test_edit_date_must_be_future_and_within_one_year(bank, days):
    token = login(bank); row = schedule(bank, token)
    assert post(bank, token, "schedule-update-preview", request(bank, token, row, days=days)).status_code == 409


def test_noop_and_nonexistent_date_are_rejected_without_history(bank):
    token = login(bank); row = schedule(bank, token)
    assert post(bank, token, "schedule-update-preview", request(bank, token, row, amount=100, days=2)).status_code == 409
    assert post(bank, token, "schedule-update-preview", {**request(bank, token, row), "scheduledDate": "2027-02-30"}).status_code == 400


def test_only_one_internal_monthly_occurrence_changes_and_receipt_keeps_destination(bank):
    token, other, admin = login(bank), login(bank, username="personal-2"), login(bank, "admin")
    number = ok(bank, other, "account-overview")["demoAccountNumber"]
    group = approve(bank, token, "internal-schedule", {"accountNumber": number, "amount": 100,
        "sourceAccountId": MAIN, "firstDate": due(bank, token, 2), "runs": 3})
    row = {"id": group["ids"][0]}; original_other = [detail(bank, token, {"id": i})["schedule"] for i in group["ids"][1:]]
    approve(bank, token, "schedule-update", request(bank, token, row, amount=250, days=1))
    assert [detail(bank, token, {"id": i})["schedule"] for i in group["ids"][1:]] == original_other
    before = ok(bank, other, "state")["balance"]; ok(bank, admin, "clock", {"days": 2})
    assert ok(bank, other, "state")["balance"] == before+250
    receipt = ok(bank, token, "receipt", {"id": detail(bank, token, row)["transferId"]})
    assert receipt["amount"] == 250 and receipt["destinationNumber"] == number
    assert all(detail(bank, token, {"id": i})["schedule"]["status"] == "예약 중" for i in group["ids"][1:])


def test_internal_recipient_closure_after_preview_is_rechecked(bank):
    token, other = login(bank), login(bank, username="personal-2"); target = opened(bank, other)
    group = approve(bank, token, "internal-schedule", {"accountNumber": target["number"], "amount": 100,
        "sourceAccountId": MAIN, "firstDate": due(bank, token, 2), "runs": 1})
    row = {"id": group["ids"][0]}; p = ok(bank, token, "schedule-update-preview", request(bank, token, row))
    approve(bank, other, "checking-close", {"id": target["id"]})
    assert post(bank, token, "schedule-update-confirm", {"id": p["id"]}).status_code == 404
    assert not detail(bank, token, row)["changes"]


def test_internal_protection_change_requires_new_confirmation(bank):
    token, other = login(bank), login(bank, username="personal-2")
    number = ok(bank, other, "account-overview")["demoAccountNumber"]
    group = approve(bank, token, "internal-schedule", {"accountNumber": number, "amount": 100,
        "sourceAccountId": MAIN, "firstDate": due(bank, token, 2), "runs": 1})
    row = {"id": group["ids"][0]}; p = ok(bank, token, "schedule-update-preview", request(bank, token, row))
    approve(bank, token, "internal-protection", {"enabled": True})
    assert post(bank, token, "schedule-update-confirm", {"id": p["id"]}).status_code == 409


def test_chat_pending_edit_can_restart_and_approve_once(tmp_path):
    database = str(tmp_path / "saved.sqlite")
    def app():
        return TestClient(create_app(database, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
    with app() as client:
        token = login(client); row = schedule(client, token)
        pending = chat(client, token, f'예약 {row["id"]} {due(client, token, 3)}에 200원 연결 계좌에서 출금하도록 변경해줘')
        assert pending["status"] == "awaiting" and pending["ai"]["mode"] == "rules"
        assert detail(client, token, row)["schedule"]["amount"] == 100
    with app() as client:
        result = resume(client, token, pending)
        assert result["status"] == "done" and resume(client, token, pending) == result
        assert detail(client, token, row)["schedule"]["amount"] == 200


def test_chat_list_numbers_are_owned_and_require_same_snapshot(bank):
    token, other = login(bank), login(bank, username="personal-2")
    row = schedule(bank, token); schedule(bank, other)
    text = f'예약 1번 {due(bank, token, 3)}에 200원 연결 계좌에서 출금하도록 변경해줘'
    assert chat(bank, token, text)["status"] != "awaiting"
    listing = chat(bank, token, "내 예약 목록 보여줘")
    assert len(listing["scheduleItems"]) == 1 and listing["scheduleItems"][0]["id"] == row["id"]
    approve(bank, token, "schedule-update", request(bank, token, row, amount=300))
    stale = chat(bank, token, text)
    assert stale["status"] != "awaiting" and "다시 조회" in stale["text"]
    chat(bank, token, "내 예약 목록 보여줘")
    pending = chat(bank, token, text)
    assert pending["status"] == "awaiting" and pending["proposal"]["scheduleId"] == row["id"]


@pytest.mark.parametrize("text", ["예약을 변경하지 마", "잔액이 부족하면 예약 금액 바꿔줘", "예약들을 전부 바꿔줘"])
def test_ambiguous_or_negated_chat_never_edits_a_reservation(bank, text):
    token = login(bank); row = schedule(bank, token)
    answer = chat(bank, token, text)
    assert answer["status"] != "awaiting" and not detail(bank, token, row)["changes"]
