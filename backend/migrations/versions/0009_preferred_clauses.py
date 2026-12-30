"""Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md.

Bảng `preferred_clauses`: chuyên viên đề nghị đưa câu đã "Sửa rồi chấp nhận" vào kho, trưởng phòng
duyệt / từ chối / ngừng dùng; bước đề xuất sửa chỉ dùng dòng đã duyệt. Bảng này không chỉ-thêm
(trạng thái đổi tại chỗ, mỗi lần đổi ghi nhật ký), nên khóa ngoại tới hợp đồng và quyết định là
SET NULL: xóa hợp đồng theo yêu cầu thì điều khoản đã duyệt ở lại kho, chỉ mất liên kết.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-30 23:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "preferred_clauses"


def _not_blank(column: str) -> str:
    return f"({column} IS NOT NULL AND length(btrim({column})) > 0)"


def upgrade() -> None:
    op.create_table(
        TABLE,
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("contract_type", sa.Text(), nullable=False),
        sa.Column("clause_type", sa.Text(), nullable=False),
        sa.Column("x_party", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="cho_duyet", nullable=False),
        sa.Column("item", sa.Text(), nullable=True),
        sa.Column("contract_id", sa.BigInteger(), nullable=True),
        sa.Column("decision_id", sa.BigInteger(), nullable=True),
        sa.Column("proposed_by", sa.BigInteger(), nullable=False),
        sa.Column(
            "proposed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("reviewed_by", sa.BigInteger(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("retired_by", sa.BigInteger(), nullable=True),
        sa.Column("retired_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retire_note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "status IN ('cho_duyet', 'da_duyet', 'tu_choi', 'ngung_dung')",
            name=op.f("ck_preferred_clauses_status"),
        ),
        sa.CheckConstraint(
            "contract_type IN ('mua_ban_hang_hoa', 'dich_vu', 'lao_dong')",
            name=op.f("ck_preferred_clauses_contract_type"),
        ),
        sa.CheckConstraint("x_party IN ('A', 'B')", name=op.f("ck_preferred_clauses_x_party")),
        sa.CheckConstraint(
            _not_blank("clause_type"), name=op.f("ck_preferred_clauses_clause_type")
        ),
        sa.CheckConstraint(
            "length(btrim(title)) BETWEEN 1 AND 200", name=op.f("ck_preferred_clauses_title")
        ),
        sa.CheckConstraint(
            f"{_not_blank('body')} AND length(body) <= 1500", name=op.f("ck_preferred_clauses_body")
        ),
        sa.CheckConstraint(
            "(status = 'cho_duyet') = (reviewed_at IS NULL)",
            name=op.f("ck_preferred_clauses_reviewed"),
        ),
        sa.CheckConstraint(
            "(reviewed_by IS NULL) = (reviewed_at IS NULL)",
            name=op.f("ck_preferred_clauses_reviewed_by"),
        ),
        sa.CheckConstraint(
            f"status <> 'tu_choi' OR {_not_blank('review_note')}",
            name=op.f("ck_preferred_clauses_review_note"),
        ),
        sa.CheckConstraint(
            "(status = 'ngung_dung') = (retired_at IS NOT NULL)",
            name=op.f("ck_preferred_clauses_retired"),
        ),
        sa.CheckConstraint(
            "(retired_by IS NULL) = (retired_at IS NULL)",
            name=op.f("ck_preferred_clauses_retired_by"),
        ),
        sa.CheckConstraint(
            f"retired_at IS NULL OR {_not_blank('retire_note')}",
            name=op.f("ck_preferred_clauses_retire_note"),
        ),
        sa.ForeignKeyConstraint(
            ["contract_id"],
            ["contracts.id"],
            name=op.f("fk_preferred_clauses_contract_id_contracts"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["decision_id"],
            ["decisions.id"],
            name=op.f("fk_preferred_clauses_decision_id_decisions"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["proposed_by"],
            ["users.id"],
            name=op.f("fk_preferred_clauses_proposed_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"],
            ["users.id"],
            name=op.f("fk_preferred_clauses_reviewed_by_users"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["retired_by"],
            ["users.id"],
            name=op.f("fk_preferred_clauses_retired_by_users"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_preferred_clauses")),
        sa.UniqueConstraint("decision_id", name=op.f("uq_preferred_clauses_decision_id")),
    )
    for column in ("contract_id", "proposed_by", "reviewed_by", "retired_by"):
        op.create_index(op.f(f"ix_preferred_clauses_{column}"), TABLE, [column], unique=False)
    op.create_index(
        "ix_preferred_clauses_status_contract_type",
        TABLE,
        ["status", "contract_type"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_table(TABLE)  # xóa cùng các index và ràng buộc của bảng
