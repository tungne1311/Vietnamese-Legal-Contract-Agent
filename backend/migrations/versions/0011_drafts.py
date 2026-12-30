"""Dự thảo soạn từ mẫu của X (việc 6.4) — docs/drafting.md.

`contract_versions.origin` thêm `du_thao`: phiên bản 1 của một hợp đồng do hệ thống ghép từ hợp
đồng mẫu của X và thông tin người soạn đưa. `contract_versions.draft`: chỉ có ở bản `du_thao` —
mẫu nào, những thông tin nào đã điền (mã), còn bao nhiêu ô trống, điều khoản ưa dùng nào được
thêm, kết quả tự rà soát (mã item, số) — không chứa nội dung hợp đồng.

Viết tay: autogenerate không so sánh ràng buộc CHECK. test_db.py kiểm tra CHECK trong cơ sở dữ
liệu khớp với models.py.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-31 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "contract_versions"
ORIGIN = "ck_contract_versions_origin"
DRAFT = "ck_contract_versions_draft"


def upgrade() -> None:
    op.drop_constraint(op.f(ORIGIN), TABLE, type_="check")
    op.create_check_constraint(op.f(ORIGIN), TABLE, "origin IN ('upload', 'ap_dung', 'du_thao')")
    op.add_column(TABLE, sa.Column("draft", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.create_check_constraint(op.f(DRAFT), TABLE, "(origin = 'du_thao') = (draft IS NOT NULL)")


def downgrade() -> None:
    # Giữ các dự thảo đã soạn như file tải lên (vẫn mở, rà soát được); chỉ mất phần thông tin soạn
    op.drop_constraint(op.f(DRAFT), TABLE, type_="check")
    op.drop_column(TABLE, "draft")
    op.execute(f"UPDATE {TABLE} SET origin = 'upload' WHERE origin = 'du_thao'")
    op.drop_constraint(op.f(ORIGIN), TABLE, type_="check")
    op.create_check_constraint(op.f(ORIGIN), TABLE, "origin IN ('upload', 'ap_dung')")
