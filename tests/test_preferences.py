from test_api import bank, login, ok, post, transfer


def test_alias_and_notification_preference_actually_apply(bank):
    token = login(bank)
    transfer(bank, token)
    initial = ok(bank, token, "state")
    assert len(initial["notifications"]) == 1 and initial["notifications"][0]["at"]
    ok(bank, token, "preferences-update", {"accountAlias": "생활비 통장", "notifications": False})
    transfer(bank, token)
    state = ok(bank, token, "state")
    assert len(state["notifications"]) == 1 and len(state["transfers"]) == 2
    assert state["preferences"]["accountAlias"] == "생활비 통장"
    assert ok(bank, token, "statement", {"kind": "balance"})["account"] == "온결 입출금"
    ok(bank, token, "preferences-update", {"accountAlias": "생활비 통장", "notifications": True})
    transfer(bank, token)
    assert len(ok(bank, token, "state")["notifications"]) == 2
    assert len(ok(bank, token, "state")["preferences"]["changes"]) == 2


def test_read_notices_and_login_events_are_principal_scoped(bank):
    a, b = login(bank), login(bank, username="personal-2")
    transfer(bank, a)
    notice = ok(bank, a, "state")["notifications"][0]
    assert post(bank, b, "notifications-read", {"ids": [notice["id"]]}).status_code == 404
    assert not ok(bank, a, "state")["notifications"][0]["readAt"]
    assert ok(bank, a, "notifications-read", {"ids": [notice["id"]]}) == {"marked": 1}
    assert ok(bank, a, "notifications-read-all") == {"marked": 0}
    assert ok(bank, a, "state")["notifications"][0]["readAt"]
    assert ok(bank, b, "state")["notifications"] == []
    assert {e["user"] for e in ok(bank, a, "login-history")["logins"]} == {"personal-1"}
    assert {e["user"] for e in ok(bank, b, "login-history")["logins"]} == {"personal-2"}
    assert post(bank, a, "preferences-update", {"accountAlias": "통장", "notifications": "false"}).status_code == 422
    assert post(bank, a, "login-history", {"userId": "personal-2"}).status_code == 422


def test_admin_clock_respects_account_specific_alert_preference(bank):
    token, admin = login(bank), login(bank, "admin")
    ok(bank, token, "preferences-update", {"accountAlias": "나의 통장", "notifications": False})
    preview = ok(bank, token, "schedule-preview", {"recipient": "예약 고객", "amount": 100, "days": 1})
    ok(bank, token, "schedule-confirm", {"id": preview["id"]})
    ok(bank, admin, "clock", {"days": 1})
    state = ok(bank, token, "state")
    assert len(state["transfers"]) == 1 and state["notifications"] == []
