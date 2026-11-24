from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app import create_app
from backend.db import make_engine, transaction
from backend.domain import DomainError, search_policies
from backend.import_legacy import import_legacy
from backend.models import Account, Preview


def login(client, role="personal", username=None):
    response = client.post("/api/login", json={"role": role, "password": "demo-bank", "username": username})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def post(client, token, path, data=None, key=None):
    headers = {"Authorization": "Bearer " + token}
    if key:
        headers["Idempotency-Key"] = key
    return client.post("/api/" + path, json=data or {}, headers=headers)


def ok(client, token, path, data=None, key=None):
    response = post(client, token, path, data, key)
    assert response.status_code == 200, response.text
    return response.json()


def transfer(client, token, amount=100, recipient="합성 고객"):
    preview = ok(client, token, "transfer-preview", {"recipient": recipient, "amount": amount})
    return ok(client, token, "transfer-confirm", {"id": preview["id"]})


@pytest.fixture
def bank(tmp_path):
    app = create_app(str(tmp_path / "bank.sqlite"))
    with TestClient(app) as client:
        yield client


@pytest.mark.parametrize("amount", [True, 0, -1, 1.5, "100", 100000001, None])
def test_strict_integer_money(bank, amount):
    token = login(bank)
    assert post(bank, token, "transfer-preview", {"recipient": "테스트", "amount": amount}).status_code == 422
    assert ok(bank, token, "state")["balance"] == 3850000


def test_owner_scope_on_every_personal_document(bank):
    first, second = login(bank), login(bank, username="personal-2")
    t = transfer(bank, first)
    p = ok(bank, first, "transfer-preview", {"recipient": "테스트", "amount": 1})
    assert post(bank, second, "transfer-confirm", {"id": p["id"]}).status_code == 409
    assert post(bank, second, "receipt", {"id": t["id"]}).status_code == 404
    assert post(bank, second, "ticket", {"transferId": t["id"], "subject": "다른 고객 문의"}).status_code == 404
    assert post(bank, second, "chat", {"text": "이체 약관", "selected": t["id"]}).status_code == 404
    assert ok(bank, second, "statement", {"kind": "transactions"})["transfers"] == []
    assert ok(bank, second, "state")["messages"] == []  # failed chat rolled back
    assert ok(bank, first, "statement", {"kind": "transactions"})["total"] == 100
    assert post(bank, second, "state", {"owner": "customer-1"}).status_code == 422


def test_schedule_and_business_scope(bank):
    a, b = login(bank), login(bank, username="personal-2")
    preview = ok(bank, a, "schedule-preview", {"recipient": "예약", "amount": 100, "days": 1})
    entry = ok(bank, a, "schedule-confirm", {"id": preview["id"]})
    assert post(bank, b, "cancel-preview", {"scheduleId": entry["id"]}).status_code == 409
    business, business2 = login(bank, "business"), login(bank, "business", "business-2")
    preview = ok(bank, business, "match-preview", {"ids": ["D-101"]})
    assert post(bank, business2, "match-confirm", {"id": preview["id"]}).status_code == 409
    ok(bank, business, "match-confirm", {"id": preview["id"]})
    assert ok(bank, business2, "state")["invoices"][0]["paid"] == 0
    assert ok(bank, business2, "state")["settlements"] == []
    assert ok(bank, business2, "state")["messages"] == []


