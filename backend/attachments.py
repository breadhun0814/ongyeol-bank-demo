"""Local attachment bytes are returned only after current ticket ownership/assignment checks."""
import base64
import binascii
import hashlib
import re
from pathlib import PurePosixPath

from sqlalchemy import select

from .domain import require, stamp, uid
from .models import TicketAttachment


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
    for data, content in decoded:
        bank.s.add(TicketAttachment(id=uid(), ticket_id=ticket.id, owner=ticket.owner, filename=data["filename"], content=content,
            body={"mediaType": data["mediaType"], "size": len(content), "sha256": hashlib.sha256(content).hexdigest(), "createdAt": stamp()}))


def read(bank, identifier):
    row = bank.s.get(TicketAttachment, identifier)
    require(row and bank.role in {"personal", "staff", "admin"} and any(ticket.id == row.ticket_id for ticket in bank.visible_tickets()),
            "현재 조회 가능한 문의의 첨부 파일이 아닙니다.", 404)
    return {**metadata(row), "content": base64.b64encode(row.content).decode("ascii")}
