from alembic import context
from backend.db import make_engine
from backend.models import Base

config = context.config


def run(connection):
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    raise RuntimeError("SQLite 마이그레이션은 온라인 모드를 사용하세요.")
elif config.attributes.get("connection") is not None:
    run(config.attributes["connection"])
else:
    with make_engine().begin() as connection:
        run(connection)