def test_assignment_controls_evidence_reply_and_customer_delivery(bank):
    personal, personal2 = login(bank), login(bank, username="personal-2")
    staff, staff2, admin = login(bank, "staff"), login(bank, "staff", "staff-2"), login(bank, "admin")
    t = transfer(bank, personal)
    ticket = ok(bank, personal, "ticket", {"subject": "배정 검사", "transferId": t["id"]})
    assert len(ok(bank, staff, "state")["tickets"]) == 1
    assert ok(bank, staff2, "state")["tickets"] == []
    assert post(bank, staff2, "reply", {"id": ticket["id"], "reply": "무단 답변"}).status_code == 404
    assert post(bank, staff, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"}).status_code == 403
    assert post(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "personal-2"}).status_code == 400
    ok(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert ok(bank, staff, "state")["tickets"] == []
    assert post(bank, staff, "reply", {"id": ticket["id"], "reply": "이전 담당자"}).status_code == 404
    response = ok(bank, staff2, "reply", {"id": ticket["id"], "reply": "검토 완료"}, key="reply-once")
    assert ok(bank, staff2, "reply", {"id": ticket["id"], "reply": "검토 완료"}, key="reply-once") == response
    assert ok(bank, personal, "state")["messages"][-1]["text"] == "검토 완료"
    assert ok(bank, personal2, "state")["messages"] == []
    reviews = ok(bank, admin, "state")["tickets"][0]["reviews"]
    assert [r["action"] for r in reviews] == ["배정", "답변 확정"]


def test_persistent_confirmations_and_sessions_across_app_restart(tmp_path):
    path = str(tmp_path / "restart.sqlite")
    with TestClient(create_app(path)) as client:
        token = login(client)
        preview = ok(client, token, "transfer-preview", {"recipient": "재시작", "amount": 100})
    with TestClient(create_app(path)) as client:
        result = ok(client, token, "transfer-confirm", {"id": preview["id"]}, key="durable-key")
    with TestClient(create_app(path)) as client:
        relogin = login(client)
        assert ok(client, relogin, "transfer-confirm", {"id": preview["id"]}, key="durable-key") == result
        assert ok(client, relogin, "transfer-confirm", {"id": preview["id"]}) == result
        assert len(ok(client, relogin, "state")["transfers"]) == 1
        assert ok(client, relogin, "state")["balance"] == 3849900
        changed = ok(client, relogin, "transfer-preview", {"recipient": "바뀐 받는 분", "amount": 200})
        assert post(client, relogin, "transfer-confirm", {"id": changed["id"]}, key="durable-key").status_code == 409
        assert post(client, relogin, "transfer-confirm", {"id": preview["id"], "amount": 500}).status_code == 422


def test_concurrent_duplicate_and_conflicting_settlements(bank):
    token = login(bank)
    preview = ok(bank, token, "transfer-preview", {"recipient": "동시 요청", "amount": 100})
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: ok(bank, token, "transfer-confirm", {"id": preview["id"]}), range(8)))
    assert all(item == results[0] for item in results)
    assert ok(bank, token, "state")["balance"] == 3849900
    assert len(ok(bank, token, "state")["transfers"]) == 1
    business = login(bank, "business")
    proposals = [ok(bank, business, "match-preview", {"ids": ["D-101", "D-102"]}) for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda p: post(bank, business, "match-confirm", {"id": p["id"]}), proposals))
    assert sorted(r.status_code for r in responses) == [200, 409]
    state = ok(bank, business, "state")
    assert state["invoices"][0]["paid"] == 750000
    assert len(state["settlements"]) == 1


def test_expiry_and_stale_card_approval(bank):
    token = login(bank)
    stale = ok(bank, token, "card-preview")
    first = ok(bank, token, "card-preview")
    ok(bank, token, "card-confirm", {"id": first["id"]})
    second = ok(bank, token, "card-preview")
    ok(bank, token, "card-confirm", {"id": second["id"]})
    assert post(bank, token, "card-confirm", {"id": stale["id"]}).status_code == 409
    preview = ok(bank, token, "transfer-preview", {"recipient": "만료", "amount": 100})
    with transaction(bank.app.state.engine) as session:
        session.get(Preview, preview["id"]).expires = int(time.time()) - 1
    assert post(bank, token, "transfer-confirm", {"id": preview["id"]}).status_code == 409
    assert ok(bank, token, "state")["balance"] == 3850000


def test_clock_idempotency_and_all_owners(bank):
    personal, personal2, admin = login(bank), login(bank, username="personal-2"), login(bank, "admin")
    for token in [personal, personal2]:
        p = ok(bank, token, "schedule-preview", {"recipient": "예약", "amount": 100, "days": 1})
        ok(bank, token, "schedule-confirm", {"id": p["id"]})
    assert ok(bank, admin, "clock", {"days": 1}, key="clock-key") == {"day": 1}
    assert ok(bank, admin, "clock", {"days": 1}, key="clock-key") == {"day": 1}
    assert post(bank, admin, "clock", {"days": 2}, key="clock-key").status_code == 409
    for token in [personal, personal2]:
        assert ok(bank, token, "state")["balance"] == 3849900
        assert len(ok(bank, token, "state")["transfers"]) == 1


def test_policy_dates_and_unknown_queries():
    assert search_policies("이체 출금 수취", "2025-12-31T14:59:59Z")["matches"][0]["id"] == "TRANSFER-04-v1"
    assert search_policies("이체 출금 수취", "2025-12-31T15:00:00Z")["matches"][0]["id"] == "TRANSFER-04-v2"
    assert search_policies("주택담보 약관")["matches"] == []


