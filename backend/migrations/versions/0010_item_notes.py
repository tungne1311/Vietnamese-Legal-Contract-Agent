"""Ghi chú áp dụng của item checklist (việc 6.2) — docs/item-notes.md.

Bảng `item_notes`: trưởng phòng viết ghi chú cho một item từ các lý do luật sư Từ chối đề xuất của
item đó; mỗi lần rà soát đưa ghi chú đang dùng vào câu hỏi cho LLM. Sửa = thêm dòng mới trỏ về
dòng cũ (`replaces_id`), dòng cũ thôi dùng; mỗi item tối đa một ghi chú đang dùng (index UNIQUE một
phần). Không gắn với hợp đồng nào nên không bị xóa khi xóa hợp đồng theo yêu cầu.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-30 23:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "item_notes"


def _not_blank(column: str) -> str:
    return f"({column} IS NOT NULL AND length(btrim({column})) > 0)"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("item", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("replaces_id", sa.BigInteger(), nullable=True),
        sa.Column("created_by", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("retired_by", sa.BigInteger(), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retire_note", sa.Text(), nullable=True),
        sa.CheckConstraint(_not_blank("item"), name=op.f("ck_item_notes_item")),
        sa.CheckConstraint(
            f"{_not_blank('body')} AND length(body) <= 600", name=op.f("ck_item_notes_body")
        ),
        sa.CheckConstraint(
            "(retired_by IS NULL) = (retired_at IS NULL)", name=op.f("ck_item_notes_retired_by")
        ),
        sa.CheckConstraint(
            "retire_note IS NULL OR retired_at IS NOT NULL", name=op.f("ck_item_notes_retire_note")
        ),
        sa.ForeignKeyConstraint(
            ["replaces_id"],
            ["item_notes.id"],
            name=op.f("fk_item_notes_replaces_id_item_notes"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["users.id"],
            name=op.f("fk_item_notes_created_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["retired_by"],
            ["users.id"],
            name=op.f("fk_item_notes_retired_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_item_notes")),
    )
    for column in ("replaces_id", "created_by", "retired_by"):
        op.create_index(op.f(f"ix_item_notes_{column}"), TABLE, [column], unique=False)
    op.create_index(
        "uq_item_notes_active_item",
        TABLE,
        ["item"],
        unique=True,
        postgresql_where=sa.text("retired_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table(TABLE)  # xóa cùng các index và ràng buộc của bảng
