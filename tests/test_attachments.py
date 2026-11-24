import base64
import hashlib
import json

from backend.db import transaction
from backend.models import Idempotency, Ticket, User
from backend.domain import Banking

from test_api import bank, login, ok, post, transfer


def file(name="합성 증빙.txt", content=b"Synthetic supporting document", kind="text/plain"):
    return {"filename": name, "mediaType": kind, "content": base64.b64encode(content).decode("ascii")}


def test_staff_can_request_and_owner_can_submit_specific_evidence(bank):
    customer, other_customer = login(bank), login(bank, username="personal-2")
    staff, other_staff, admin = login(bank, "staff"), login(bank, "staff", "staff-2"), login(bank, "admin")
    ticket = ok(bank, customer, "ticket", {"subject": "가상 문의"})
    request_body = {"id": ticket["id"], "request": "합성 영수증의 날짜 부분을 보내 주세요."}
    assert post(bank, customer, "ticket-evidence-request", request_body).status_code == 403
    assert post(bank, other_staff, "ticket-evidence-request", request_body).status_code == 404
    request = ok(bank, staff, "ticket-evidence-request", request_body, key="evidence-request")
    assert ok(bank, staff, "ticket-evidence-request", request_body, key="evidence-request") == request
    assert post(bank, staff, "ticket-evidence-request", request_body).status_code == 409
    own_state = ok(bank, customer, "state")
    assert any(message.get("type") == "ticket-evidence-request" for message in own_state["messages"])
    assert own_state["tickets"][0]["evidenceRequest"] == request
    assert not ok(bank, other_customer, "state")["tickets"]
    ok(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert post(bank, staff, "ticket-evidence-request", request_body, key="evidence-request").status_code == 404
    data = {"id": ticket["id"], "requestId": request["id"], "attachment": file()}
    assert post(bank, other_customer, "ticket-evidence-submit", data).status_code == 404
    assert post(bank, customer, "ticket-evidence-submit", {**data, "requestId": ticket["id"]}).status_code == 409
    submitted = ok(bank, customer, "ticket-evidence-submit", data, key="evidence-upload")
    assert ok(bank, customer, "ticket-evidence-submit", data, key="evidence-upload") == submitted
    assert post(bank, customer, "ticket-evidence-submit", data).status_code == 409
    current = ok(bank, other_staff, "state")["tickets"][0]
    assert current["evidenceRequest"]["status"] == "보완 자료 제출"
    assert len(current["attachments"]) == 1 and submitted["attachmentRevision"] == 1
    assert post(bank, staff, "attachment-read", {"id": submitted["attachmentId"]}).status_code == 404
    assert ok(bank, other_staff, "attachment-read", {"id": submitted["attachmentId"]})["content"] == data["attachment"]["content"]
    reply = {"id": ticket["id"], "reply": "증빙을 확인했습니다."}
    assert post(bank, other_staff, "reply", reply).status_code == 409
    ok(bank, other_staff, "reply", {**reply, "attachmentRevision": 1})


def test_general_ticket_attachment_bytes_assignment_and_customer_privacy(bank):
    a, b = login(bank), login(bank, username="personal-2")
    staff, other, admin = login(bank, "staff"), login(bank, "staff", "staff-2"), login(bank, "admin")
    content = "가상 고객의 합성 문의 자료\n실제 개인정보 없음".encode()
    ticket = ok(bank, a, "ticket", {"subject": "일반 문의 접수", "attachments": [file(content=content)]})
    customer = ok(bank, a, "state")["tickets"][0]
    assert customer["transferId"] is None and len(customer["attachments"]) == 1
    attachment = customer["attachments"][0]
    assert attachment["size"] == len(content) and attachment["sha256"] == hashlib.sha256(content).hexdigest()
    for token in (a, staff, admin):
        data = ok(bank, token, "attachment-read", {"id": attachment["id"]})
        assert base64.b64decode(data["content"]) == content
    for token in (b, other):
        assert post(bank, token, "attachment-read", {"id": attachment["id"]}).status_code == 404
    staff_view = ok(bank, staff, "state")["tickets"][0]
    assert staff_view["transfer"] is None and all(e["source"] != "합성 통화 전사" for e in staff_view["evidence"])
    with transaction(bank.app.state.engine) as session:
        docs = bank.app.state.assistant.documents_for(Banking(session, session.get(User, "staff-1")), None)[1]
        document = next(doc for doc in docs if doc["id"] == "TICKET-"+ticket["id"])
        assert "00:18" not in document["text"] and content.decode() not in document["text"]
        assert "고객 접수 원문" in document["location"]
    ok(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert post(bank, staff, "attachment-read", {"id": attachment["id"]}).status_code == 404
    assert ok(bank, other, "attachment-read", {"id": attachment["id"]})["sha256"] == attachment["sha256"]
    ok(bank, other, "reply", {"id": ticket["id"], "reply": "첨부 자료를 확인한 합성 답변입니다."})
    assert ok(bank, a, "state")["tickets"][0]["reply"].startswith("첨부 자료")
    assert ok(bank, b, "state")["tickets"] == []


def test_customer_replaces_attachment_preserving_previous_reply_and_assignment(bank):
    owner, other = login(bank), login(bank, username="personal-2")
    staff, next_staff, admin = login(bank, "staff"), login(bank, "staff", "staff-2"), login(bank, "admin")
    ticket = ok(bank, owner, "ticket", {"subject": "합성 문서 검토", "attachments": [file()]})
    identifier = ok(bank, owner, "state")["tickets"][0]["attachments"][0]["id"]
    reply = ok(bank, staff, "reply", {"id": ticket["id"], "reply": "기존 문서를 검토했습니다."})
    assert reply["attachmentIds"] == [identifier]
    data = {"id": identifier, "attachment": file("수정본.txt", b"New synthetic version"), "reason": "가상 문서 정정"}
    assert post(bank, other, "attachment-replace", data).status_code == 404
    assert post(bank, staff, "attachment-replace", data).status_code == 403
    replacement = ok(bank, owner, "attachment-replace", data, key="replace-document-once")
    assert ok(bank, owner, "attachment-replace", data, key="replace-document-once") == replacement
    assert post(bank, owner, "attachment-replace", data).status_code == 409
    new_id = replacement["attachment"]["id"]
    state = ok(bank, owner, "state")
    active = state["tickets"][0]
    assert active["status"] == "접수" and "reply" not in active
    assert active["attachmentRevision"] == 1
    entries = {item["id"]: item for item in active["attachments"]}
    assert entries[identifier]["replacedBy"] == new_id and entries[new_id]["replaces"] == identifier
    assert next(item for item in state["messages"] if item.get("type") == "attachment-revision")["prior"] == reply["id"]
    assert post(bank, staff, "reply", {"id": ticket["id"], "reply": "오래된 검토", "attachmentRevision": 0}).status_code == 409
    ok(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    for item in (identifier, new_id):
        assert post(bank, staff, "attachment-read", {"id": item}).status_code == 404
        assert ok(bank, next_staff, "attachment-read", {"id": item})
    updated_reply = ok(bank, next_staff, "reply", {"id": ticket["id"], "reply": "새 파일 확인", "attachmentRevision": 1})
    assert updated_reply["attachmentIds"] == [new_id]


def test_attachment_format_size_atomicity_and_request_limits(bank):
    token = login(bank)
    invalid = [file("../unsafe.txt"), file("wrong.pdf", b"plain text", "application/pdf"), file("empty.txt", b""),
               file("binary.txt", b"\xff"), file("large.txt", b"a"*1048577), {**file(), "content": "not-base64!"}]
    for item in invalid:
        assert post(bank, token, "ticket", {"subject": "실패 문의", "attachments": [file(), item]}).status_code in {400, 422}
    assert ok(bank, token, "state")["tickets"] == []
    assert post(bank, token, "ticket", {"subject": "초과", "attachments": [file()]*4}).status_code == 422
    large = file("large.txt", b"a"*1048576)
    result = ok(bank, token, "ticket", {"subject": "1MB 경계", "attachments": [large]})
    assert result["id"] and ok(bank, token, "state")["tickets"][0]["attachments"][0]["size"] == 1048576
    assert bank.post("/api/ticket", content=b"x"*4300000, headers={"Authorization": "Bearer "+token, "Content-Type": "application/json"}).status_code == 413
    assert post(bank, token, "state", {"padding": "x"*16000}).status_code == 413


def test_linked_ticket_attachment_idempotency_and_other_customer_transfer_rejection(bank):
    a, b = login(bank), login(bank, username="personal-2")
    row = transfer(bank, a)
    values = {"subject": "거래와 증빙", "transferId": row["id"], "attachments": [file("demo.pdf", b"%PDF-1.4\n%Synthetic test", "application/pdf")]}
    assert post(bank, b, "ticket", values).status_code == 404
    first = ok(bank, a, "ticket", values, key="attachment-ticket")
    assert ok(bank, a, "ticket", values, key="attachment-ticket") == first
    tickets = ok(bank, a, "state")["tickets"]
    assert len(tickets) == 1 and len(tickets[0]["attachments"]) == 1


def test_reassignment_ignores_legacy_read_caches_even_with_same_header(bank):
    customer, staff, admin = login(bank), login(bank, "staff"), login(bank, "admin")
    ticket = ok(bank, customer, "ticket", {"subject": "캐시 권한 검사", "attachments": [file()]})
    metadata = ok(bank, customer, "state")["tickets"][0]["attachments"][0]
    values = {"id": metadata["id"]}
    original = ok(bank, staff, "attachment-read", values, key="legacy-file")
    old_state = ok(bank, staff, "state", key="legacy-state")
    # Simulate caches made by an older server that cached arbitrary query headers.
    with transaction(bank.app.state.engine) as session:
        for key, operation, data, result in [("legacy-file", "attachment-read", values, original), ("legacy-state", "state", {}, old_state)]:
            session.add(Idempotency(user_id="staff-1", key=key, operation=operation,
                fingerprint=hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode()).hexdigest(), result=result))
    ok(bank, admin, "assign-ticket", {"id": ticket["id"], "assignee": "staff-2"})
    assert post(bank, staff, "attachment-read", values, key="legacy-file").status_code == 404
    assert ok(bank, staff, "state", key="legacy-state")["tickets"] == []


def test_cached_reply_still_requires_current_assignment(bank):
    customer, staff = login(bank), login(bank, "staff")
    ticket = ok(bank, customer, "ticket", {"subject": "답변 권한"})
    values = {"id": ticket["id"], "reply": "당시의 검토 답변"}
    original = ok(bank, staff, "reply", values, key="answered-once")
    assert ok(bank, staff, "reply", values, key="answered-once") == original
    with transaction(bank.app.state.engine) as session:
        session.get(Ticket, ticket["id"]).assignee = None
    assert post(bank, staff, "reply", values, key="answered-once").status_code == 404
    assert ok(bank, customer, "state")["tickets"][0]["reply"] == values["reply"]


def test_three_maximum_size_attachments_fit_ticket_request_limit(bank):
    token = login(bank)
    values = [file(f"synthetic-{index}.txt", bytes([65+index])*1048576) for index in range(3)]
    ticket = ok(bank, token, "ticket", {"subject": "파일 세 개의 크기 경계", "attachments": values})
    stored = next(t for t in ok(bank, token, "state")["tickets"] if t["id"] == ticket["id"])
    assert len(stored["attachments"]) == 3 and sum(a["size"] for a in stored["attachments"]) == 3145728
    final = stored["attachments"][-1]
    data = ok(bank, token, "attachment-read", {"id": final["id"]})
    assert hashlib.sha256(base64.b64decode(data["content"])).hexdigest() == final["sha256"]