def test_atomic_rollback(bank):
    # Simulate a DB failure after a ledger mutation, before the idempotency commit.
    from sqlalchemy import event
    token = login(bank)
    p = ok(bank, token, "transfer-preview", {"recipient": "롤백", "amount": 100})
    engine = bank.app.state.engine

    def fail(connection, cursor, statement, parameters, context, many):
        if statement.startswith("INSERT INTO idempotency"):
            raise RuntimeError("합성 저장 실패")

    event.listen(engine, "before_cursor_execute", fail)
    try:
        with pytest.raises(RuntimeError, match="합성 저장 실패"):
            post(bank, token, "transfer-confirm", {"id": p["id"]})
    finally:
        event.remove(engine, "before_cursor_execute", fail)
    assert ok(bank, token, "state")["balance"] == 3850000
    assert ok(bank, token, "state")["transfers"] == []
    ok(bank, token, "transfer-confirm", {"id": p["id"]})


def legacy_file(path):
    state = {"balance": 3849900, "locked": True, "delayed": False, "version": 2,
             "transfers": [{"id": "legacy-t1", "amount": 100, "recipient": "이전 고객", "at": "2026-11-01T00:00:00Z", "status": "처리 완료", "recipientStatus": "미확인"}],
             "tickets": [{"id": "legacy-ticket", "transferId": "legacy-t1", "subject": "이전 문의", "status": "접수", "at": "2026-11-01T00:00:00Z"}],
             "messages": [], "invoices": [{"id": "INV-204", "customer": "이전 기업", "amount": 750000, "paid": 300000, "due": "11.30"}],
             "deposits": [{"id": "D-101", "amount": 300000, "invoice": "INV-204", "matched": "INV-204"}], "rule": True}
    with sqlite3.connect(path) as db:
        db.execute("CREATE TABLE demo (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
        db.execute("INSERT INTO demo VALUES (1, ?)", [json.dumps(state)])
    return state


def test_legacy_import_preserves_source_and_rejects_repeat(tmp_path):
    source, target = tmp_path / "old.sqlite", tmp_path / "new.sqlite"
    state = legacy_file(source)
    before = source.read_bytes()
    engine = make_engine(str(target))
    import_legacy(source, engine)
    with pytest.raises(DomainError, match="이미 이전"):
        import_legacy(source, engine)
    engine.dispose()
    assert source.read_bytes() == before
    with TestClient(create_app(str(target))) as client:
        token = login(client)
        migrated = ok(client, token, "state")
        assert migrated["balance"] == state["balance"]
        assert migrated["transfers"] == state["transfers"]
        assert migrated["tickets"][0]["assignee"] == "staff-1"
        assert ok(client, login(client, "business"), "state")["invoices"][0]["paid"] == 300000


def test_import_refuses_active_target(tmp_path):
    source, target = tmp_path / "old.sqlite", tmp_path / "used.sqlite"
    legacy_file(source)
    with TestClient(create_app(str(target))) as client:
        token = login(client)
        transfer(client, token)
    engine = make_engine(str(target))
    with pytest.raises(DomainError, match="사용 중"):
        import_legacy(source, engine)
    engine.dispose()
    with TestClient(create_app(str(target))) as client:
        assert ok(client, login(client), "state")["balance"] == 3849900


def test_request_shape_errors_and_docs(bank):
    assert bank.post('/api/login', content='{bad', headers={'Content-Type': 'application/json'}).status_code == 422
    assert bank.post('/api/login', json=[]).status_code == 422
    assert bank.post('/api/login', content='x' * 16000).status_code == 413
    schema = bank.get('/openapi.json').json()
    assert 'TransferInput' in schema['components']['schemas']
    assert '/api/transfer-preview' in schema['paths']
    assert bank.get('/backend/app.py').status_code == 404


def test_completed_preview_replay_after_expiration(bank):
    token = login(bank)
    p = ok(bank, token, 'transfer-preview', {'recipient': '재시도', 'amount': 100})
    result = ok(bank, token, 'transfer-confirm', {'id': p['id']})
    with transaction(bank.app.state.engine) as session:
        session.get(Preview, p['id']).expires = 0
    assert ok(bank, token, 'transfer-confirm', {'id': p['id']}) == result
    assert ok(bank, token, 'state')['balance'] == 3849900


def test_in_memory_concurrent_confirmations():
    with TestClient(create_app(':memory:')) as client:
        token = login(client)
        preview = ok(client, token, 'transfer-preview', {'recipient': '메모리 동시 요청', 'amount': 100})
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: ok(client, token, 'transfer-confirm', {'id': preview['id']}), range(4)))
        assert all(r == results[0] for r in results)
        assert ok(client, token, 'state')['balance'] == 3849900
