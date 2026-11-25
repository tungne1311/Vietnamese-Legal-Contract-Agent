"""PostgreSQL cho test: tạo database tạm, chạy migration, xóa khi xong.

Cần `docker compose up -d postgres`. Không kết nối được thì bỏ qua test (cuối kết quả pytest có dòng
cảnh báo, xem conftest.py); đặt LCA_REQUIRE_DB=1 để báo LỖI thay vì bỏ qua — dùng khi cần chắc chắn
đã chạy đủ test. Đổi server bằng LCA_TEST_DATABASE_URL (trỏ tới database `postgres` để có quyền
CREATE DATABASE).
"""

import os
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, create_engine, make_url, text
from sqlalchemy.exc import OperationalError

BACKEND = Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get(
    "LCA_TEST_DATABASE_URL",
    "postgresql+psycopg://legal_agent:legal_agent_dev@127.0.0.1:5432/postgres",
)
# conftest.py đếm các test bị bỏ qua có lý do này để cảnh báo cuối kết quả
NO_DATABASE = "Không có PostgreSQL để test (docker compose up -d postgres)"


def database_required() -> bool:
    return os.environ.get("LCA_REQUIRE_DB", "").strip().lower() in ("1", "true", "yes")


def alembic_config(connection: Connection) -> Config:
    config = Config()
    config.set_main_option("script_location", str(BACKEND / "migrations"))
    config.attributes["connection"] = connection
    return config


@contextmanager
def temporary_database(url: str = TEST_URL) -> Iterator[Engine]:
    admin = create_engine(url, isolation_level="AUTOCOMMIT", connect_args={"connect_timeout": 3})
    name = f"legal_agent_test_{uuid.uuid4().hex[:8]}"
    try:
        with admin.connect() as conn:
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    except OperationalError:
        admin.dispose()
        if database_required():
            pytest.fail(f"{NO_DATABASE} — LCA_REQUIRE_DB đang bật", pytrace=False)
        pytest.skip(NO_DATABASE)
    engine = create_engine(make_url(url).set(database=name))
    try:
        with engine.begin() as conn:
            command.upgrade(alembic_config(conn), "head")
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        admin.dispose()
