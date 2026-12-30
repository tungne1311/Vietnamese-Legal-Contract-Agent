"""Cách kiểm `ngoai_checklist`: rủi ro checklist chưa hỏi, Agent tự nêu rồi tra luật (việc 5.5).

`findings.method` nhận thêm `ngoai_checklist` (docs/open-issues.md). Viết tay: autogenerate không
so sánh ràng buộc CHECK; test_db.py kiểm tra CHECK trong cơ sở dữ liệu khớp với models.py.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-30 23:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "findings"
NAME = "ck_findings_method"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(
        op.f(NAME), TABLE, "method IN ('missing', 'rule', 'llm', 'can_cu', 'ngoai_checklist')"
    )


def downgrade() -> None:
    # Bản cũ không có ngoai_checklist: xóa các đề xuất đó (cùng quyết định của chúng, theo khóa
    # ngoại)
    op.execute(f"DELETE FROM {TABLE} WHERE method = 'ngoai_checklist'")
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(op.f(NAME), TABLE, "method IN ('missing', 'rule', 'llm', 'can_cu')")
