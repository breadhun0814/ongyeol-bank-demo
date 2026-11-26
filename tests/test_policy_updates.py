from backend.db import transaction
from backend.models import Transfer
from backend import policy_updates
from test_api import bank, login, ok, post, transfer


def test_policy_publication_preserves_history_and_corrects_only_dependent_answers(bank):
    customer = login(bank)
    other = login(bank, username="personal-2")
    staff = login(bank, "staff")
    admin = login(bank, "admin")
    question = {"text": "이체 출금 수취 약관"}
    current = ok(bank, customer, "chat", question)
    historical_transfer = transfer(bank, customer)
    with transaction(bank.app.state.engine) as session:
        row = session.get(Transfer, historical_transfer["id"])
        row.body = {**row.body, "at": "2025-11-03T10:30:00+09:00"}
    historical = ok(bank, customer, "chat", {**question, "selected": historical_transfer["id"]})
    assert historical["policyDependency"]["ids"] == ["TRANSFER-04-v1"]
    assert current["policyDependency"]["ids"] == ["TRANSFER-04-v2"]
    unrelated = ok(bank, other, "chat", {"text": "카드 잠금 약관"})
    revision = {"id": "TRANSFER-04-v2", "text": "출금 표시와 수취 확인은 별도로 안내합니다.", "reason": "가상 안내 문구 정비"}
    assert "publicPolicies" not in ok(bank, staff, "state")
    assert post(bank, staff, "policy-publish-preview", revision).status_code == 403
    preview = ok(bank, admin, "policy-publish-preview", revision)
    assert preview["affectedCount"] == 1
    newer_answer = ok(bank, customer, "chat", question)
    assert post(bank, admin, "policy-publish-confirm", {"id": preview["id"]}).status_code == 409
    preview = ok(bank, admin, "policy-publish-preview", revision)
    confirm = {"id": preview["id"]}
    result = ok(bank, admin, "policy-publish-confirm", confirm)
    assert result == {"documentId": "TRANSFER-04-v3", "corrected": 2}
    assert ok(bank, admin, "policy-publish-confirm", confirm) == result
    messages = ok(bank, customer, "state")["messages"]
    corrections = [item for item in messages if item.get("type") == "policy-correction"]
    assert [item["prior"] for item in corrections] == [current["id"], newer_answer["id"]]
    assert all(item["evidence"]["previousDocumentId"] == revision["id"] for item in corrections)
    by_id = {message["id"]: message for message in messages}
    assert by_id[current["id"]] == current
    assert by_id[historical["id"]] == historical
    assert unrelated in ok(bank, other, "state")["messages"]
    assert not any(item.get("type") == "policy-correction" for item in ok(bank, other, "state")["messages"])
    revised_answer = ok(bank, customer, "chat", question)
    assert revised_answer["text"] == revision["text"]
    assert ok(bank, customer, "chat", {**question, "selected": historical_transfer["id"]})["text"] == historical["text"]

    followup = {"id": "TRANSFER-04-v3", "text": "출금과 수취 확인의 기준을 구분합니다.", "reason": "두 번째 개정"}
    next_preview = ok(bank, admin, "policy-publish-preview", followup)
    assert next_preview["affectedCount"] == 3
    next_confirm = {"id": next_preview["id"]}
    updated = ok(bank, admin, "policy-publish-confirm", next_confirm)
    assert updated == {"documentId": "TRANSFER-04-v4", "corrected": 3}
    assert ok(bank, admin, "policy-publish-confirm", next_confirm) == updated
    updated_messages = ok(bank, customer, "state")["messages"]
    latest = [item for item in updated_messages if item.get("policyDependency", {}).get("ids") == [updated["documentId"]]]
    assert [item["prior"] for item in latest] == [item["id"] for item in corrections] + [revised_answer["id"]]
    assert all(item["evidence"]["previousDocumentId"] == followup["id"] for item in latest)
    assert all(item in updated_messages for item in [current, historical, *corrections])


def test_scheduled_policy_keeps_old_source_until_due_and_corrects_once(bank, monkeypatch):
    day = "2026-11-24"
    monkeypatch.setattr(policy_updates, "policy_day", lambda: day)
    admin, customer = login(bank, "admin"), login(bank)
    question = {"text": "이체 출금 수취 약관"}
    before = ok(bank, customer, "chat", question)
    data = {"id": "TRANSFER-04-v2", "effective": "2026-11-25",
            "text": "가상 출금과 받는 분의 수취 확인을 따로 표시합니다.", "reason": "예약 개정"}
    assert post(bank, admin, "policy-publish-preview", {**data, "effective": "2026-11-23"}).status_code == 400
    preview = ok(bank, admin, "policy-publish-preview", data)
    assert preview["scheduled"] is True and preview["affectedCount"] == 1
    result = ok(bank, admin, "policy-publish-confirm", {"id": preview["id"]})
    assert result == {"documentId": "TRANSFER-04-v3", "corrected": 0, "scheduled": True, "effective": "2026-11-25"}
    assert ok(bank, admin, "state")["scheduledPolicies"][0]["id"] == result["documentId"]
    later_before = ok(bank, customer, "chat", question)
    assert later_before["policyDependency"]["ids"] == ["TRANSFER-04-v2"]
    assert not any(m.get("type") == "policy-correction" for m in ok(bank, customer, "state")["messages"])
    day = "2026-11-25"
    after = ok(bank, customer, "chat", question)
    assert after["policyDependency"]["ids"] == ["TRANSFER-04-v3"]
    messages = ok(bank, customer, "state")["messages"]
    assert [m["prior"] for m in messages if m.get("type") == "policy-correction"] == [before["id"], later_before["id"]]
    assert ok(bank, admin, "state")["scheduledPolicies"] == []
    assert ok(bank, customer, "state")["messages"] == messages
