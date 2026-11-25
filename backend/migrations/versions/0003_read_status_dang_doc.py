"""Thêm trạng thái đọc `dang_doc` (đang gửi OCR) cho contract_versions (việc 2.3).

Viết tay: autogenerate không so sánh ràng buộc CHECK. test_db.py kiểm tra CHECK trong cơ sở dữ
liệu khớp với models.py.

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-25 15:03:40.093702
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "contract_versions"
NAME = "ck_contract_versions_read_status"


def upgrade() -> None:
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(
        op.f(NAME),
        TABLE,
        "read_status IN ('da_doc', 'can_dong_y_ocr', 'dang_doc', 'loi_doc')",
    )


def downgrade() -> None:
    # Bản cũ không có dang_doc: coi lần OCR đang dở là lỗi, người dùng gửi lại được
    op.execute(
        f"UPDATE {TABLE} SET read_status = 'loi_doc', "
        "read_error = 'Lần đọc OCR bị dừng giữa chừng' WHERE read_status = 'dang_doc'"
    )
    op.drop_constraint(op.f(NAME), TABLE, type_="check")
    op.create_check_constraint(
        op.f(NAME), TABLE, "read_status IN ('da_doc', 'can_dong_y_ocr', 'loi_doc')"
    )
