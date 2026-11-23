"""Môi trường chạy migration của Alembic — xem docs/database.md.

Địa chỉ cơ sở dữ liệu lấy từ LCA_DATABASE_URL (config.py). Test truyền sẵn một kết nối qua
`config.attributes["connection"]`.
"""

import logging

from alembic import context
from sqlalchemy import Connection

from legal_agent.config import get_settings
from legal_agent.db import make_engine
from legal_agent.db.models import SQLModel

config = context.config
target_metadata = SQLModel.metadata

if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)-5.5s [%(name)s] %(message)s")
    logging.getLogger("alembic").setLevel(logging.INFO)


def _configure(**kwargs: object) -> None:
    context.configure(target_metadata=target_metadata, compare_server_default=True, **kwargs)


def _run(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_offline() -> None:
    """`alembic upgrade head --sql`: in câu lệnh SQL thay vì chạy."""
    _configure(
        url=get_settings().database_url.get_secret_value(),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = make_engine(get_settings().database_url.get_secret_value())
    try:
        with engine.connect() as connection:
            _run(connection)
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
