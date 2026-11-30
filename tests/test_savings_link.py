"""Only future savings servicing moves; original contracts and actual entries stay pinned."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from test_api import bank, login, ok, post
from test_checking import MAIN, approve, opened, move
from test_funding_accounts import balance, bind
from test_next_banking import chat, approve as resume


def deposit(client, token, source=MAIN, product="DEMO-MONTHLY-3-COMPLETE"):
    return approve(client, token, "savings-open", {"productId": product, "amount": 10000, "sourceAccountId": source})


def detail(client, token, identifier):
    return ok(client, token, "savings-account-detail", {"id": identifier})


def request(client, token, row, target):
    current = detail(client, token, row["id"])["account"]
    return {"id": row["id"], "revision": current["revision"], "accountId": target, "reason": "납입·지급 계좌 명시 변경"}


def test_preview_is_read_only_confirm_once_keeps_original_contract_and_principal(bank):
    token = login(bank); target = opened(bank, token); row = deposit(bank, token)
    before = ok(bank, token, "state")
    preview = ok(bank, token, "savings-link-preview", request(bank, token, row, target["id"]))
    assert detail(bank, token, row["id"])["fundingAccountId"] == MAIN
    done = ok(bank, token, "savings-link-confirm", {"id": preview["id"]})
    assert ok(bank, token, "savings-link-confirm", {"id": preview["id"]}) == done
    assert done["fundingAccountId"] == target["id"] and len(done["linkChanges"]) == 1
    assert done["account"]["sourceAccountId"] == MAIN and done["account"]["contract"] == row["contract"]
    assert done["account"]["payments"] == row["payments"] and done["account"]["principal"] == row["principal"]
    after = ok(bank, token, "state")
    assert before["balance"] == after["balance"] and before["portfolio"] == after["portfolio"]
    assert done["linkChanges"][0]["previousAccount"]["id"] == MAIN


def test_future_installments_and_maturity_follow_new_account_and_match_projection(bank):
    token, admin = login(bank), login(bank, "admin")
    target = opened(bank, token); move(bank, token, target["id"], 30000)
    row = deposit(bank, token)
    approve(bank, token, "savings-link", request(bank, token, row, target["id"]))
    forecast = ok(bank, token, "financial-summary", {"horizon": 90})["projection"]
    assert all(e["accountId"] == target["id"] for e in forecast["events"])
    ok(bank, admin, "clock", {"days": 90})
    assert {p["id"]: p["projectedBalance"] for p in forecast["accountProjections"]} == {
        a["id"]: a["balance"] for a in ok(bank, token, "checking-list")["accounts"]}
    ok(bank, admin, "clock", {"days": 10})
    current = detail(bank, token, row["id"])
    assert current["account"]["status"] == "만기 지급" and current["paidOccurrences"] == 3
    assert current["account"]["payout"]["appliedBps"] == 320
    old = [e for e in ok(bank, token, "ledger-search", {"accountId": MAIN})["transactions"] if e["kind"] == "savings"]
    new = [e for e in ok(bank, token, "ledger-search", {"accountId": target["id"]})["transactions"] if e["kind"] == "savings"]
    assert len(old) == 1 and old[0]["amount"] == 10000
    assert len(new) == 3 and current["account"]["sourceAccountId"] == MAIN


def test_fixed_deposit_can_release_empty_old_account_without_losing_original_entry(bank):
    token, admin = login(bank), login(bank, "admin")
    old = opened(bank, token); move(bank, token, old["id"], 10000)
    row = deposit(bank, token, old["id"], "DEMO-FIXED-1")
    assert post(bank, token, "checking-close-preview", {"id": old["id"]}).status_code == 409
    approve(bank, token, "savings-link", request(bank, token, row, MAIN))
    approve(bank, token, "checking-close", {"id": old["id"]})
    ok(bank, admin, "clock", {"days": 40})
    current = detail(bank, token, row["id"])
    assert current["account"]["status"] == "만기 지급" and current["account"]["payoutAccount"]["id"] == MAIN
    assert balance(bank, token, old["id"]) == 0
    cert = ok(bank, token, "statement", {"kind": "term-deposit", "depositId": row["id"]})
    assert cert["sourceAccountId"] == old["id"] and cert["linkedAccountId"] == MAIN
    assert cert["contract"] == row["contract"]


def test_early_close_uses_explicit_new_account_and_rejects_old_close_preview(bank):
    token = login(bank); target = opened(bank, token); row = deposit(bank, token)
    old = ok(bank, token, "savings-close-preview", {"id": row["id"]})
    approve(bank, token, "savings-link", request(bank, token, row, target["id"]))
    assert post(bank, token, "savings-close-confirm", {"id": old["id"]}).status_code == 409
    result = approve(bank, token, "savings-close", {"id": row["id"]})
    assert balance(bank, token, target["id"]) == result["payout"]["payout"]
    assert result["payoutAccount"]["id"] == target["id"] and result["sourceAccountId"] == MAIN


@pytest.mark.parametrize("change", ["clock", "nickname", "target-close", "target-rename", "cash"])
def test_changed_state_invalidates_approval_without_modifying_servicing(bank, change):
    token = login(bank); target = opened(bank, token); row = deposit(bank, token)
    preview = ok(bank, token, "savings-link-preview", request(bank, token, row, target["id"]))
    if change == "clock":
        ok(bank, login(bank, "admin"), "clock", {"days": 1})
    elif change == "nickname":
        ok(bank, token, "savings-nickname-update", {"id": row["id"], "revision": row["revision"], "nickname": "별명 변경"})
    elif change == "target-close":
        approve(bank, token, "checking-close", {"id": target["id"]})
    elif change == "target-rename":
        ok(bank, token, "checking-rename", {"id": target["id"], "revision": target["revision"], "name": "다른 이름"})
    else:
        move(bank, token, target["id"], 100)
    assert post(bank, token, "savings-link-confirm", {"id": preview["id"]}).status_code == 409
    assert detail(bank, token, row["id"])["fundingAccountId"] == MAIN


def test_concurrent_changes_have_one_winner_and_one_history_event(bank):
    token = login(bank); a, b = opened(bank, token), opened(bank, token, "다른 통장"); row = deposit(bank, token)
    previews = [ok(bank, token, "savings-link-preview", request(bank, token, row, t["id"])) for t in (a, b)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda p: post(bank, token, "savings-link-confirm", {"id": p["id"]}), previews))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert len(detail(bank, token, row["id"])["linkChanges"]) == 1


@pytest.mark.parametrize("role", ["business", "staff", "admin"])
def test_only_own_personal_customer_can_request_link_change(bank, role):
    token = login(bank); target = opened(bank, token); row = deposit(bank, token)
    assert post(bank, login(bank, role), "savings-link-preview", request(bank, token, row, target["id"])).status_code == 403


def test_foreign_contract_foreign_target_closed_target_and_noop_are_rejected(bank):
    token, other = login(bank), login(bank, username="personal-2")
    target, foreign = opened(bank, token), opened(bank, other); row = deposit(bank, token)
    data = request(bank, token, row, target["id"])
    assert post(bank, other, "savings-link-preview", data).status_code == 404
    assert post(bank, token, "savings-link-preview", {**data, "accountId": foreign["id"]}).status_code == 404
    assert post(bank, token, "savings-link-preview", {**data, "accountId": MAIN}).status_code == 409
    approve(bank, token, "checking-close", {"id": target["id"]})
    assert post(bank, token, "savings-link-preview", data).status_code == 409


@pytest.mark.parametrize("bad", [{"reason": " "}, {"reason": ""}, {"reason": None}, {"revision": True}, {"owner": "customer-2"}])
def test_strict_fields_reject_invalid_or_forged_approvals(bank, bad):
    token = login(bank); target = opened(bank, token); row = deposit(bank, token)
    data = request(bank, token, row, target["id"])
    assert post(bank, token, "savings-link-preview", {**data, **bad}).status_code == 422


def test_empty_new_account_is_not_a_fallback_to_original_funds(bank):
    token, admin = login(bank), login(bank, "admin")
    target = opened(bank, token); row = deposit(bank, token)
    approve(bank, token, "savings-link", request(bank, token, row, target["id"]))
    before = balance(bank, token, MAIN)
    ok(bank, admin, "clock", {"days": 40})
    assert balance(bank, token, MAIN) == before
    assert detail(bank, token, row["id"])["missedOccurrences"] == 1
    bind(bank, token, "savings", target["id"])
    bind(bank, token, "savings", MAIN)
    assert detail(bank, token, row["id"])["fundingAccountId"] == target["id"]


def test_chat_uses_separate_durable_approval_and_rejects_ambiguous_contract_names(tmp_path):
    database = str(tmp_path / "saved.sqlite")
    def app():
        return TestClient(create_app(database, local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
    with app() as client:
        token = login(client); target = opened(client, token, "새 납입 통장"); row = deposit(client, token)
        text = f'“{row["contract"]["name"]}” 연결 계좌를 “새 납입 통장”으로 변경해줘'
        pending = chat(client, token, text)
        assert pending["status"] == "awaiting" and pending["ai"]["mode"] == "rules"
        assert detail(client, token, row["id"])["fundingAccountId"] == MAIN
    with app() as client:
        result = resume(client, token, pending)
        assert result["status"] == "done" and resume(client, token, pending) == result
        assert detail(client, token, row["id"])["fundingAccountId"] == target["id"]
        deposit(client, token)
        ambiguous = chat(client, token, text)
        assert ambiguous["status"] == "done" and "정확히" in ambiguous["text"] and not ambiguous.get("proposal")


@pytest.mark.parametrize("text", ["연결 계좌를 바꾸지 마", "잔액이 부족하면 연결 계좌를 변경해줘", "두 적금 연결 계좌를 바꿔줘"])
def test_non_explicit_chat_does_not_change_linkage_or_create_approval(bank, text):
    token = login(bank); row = deposit(bank, token)
    response = chat(bank, token, text)
    assert response["status"] != "awaiting" and detail(bank, token, row["id"])["fundingAccountId"] == MAIN
