"""Navigation preferences are owned metadata and do not invalidate money approvals."""
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.db import transaction
from backend.models import AccountPreference
from test_api import bank, login, ok, post


def favorites(client, token, ids, revision=None):
    if revision is None: revision=ok(client, token, "navigation-settings")["revision"]
    return ok(client, token, "navigation-favorites", {"revision": revision, "favorites": ids})


def test_defaults_and_favorites_preserve_order_and_owner_scope(bank):
    token, other = login(bank), login(bank, username="personal-2")
    current = ok(bank, token, "navigation-settings")
    assert not current["favorites"] and not current["recent"] and current["revision"] == 0
    assert len({i["id"] for i in current["catalog"]}) == len(current["catalog"])
    assert all(not i["action"].endswith("-confirm") for i in current["catalog"])
    result = favorites(bank, token, ["products", "schedule", "bills"])
    assert result["favorites"] == ["products", "schedule", "bills"] and result["revision"] == 1
    assert not ok(bank, other, "navigation-settings")["favorites"]
    assert ok(bank, token, "state")["navigation"]["favorites"] == result["favorites"]


def test_recent_visits_are_unique_bounded_and_clear_does_not_touch_favorites(bank):
    token = login(bank); saved = favorites(bank, token, ["products"])
    ids = [item["id"] for item in saved["catalog"][:10]]
    for identifier in ids: ok(bank, token, "navigation-visit", {"menuId": identifier})
    recent = ok(bank, token, "navigation-visit", {"menuId": ids[-3]})
    assert len(recent["recent"]) == 8 and recent["recent"][0]["id"] == ids[-3]
    assert len({i["id"] for i in recent["recent"]}) == 8 and recent["revision"] == 1
    cleared = ok(bank, token, "navigation-recent-clear")
    assert not cleared["recent"] and cleared["favorites"] == ["products"]


def test_navigation_does_not_change_cash_or_invalidate_pending_transfer(bank):
    token = login(bank); before = ok(bank, token, "state")
    pending = ok(bank, token, "transfer-preview", {"recipient": "합성 받는분", "amount": 100})
    favorites(bank, token, ["products", "schedule"])
    ok(bank, token, "navigation-visit", {"menuId": "products"}); ok(bank, token, "navigation-recent-clear")
    after = ok(bank, token, "state")
    assert before["balance"] == after["balance"] and before["accountVersion"] == after["accountVersion"]
    assert before["transfers"] == after["transfers"] and before["portfolio"] == after["portfolio"]
    result = ok(bank, token, "transfer-confirm", {"id": pending["id"]})
    assert result["amount"] == 100 and ok(bank, token, "state")["balance"] == before["balance"]-100


def test_two_windows_cannot_overwrite_favorites_with_stale_revision(bank):
    token = login(bank)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses=list(pool.map(lambda ids:post(bank, token, "navigation-favorites", {"revision": 0, "favorites": ids}), [["products"], ["schedule"]]))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert ok(bank, token, "navigation-settings")["revision"] == 1


def test_navigation_and_other_preferences_merge_without_lost_fields(bank):
    token = login(bank)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures=[pool.submit(favorites, bank, token, ["bills"]),
                 pool.submit(ok, bank, token, "preferences-update", {"accountAlias": "내 통장", "notifications": False}),
                 pool.submit(ok, bank, token, "navigation-visit", {"menuId": "schedule"})]
        for future in futures: future.result()
    state=ok(bank, token, "state")
    assert state["navigation"]["favorites"] == ["bills"] and state["navigation"]["recent"][0]["id"] == "schedule"
    assert state["preferences"]["accountAlias"] == "내 통장" and not state["preferences"]["notifications"]


def test_read_query_ignores_mutation_key_and_returns_fresh_settings(bank):
    token=login(bank); first=ok(bank, token, "navigation-settings", key="query-do-not-cache")
    favorites(bank, token, ["products"])
    second=ok(bank, token, "navigation-settings", key="query-do-not-cache")
    assert not first["favorites"] and second["favorites"] == ["products"]


@pytest.mark.parametrize("role", ["business", "staff", "admin"])
def test_other_roles_cannot_read_or_mutate_personal_navigation(bank, role):
    token=login(bank, role)
    for operation,data in [("navigation-settings", {}), ("navigation-favorites", {"revision":0,"favorites":[]}),
                           ("navigation-visit", {"menuId":"products"}), ("navigation-recent-clear", {})]:
        assert post(bank, token, operation, data).status_code == 403


@pytest.mark.parametrize("data,status", [({"revision":0,"favorites":["products"]*2},400),
    ({"revision":0,"favorites":["not-supported"]},400), ({"revision":0,"favorites":["products"]*7},422),
    ({"revision":True,"favorites":[]},422), ({"revision":0,"favorites":[True]},422),
    ({"revision":0,"favorites":[],"owner":"customer-2"},422)])
def test_invalid_preferences_are_rejected_without_partial_save(bank, data, status):
    token=login(bank)
    assert post(bank, token, "navigation-favorites", data).status_code == status
    assert ok(bank, token, "navigation-settings")["revision"] == 0


def test_visits_reject_unknown_or_forged_menu_actions(bank):
    token=login(bank)
    assert post(bank, token, "navigation-visit", {"menuId":"transfer-confirm"}).status_code == 400
    assert post(bank, token, "navigation-visit", {"menuId":"products","action":"transfer-confirm"}).status_code == 422
    assert not ok(bank, token, "navigation-settings")["recent"]


def test_saved_ui_preferences_and_pending_money_approval_survive_restart(tmp_path):
    database=str(tmp_path/"saved.sqlite")
    def app(): return TestClient(create_app(database,local_demo=True),base_url="http://127.0.0.1",client=("127.0.0.1",50000))
    with app() as client:
        token=login(client);pending=ok(client,token,"transfer-preview",{"recipient":"합성 받는분","amount":100})
        favorites(client,token,["schedule","products"]);ok(client,token,"navigation-visit",{"menuId":"products"})
    with app() as client:
        saved=ok(client,token,"navigation-settings")
        assert saved["favorites"]==["schedule","products"] and saved["recent"][0]["id"]=="products"
        ok(client,token,"transfer-confirm",{"id":pending["id"]});assert ok(client,token,"state")["balance"]==3849900


def test_old_or_removed_menu_metadata_is_filtered_without_changing_other_preferences(bank):
    token=login(bank);favorites(bank,token,["products"])
    with transaction(bank.app.state.engine) as session:
        row=session.get(AccountPreference,"customer-1")
        row.body={**row.body,"accountAlias":"이전 별명","navigationFavorites":["products","retired","products"],
                  "navigationRecent":[{"id":[]},{"id":"retired"},{"id":"schedule","at":"legacy"},{"id":"schedule"}]}
    settings=ok(bank,token,"navigation-settings")
    assert settings["favorites"]==["products"] and len(settings["recent"])==1
    assert ok(bank,token,"state")["preferences"]["accountAlias"]=="이전 별명"
