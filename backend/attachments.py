"""Local attachment bytes are returned only after current ticket ownership/assignment checks."""
import base64
import binascii
import hashlib
import re
from pathlib import PurePosixPath

from sqlalchemy import select

from .domain import require, stamp, uid
from .models import Message, Ticket, TicketAttachment


def metadata(row):
    return {"id": row.id, "filename": row.filename, **row.body}


def listed(bank, ticket_id):
    rows = bank.s.scalars(select(TicketAttachment).where(TicketAttachment.ticket_id == ticket_id))
    return [metadata(row) for row in rows]


def decode(data):
    name = data["filename"]
    require(not re.search(r"[\\/:\x00-\x1f]", name) and name not in {".", ".."}, "첨부 파일 이름을 확인해 주세요.")
    extensions = {"text/plain": {".txt"}, "application/pdf": {".pdf"}, "image/png": {".png"}, "image/jpeg": {".jpg", ".jpeg"}}
    require(PurePosixPath(name).suffix.lower() in extensions[data["mediaType"]], "TXT·PDF·PNG·JPG 파일을 첨부해 주세요.")
    try:
        content = base64.b64decode(data["content"], validate=True)
    except (ValueError, binascii.Error):
        require(False, "첨부 파일 내용을 확인할 수 없습니다.")
    require(0 < len(content) <= 1048576, "파일 한 개는 1MB 이하여야 합니다.")
    kind = data["mediaType"]
    if kind == "text/plain":
        try:
            content.decode("utf-8-sig")
        except UnicodeError:
            require(False, "텍스트 파일은 UTF-8 형식으로 저장해 주세요.")
        require(b"\x00" not in content, "텍스트 파일에 지원하지 않는 내용이 있습니다.")
    else:
        signature = {"application/pdf": b"%PDF-", "image/png": b"\x89PNG\r\n\x1a\n", "image/jpeg": b"\xff\xd8\xff"}[kind]
        require(content.startswith(signature), "선택한 파일 종류와 내용이 일치하지 않습니다.")
    return content


def add(bank, ticket, attachments):
    decoded = [(data, decode(data)) for data in attachments]
    identifiers = []
    for data, content in decoded:
        identifier = uid()
        bank.s.add(TicketAttachment(id=identifier, ticket_id=ticket.id, owner=ticket.owner, filename=data["filename"], content=content,
            body={"mediaType": data["mediaType"], "size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "createdAt": stamp()}))
        identifiers.append(identifier)
    return identifiers


def request_evidence(bank, data):
    ticket = next((row for row in bank.visible_tickets() if row.id == data["id"]), None)
    require(ticket and ticket.body["status"] == "접수", "보완을 요청할 접수 문의를 확인해 주세요.", 409)
    current = ticket.body.get("evidenceRequest")
    require(not current or current["status"] != "보완 대기", "고객이 제출할 자료 요청이 이미 있습니다.", 409)
    request = {"id": uid(), "text": data["request"], "status": "보완 대기", "at": stamp()}
    ticket.body = {**ticket.body, "evidenceRequest": request, "reviews": [*ticket.body.get("reviews", []),
                   {"action": "자료 보완 요청", "reason": request["text"], "requestId": request["id"],
                    "by": bank.user.id, "at": request["at"]}]}
    bank.message("문의 자료 보완 요청 · " + request["text"], owner=ticket.owner, ticketId=ticket.id,
                 type="ticket-evidence-request")
    return request


def submit_evidence(bank, data):
    ticket = bank.s.get(Ticket, data["id"])
    require(ticket and ticket.owner == bank.owner, "현재 고객의 문의를 찾을 수 없습니다.", 404)
    request = ticket.body.get("evidenceRequest")
    require(ticket.body["status"] == "접수" and request and request["id"] == data["requestId"]
            and request["status"] == "보완 대기", "현재 보완 요청을 다시 확인해 주세요.", 409)
    identifier, = add(bank, ticket, [data["attachment"]])
    at = stamp()
    revision = ticket.body.get("attachmentRevision", 0) + 1
    ticket.body = {**ticket.body, "attachmentRevision": revision,
                   "evidenceRequest": {**request, "status": "보완 자료 제출", "attachmentId": identifier},
                   "reviews": [*ticket.body.get("reviews", []), {"action": "보완 자료 제출", "by": bank.user.id,
                    "at": at, "requestId": request["id"], "attachmentId": identifier}]}
    bank.message("문의 보완 자료를 제출했습니다. 담당자가 확인합니다.", ticketId=ticket.id,
                 type="ticket-evidence-submitted", attachmentIds=[identifier])
    return {"ticketId": ticket.id, "attachmentId": identifier, "attachmentRevision": revision}


def replace(bank, data):
    original = bank.s.get(TicketAttachment, data["id"])
    require(original and original.owner == bank.owner, "현재 고객의 문의 첨부를 찾을 수 없습니다.", 404)
    ticket = bank.s.get(Ticket, original.ticket_id)
    require(ticket and ticket.owner == bank.owner, "현재 고객의 문의 첨부를 찾을 수 없습니다.", 404)
    require(not original.body.get("replacedBy"), "이미 바뀐 첨부입니다. 최신 첨부를 다시 확인해 주세요.", 409)
    attachment = data["attachment"]
    content = decode(attachment)
    digest = hashlib.sha256(content).hexdigest()
    require(digest != original.body["sha256"], "기존과 다른 수정 파일을 첨부해 주세요.")
    at = stamp()
    previous = None
    if ticket.body.get("reply"):
        previous = ticket.body.get("replyMessageId")
        if not previous:
            messages = bank.s.scalars(select(Message).where(Message.audience == bank.owner).order_by(Message.sequence.desc()))
            prior = next((row for row in messages if row.body.get("ticketId") == ticket.id and row.body.get("type") == "reply"), None)
            previous = prior.id if prior else None
    updated = TicketAttachment(id=uid(), ticket_id=ticket.id, owner=ticket.owner, filename=attachment["filename"], content=content,
        body={"mediaType": attachment["mediaType"], "size": len(content), "sha256": digest, "createdAt": at, "replaces": original.id})
    bank.s.add(updated)
    original.body = {**original.body, "replacedBy": updated.id}
    body = {key: value for key, value in ticket.body.items() if key not in {"reply", "replyMessageId"}}
    revision = body.get("attachmentRevision", 0) + 1
    ticket.body = {**body, "status": "접수", "attachmentRevision": revision,
        "reviews": [*body.get("reviews", []), {"action": "첨부 변경", "by": bank.user.id, "at": at,
                        "reason": data["reason"], "fromAttachment": original.id, "toAttachment": updated.id}]}
    bank.message("문의 첨부가 변경되어 담당자가 다시 검토합니다.", ticketId=ticket.id,
                 type="attachment-revision", prior=previous,
                 evidence=bank.evidence([original.id, updated.id], "문의 첨부 변경 · " + data["reason"]))
    return {"ticketId": ticket.id, "attachment": metadata(updated), "attachmentRevision": revision}


def read(bank, identifier):
    row = bank.s.get(TicketAttachment, identifier)
    require(row and bank.role in {"personal", "staff", "admin"} and any(ticket.id == row.ticket_id for ticket in bank.visible_tickets()),
            "현재 조회 가능한 문의의 첨부 파일이 아닙니다.", 404)
    return {**metadata(row), "content": base64.b64encode(row.content).decode("ascii")}
