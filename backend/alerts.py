"""In-app alerts for committed synthetic financial changes, never external messages."""
from sqlalchemy import select

from .domain import require, stamp, uid, won
from .models import NotificationEvent, NotificationRule


def view(row):
    return {"id": row.id, "revision": row.revision, **row.body}


def state(bank):
    rules = [row for row in bank.rows(NotificationRule) if not row.body.get("deleted")]
    events = list(bank.s.scalars(select(NotificationEvent).where(NotificationEvent.owner == bank.owner).order_by(NotificationEvent.sequence.desc()).limit(51)))
    return {"rules": [view(row) for row in rules], "events": [{"sequence": row.sequence, "ruleId": row.rule_id, **row.body} for row in events[:50]], "olderEventsOmitted": len(events)>50}


def route(bank, path, data):
    if path == "alert-list":
        return state(bank)
    if path == "alert-create":
        require(sum(not row.body.get("deleted") for row in bank.rows(NotificationRule)) < 10, "맞춤 알림은 10개까지 저장할 수 있습니다.")
        row = NotificationRule(id=uid(), owner=bank.owner, revision=1, body={**data, "createdAt": stamp(), "changes": []})
        bank.s.add(row)
        return view(row)
    row = bank.s.get(NotificationRule, data["id"])
    require(row and row.owner == bank.owner and not row.body.get("deleted"), "이 고객의 맞춤 알림을 찾을 수 없습니다.", 404)
    require(row.revision == data["revision"], "다른 화면에서 알림을 변경했습니다. 다시 조회해 주세요.", 409)
    before = {key: row.body[key] for key in ("name", "kind", "threshold", "sourceKind", "enabled")}
    after = {key: value for key, value in data.items() if key not in {"id", "revision"}} if path == "alert-update" else {"deleted": True, "enabled": False}
    row.body = {**row.body, **after, "changes": [*row.body.get("changes", []), {"at": stamp(), "before": before, "after": after}][-30:]}
    row.revision += 1
    return view(row)


def evaluate(bank, owner, kind, amount, before, after, source_key):
    from .preferences import view as preferences
    enabled = preferences(bank, owner)["notifications"]
    for row in bank.rows(NotificationRule, owner):
        rule = row.body
        if not rule["enabled"] or rule.get("deleted"):
            continue
        hit = before >= rule["threshold"] > after if rule["kind"] == "balance-below" else after < before and amount >= rule["threshold"] and rule["sourceKind"] in {"all", kind}
        if not hit:
            continue
        previous = bank.s.scalar(select(NotificationEvent).where(NotificationEvent.rule_id == row.id, NotificationEvent.source_key == source_key))
        if previous:
            continue
        text = ("입출금 잔액이 "+won(rule["threshold"])+" 미만이 되었습니다. 현재 "+won(after)) if rule["kind"] == "balance-below" else ("기준 "+won(rule["threshold"])+" 이상의 출금 "+won(amount)+"을 기록했습니다.")
        text = "맞춤 알림 · "+rule["name"]+" · "+text
        bank.s.add(NotificationEvent(owner=owner, rule_id=row.id, source_key=source_key, body={"at": stamp(), "name": rule["name"],
            "ruleRevision": row.revision, "kind": rule["kind"], "sourceKind": kind, "threshold": rule["threshold"],
            "amount": amount, "balanceAfter": after, "noticeCreated": enabled, "text": text}))
        if enabled:
            bank.notify(owner, text)
