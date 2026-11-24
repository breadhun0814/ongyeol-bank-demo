"""Explicit, atomic, one-time import; the old SQLite file is opened read-only."""
import argparse
import json
import sqlite3
from pathlib import Path

from sqlalchemy import select

from .db import make_engine, migrate, seed, transaction
from .domain import require, uid
from .models import (Account, Deposit, Idempotency, Invoice, Message, Meta, Notice,
                     Organization, Preview, Schedule, Settlement, Ticket, Transfer)


def import_legacy(source, engine):
    source = Path(source).resolve()
    require(engine.url.database == ":memory:" or Path(engine.url.database).resolve() != source, "원본과 대상 파일을 다르게 지정해 주세요.")
    with sqlite3.connect(source.as_uri() + "?mode=ro", uri=True) as old:
        row = old.execute("SELECT body FROM demo WHERE id=1").fetchone()
        require(row, "기존 데모 데이터를 찾을 수 없습니다.")
        state = json.loads(row[0])
    migrate(engine)
    seed(engine)
    with transaction(engine) as s:
        require(not s.get(Meta, "legacy-import"), "이미 이전한 데이터베이스입니다.", 409)
        # Refuse to overwrite any work, including a preview or a card/clock change.
        for model in [Transfer, Schedule, Message, Ticket, Settlement, Preview, Idempotency, Notice]:
            require(s.scalar(select(model).limit(1)) is None, "사용 중인 대상 DB입니다. 새 파일 경로로 이전해 주세요.", 409)
        require(s.get(Meta, "clock").body["day"] == 0, "대상 DB에 모의 시계 변경이 있습니다.", 409)
        for a in s.scalars(select(Account)):
            require(a.balance == 3850000 and not a.locked and not a.delayed and a.version == 1, "대상 계좌가 변경되었습니다.", 409)
        for o in s.scalars(select(Organization)):
            require(not o.rule and o.version == 1, "대상 기업이 변경되었습니다.", 409)
        account = s.get(Account, "customer-1")
        account.balance, account.locked = state["balance"], state["locked"]
        account.delayed, account.version = state["delayed"], state["version"]
        from datetime import date, timedelta
        clock = s.get(Meta, "clock")
        day = state.get("day", 0)
        clock.body = {"day": day, "baseDate": (date.fromisoformat(clock.body["baseDate"]) - timedelta(days=day)).isoformat()}
        for model, key in [(Transfer, "transfers"), (Schedule, "schedules")]:
            for item in state.get(key, []):
                s.add(model(id=item["id"], owner=account.owner, amount=item["amount"], body={k: v for k, v in item.items() if k not in {"id", "amount"}}))
        s.flush()
        for text in reversed(state.get("notices", [])):
            s.add(Notice(id=uid(), owner=account.owner, body={"text": text}))
        for item in state.get("tickets", []):
            s.add(Ticket(id=item["id"], owner=account.owner, transfer_id=item["transferId"], assignee="staff-1",
                         body={k: v for k, v in item.items() if k not in {"id", "transferId"}} | {"reviews": []}))
        histories = {account.owner: state.get("messages", [])}
        histories.update({{"business": "org-1", "staff": "staff-1", "admin": "admin-1"}[role]: messages for role, messages in state.get("roleMessages", {}).items()})
        for audience, messages in histories.items():
            for item in messages:
                # Old unconfirmed buttons cannot authorize a new API transaction.
                body = {k: v for k, v in item.items() if k != "proposal"}
                s.add(Message(id=body["id"], audience=audience, body=body))
        org = s.get(Organization, "org-1")
        org.rule, org.version = state.get("rule", False), state["version"]
        for old in s.scalars(select(Invoice).where(Invoice.owner == org.owner)):
            s.delete(old)
        for old in s.scalars(select(Deposit).where(Deposit.owner == org.owner)):
            s.delete(old)
        s.flush()
        for item in state["invoices"]:
            s.add(Invoice(owner=org.owner, id=item["id"], amount=item["amount"], paid=item["paid"], body={k: v for k, v in item.items() if k not in {"id", "amount", "paid"}}))
        for item in state["deposits"]:
            s.add(Deposit(owner=org.owner, id=item["id"], amount=item["amount"], body={k: v for k, v in item.items() if k not in {"id", "amount"}}))
        for item in state.get("settlements", []):
            s.add(Settlement(id=item["id"], owner=org.owner, total=item["total"], body={k: v for k, v in item.items() if k not in {"id", "total"}}))
        s.add(Meta(key="legacy-import", body={"source": source.name}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="기존 Node 데모 DB를 새 Python DB로 이전합니다.")
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    args = parser.parse_args()
    require(Path(args.source).resolve() != Path(args.target).resolve(), "원본과 대상 파일을 다르게 지정해 주세요.")
    engine = make_engine(args.target)
    try:
        import_legacy(args.source, engine)
        print("이전 완료 · 기존 고객과 기업은 1번 계정에 연결되었습니다.")
    finally:
        engine.dispose()
