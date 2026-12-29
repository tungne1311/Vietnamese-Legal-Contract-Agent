"""Cách kiểm `can_cu`: văn bản hết hiệu lực ở phần "Căn cứ" của hợp đồng (việc 5.4).

`findings.method` nhận thêm `can_cu` (docs/legal-bases.md). Viết tay: autogenerate không so sánh
ràng buộc CHECK; test_db.py kiểm tra CHECK trong cơ sở dữ liệu khớp với models.py.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-30 18:00:00
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "findings"
NAME = "ck_findings_method"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(op.f(NAME), TABLE, "method IN ('missing', 'rule', 'llm', 'can_cu')")


def downgrade() -> None:
    # Bản cũ không có can_cu: xóa các đề xuất đó (cùng quyết định của chúng, theo khóa ngoại)
    op.execute(f"DELETE FROM {TABLE} WHERE method = 'can_cu'")
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(op.f(NAME), TABLE, "method IN ('missing', 'rule', 'llm')")
