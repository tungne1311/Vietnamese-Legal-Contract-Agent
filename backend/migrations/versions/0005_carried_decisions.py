"""Quyết định giữ lại từ lần rà soát bản trước (việc 5.2) — docs/rereview.md.

`decisions.carried_from_id`: lần rà soát phiên bản mới chép đề xuất của phần không đổi
(`findings.carried_from_id`, có từ 0001) và chép luôn quyết định hiện hành của đề xuất đó thành một
dòng mới trỏ về dòng gốc. Bảng `decisions` vẫn chỉ thêm.

Khóa ngoại ON DELETE CASCADE, không phải SET NULL: SET NULL là một lệnh UPDATE, mà trigger chỉ-thêm
chặn mọi UPDATE. Dòng quyết định chỉ bị xóa khi xóa hẳn hợp đồng (`purge_contract`), lúc đó dòng gốc
và dòng chép cùng thuộc hợp đồng đó.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-29 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "decisions"
COLUMN = "carried_from_id"


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f("fk_decisions_carried_from_id_decisions"),
        TABLE,
        TABLE,
        [COLUMN],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(op.f("ix_decisions_carried_from_id"), TABLE, [COLUMN], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_decisions_carried_from_id"), table_name=TABLE)
    op.drop_constraint(op.f("fk_decisions_carried_from_id_decisions"), TABLE, type_="foreignkey")
    op.drop_column(TABLE, COLUMN)
