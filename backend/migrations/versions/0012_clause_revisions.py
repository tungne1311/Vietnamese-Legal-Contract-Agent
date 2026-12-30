"""Quản lý kho điều khoản ưa dùng (việc 6.5) — docs/preferred-clauses.md.

Câu chữ của một điều khoản trong kho không bao giờ bị sửa tại chỗ:
- `replaces_id`: trưởng phòng sửa một điều khoản đang dùng → thêm dòng mới (đã duyệt) trỏ về dòng
  cũ, dòng cũ ngừng dùng. Mỗi dòng có tối đa một bản sửa (UNIQUE): bấm hai lần không ra hai bản.
- `merged_into_id`: gộp hai điều khoản gần giống nhau → dòng bị gộp ngừng dùng, trỏ tới dòng được
  giữ.

Các dòng được trỏ tới đều đã duyệt nên không bị xóa khi xóa hợp đồng theo yêu cầu (chỉ đề nghị
chờ duyệt / bị từ chối bị xóa) — khóa ngoại RESTRICT.

Viết tay: autogenerate không so sánh ràng buộc CHECK. test_db.py kiểm tra CHECK trong cơ sở dữ
liệu khớp với models.py.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-30 18:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "preferred_clauses"


def upgrade() -> None:
    for column in ("replaces_id", "merged_into_id"):
        op.add_column(TABLE, sa.Column(column, sa.BigInteger(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_preferred_clauses_{column}_preferred_clauses"),
            TABLE,
            TABLE,
            [column],
            ["id"],
            ondelete="RESTRICT",
        )
    op.create_unique_constraint(op.f("uq_preferred_clauses_replaces_id"), TABLE, ["replaces_id"])
    op.create_index(
        op.f("ix_preferred_clauses_merged_into_id"), TABLE, ["merged_into_id"], unique=False
    )
    op.create_check_constraint(
        op.f("ck_preferred_clauses_replaces"), TABLE, "replaces_id IS NULL OR replaces_id <> id"
    )
    op.create_check_constraint(
        op.f("ck_preferred_clauses_merged"),
        TABLE,
        "merged_into_id IS NULL OR (status = 'ngung_dung' AND merged_into_id <> id)",
    )


def downgrade() -> None:
    for column in ("merged_into_id", "replaces_id"):
        op.drop_column(TABLE, column)  # xóa cùng khóa ngoại, index, UNIQUE và CHECK của cột
