import os
from datetime import datetime, timedelta, timezone
from contextlib import contextmanager, nullcontext
from pathlib import Path
from threading import RLock

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, event, select, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from .models import Account, CardProfile, Deposit, Invoice, Meta, Organization, User

ROOT = Path(__file__).resolve().parents[1]


def make_engine(path=None):
    path = path or os.environ.get("BANK_DB", str(ROOT / "bank-api.sqlite"))
    url = "sqlite+pysqlite:///:memory:" if path == ":memory:" else "sqlite+pysqlite:///" + str(Path(path).resolve())
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30},
                           **({"poolclass": StaticPool} if path == ":memory:" else {}))
    if path == ":memory:":
        engine._bank_lock = RLock()  # StaticPool shares one SQLite connection.

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA busy_timeout=30000")

    return engine


def migrate(engine):
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, "head")


@contextmanager
def transaction(engine):
    # Acquire the SQLite writer lock before reading a balance or confirmation.
    # All domain writes and the idempotency result commit together.
    with getattr(engine, "_bank_lock", nullcontext()), Session(engine, expire_on_commit=False) as session:
        session.execute(text("BEGIN IMMEDIATE"))
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise


def seed(engine):
    from .foreign_exchange import ensure_demo_balances
    with transaction(engine) as s:
        if s.get(Meta, "seed"):
            for account in s.scalars(select(Account)):
                ensure_demo_balances(s, account.owner)
                if not s.get(CardProfile, account.owner):
                    s.add(CardProfile(owner=account.owner, daily_limit=1000000, revision=1, body={"lost": False, "replacement": "없음", "reissues": 0}))
            clock = s.get(Meta, "clock")
            if "baseDate" not in clock.body:
                today = datetime.now(timezone(timedelta(hours=9))).date()
                clock.body = {**clock.body, "baseDate": (today - timedelta(days=clock.body["day"])).isoformat()}
            return
        for role, identities in {
            "personal": [("personal-1", "customer-1", "개인 고객"), ("personal-2", "customer-2", "개인 고객 2")],
            "business": [("business-1", "org-1", "기업 담당자"), ("business-2", "org-2", "기업 담당자 2")],
            "staff": [("staff-1", "staff-1", "은행 직원"), ("staff-2", "staff-2", "은행 직원 2")],
            "admin": [("admin-1", "admin-1", "관리자")],
        }.items():
            for uid, owner, name in identities:
                s.add(User(id=uid, role=role, owner=owner, name=name))
        s.flush()
        for owner in ["customer-1", "customer-2"]:
            s.add(Account(owner=owner, balance=3850000, locked=False, delayed=False, version=1))
        for owner in ["org-1", "org-2"]:
            s.add(Organization(owner=owner, rule=False, version=1))
        s.flush()
        for owner in ["customer-1", "customer-2"]:
            ensure_demo_balances(s, owner)
            s.add(CardProfile(owner=owner, daily_limit=1000000, revision=1, body={"lost": False, "replacement": "없음", "reissues": 0}))
        for owner in ["org-1", "org-2"]:
            s.add(Invoice(owner=owner, id="INV-204", amount=750000, paid=0,
                          body={"customer": "모아스튜디오", "due": "11.30"}))
            for did, amount in [("D-101", 300000), ("D-102", 450000)]:
                s.add(Deposit(owner=owner, id=did, amount=amount, body={"invoice": "INV-204"}))
        s.add(Meta(key="clock", body={"day": 0, "baseDate": datetime.now(timezone(timedelta(hours=9))).date().isoformat()}))
        s.add(Meta(key="seed", body={"version": 1}))
