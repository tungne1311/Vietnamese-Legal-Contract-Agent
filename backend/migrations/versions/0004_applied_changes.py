"""Kết quả áp dụng đề xuất cho phiên bản sinh khi duyệt (việc 4.3) — docs/approvals.md.

`contract_versions.applied_changes`: chỉ có ở bản `origin = 'ap_dung'` — mỗi đề xuất đã chấp nhận
có được đưa vào văn bản không, ở Điều nào, vì sao không (mã, số, lý do; không chứa nội dung hợp
đồng).

Viết tay: autogenerate không so sánh ràng buộc CHECK. test_db.py kiểm tra CHECK trong cơ sở dữ
liệu khớp với models.py.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-09 11:20:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "contract_versions"
NAME = "ck_contract_versions_applied_changes"


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column("applied_changes", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.create_check_constraint(
        op.f(NAME), TABLE, "(origin = 'ap_dung') = (applied_changes IS NOT NULL)"
    )


def downgrade() -> None:
    # Giữ các phiên bản đã sinh (origin 'ap_dung' có từ 0001), chỉ bỏ phần kết quả áp dụng
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.drop_column(TABLE, "applied_changes")
