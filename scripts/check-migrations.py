"""Isolated 0.3 schema upgrade, saved session/preview, schema drift and full round trip."""
import hashlib
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from backend.app import create_app
from backend.ai.provider import AIConfig
from backend.db import ROOT, make_engine, migrate, seed, transaction
from backend.models import Account, AuthSession, Meta, Organization, Preview, User
from tests_helpers import ok


def alembic(engine, operation, revision=None):
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        getattr(command, operation)(config, revision) if revision is not None else getattr(command, operation)(config)


def main():
    with tempfile.TemporaryDirectory(prefix="ongyeol-migration-") as directory:
        path = Path(directory) / "bank.sqlite"
        engine = make_engine(str(path))
        alembic(engine, "upgrade", "20261124_ai")
        token = "synthetic-session-for-migration-check"
        with transaction(engine) as session:
            session.add(User(id="personal-1", role="personal", owner="customer-1", name="이전 고객"))
            session.add(User(id="personal-2", role="personal", owner="customer-2", name="이전 고객 2"))
            session.add(Account(owner="customer-1", balance=123456, locked=False, delayed=False, version=13))
            session.add(Account(owner="customer-2", balance=654321, locked=False, delayed=False, version=1))
            session.add(Organization(owner="org-1", rule=False, version=1))
            session.add(Organization(owner="org-2", rule=False, version=1))
            session.add(Meta(key="clock", body={"day": 5}))
            session.add(Meta(key="seed", body={"version": 1}))
            session.flush()
            session.add(AuthSession(token_hash=hashlib.sha256(token.encode()).hexdigest(), user_id="personal-1", expires=int(time.time())+3600))
            session.add(Preview(id="old-preview", user_id="personal-1", kind="transfer-preview", expires=int(time.time())+600,
                                body={"recipient": "이전 승인 고객", "amount": 1000, "balance": 123456, "version": 13}))
        migrate(engine)
        seed(engine)
        alembic(engine, "check")
        engine.dispose()
        with TestClient(create_app(str(path), ai_config=AIConfig(mode="off"), ai_cache_dir=Path(directory)/"ai", local_demo=True), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            state = ok(client, token, "state")
            assert state["balance"] == 123456 and state["accountVersion"] == 13 and state["day"] == 5
            assert state["clockDate"] and state["card"]["dailyLimit"] == 1000000
            result = ok(client, token, "transfer-confirm", {"id": "old-preview"})
            assert ok(client, token, "transfer-confirm", {"id": "old-preview"}) == result
            assert ok(client, token, "state")["balance"] == 122456
        with engine.connect() as connection:
            assert list(connection.execute(text("PRAGMA foreign_key_check"))) == []
        alembic(engine, "downgrade", "base")
        assert set(inspect(engine).get_table_names()) <= {"alembic_version"}
        alembic(engine, "upgrade", "head")
        alembic(engine, "check")
        engine.dispose()
        print("PASS: 0.3 스키마의 잔액·버전·시계·세션·승인 유지, 현재 모델과 schema 일치, 외래 키, base 왕복")


if __name__ == "__main__":
    main()
