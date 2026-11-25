from sqlalchemy import select

from .domain import require, stamp
from .models import AccountPreference, LoginEvent, Notice


def view(bank, owner=None):
    row = bank.s.get(AccountPreference, owner or bank.owner)
    return {"accountAlias": "온결 입출금", "notifications": True, **(row.body if row else {})}


def notifications(bank):
    rows = sorted(bank.rows(Notice), key=lambda r: (r.body.get("at", ""), r.id))
    return [{"id": row.id, "at": row.body.get("at"), "readAt": row.body.get("readAt"), "text": row.body["text"]} for row in reversed(rows)]


def route(bank, path, data):
    if path == "login-history":
        rows = list(bank.s.scalars(select(LoginEvent).where(LoginEvent.user_id == bank.user.id).order_by(LoginEvent.sequence.desc()).limit(51)))
        return {"logins": [r.body for r in rows[:50]], "olderOmitted": len(rows)>50}
    if path == "preferences-update":
        row = bank.s.get(AccountPreference, bank.owner)
        previous = view(bank)
        changes = [*previous.get("changes", []), {"at": stamp(), "by": bank.user.id, "before": {k: previous[k] for k in ("accountAlias", "notifications")}, "after": data}][-20:]
        body = {**previous, **data, "changes": changes}
        if row:
            row.body = body
        else:
            bank.s.add(AccountPreference(owner=bank.owner, body=body))
        return {"saved": True, **body}
    rows = bank.rows(Notice)
    if path == "notifications-read":
        identifiers = set(data["ids"])
        rows = [r for r in rows if r.id in identifiers]
        require(len(rows) == len(identifiers), "읽음 처리할 알림을 찾을 수 없습니다.", 404)
    count = 0
    for row in rows:
        if not row.body.get("readAt"):
            row.body = {**row.body, "readAt": stamp()}
            count += 1
    return {"marked": count}
