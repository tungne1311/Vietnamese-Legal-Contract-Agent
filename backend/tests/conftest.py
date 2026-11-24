from pathlib import Path

import pytest

from legal_agent.config import REPO_ROOT

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def fixture_text():
    def _read(name: str) -> str:
        return (FIXTURES_DIR / name).read_text(encoding="utf-8")

    return _read


@pytest.fixture(scope="module")
def pg_engine():
    """Database PostgreSQL tạm, đã chạy migration — mỗi file test một database (tests/pg.py)."""
    from pg import temporary_database  # import ở đây: cần extra [api] (SQLAlchemy, Alembic)

    with temporary_database() as engine:
        yield engine


@pytest.fixture
def knowledge_dir() -> Path:
    return REPO_ROOT / "data" / "knowledge"
