"""Loại rủi ro của từng đề xuất (việc 5.3) — docs/illegal.md.

`findings.risk_kind`: loại rủi ro của item checklist lúc rà soát (taxonomy.yaml `risk_kinds`), lưu
cùng mức độ để cảnh báo trái luật (`trai_luat`) đếm được bằng SQL và không đổi theo checklist về sau.

Đề xuất đã có trước migration này được điền theo checklist 0.3 (bảng dưới, chép từ
data/knowledge/checklist.yaml lúc viết migration — không đọc file đó khi chạy, để migration luôn cho
cùng kết quả). Item không có trong bảng thì để trống.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-30 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "findings"
COLUMN = "risk_kind"
RISK_KINDS = ("trai_luat", "thieu", "bat_loi", "mo_ho", "kho_thuc_thi", "noi_bo")

# Checklist 0.3: loại rủi ro → mã item
CHECKLIST_0_3: dict[str, tuple[str, ...]] = {
    "trai_luat": (
        "CH-06", "CH-13", "CH-25", "DV-05", "DV-06", "LD-10", "LD-11", "LD-12", "LD-13",
        "LD-14", "LD-15", "LD-16", "LD-17", "LD-18", "LD-19", "LD-20", "LD-21", "LD-22",
        "LD-23", "LD-24", "LD-25", "LD-26", "LD-27", "LD-28", "LD-30",
    ),
    "thieu": (
        "CH-01", "CH-03", "CH-04", "CH-08", "CH-09", "CH-11", "CH-12", "CH-20", "CH-22",
        "CH-24", "CH-27", "CH-29", "CH-31", "DV-03", "DV-07", "LD-01", "LD-02", "LD-03",
        "LD-04", "LD-05", "LD-06", "LD-07", "LD-08", "LD-09", "LD-32", "LD-33",
    ),
    "bat_loi": (
        "CH-07", "CH-15", "CH-16", "CH-18", "CH-19", "CH-21", "CH-23", "CH-26", "CH-28",
        "CH-32", "MB-02", "MB-04", "MB-05", "MB-06", "DV-02",
    ),
    "mo_ho": ("CH-05", "CH-17", "CH-30", "CH-33", "CH-34", "MB-01", "MB-03", "DV-01", "DV-04"),
    "kho_thuc_thi": ("CH-02", "CH-14", "LD-29", "LD-31"),
    "noi_bo": ("CH-10", "NB-01", "NB-02", "NB-03", "NB-04", "NB-05", "NB-06", "NB-07", "NB-08"),
}  # fmt: skip


def upgrade() -> None:
    op.add_column(TABLE, sa.Column(COLUMN, sa.Text(), nullable=True))
    allowed = ", ".join(f"'{kind}'" for kind in RISK_KINDS)
    op.create_check_constraint(op.f("ck_findings_risk_kind"), TABLE, f"{COLUMN} IN ({allowed})")
    findings = sa.table(TABLE, sa.column("item", sa.Text()), sa.column(COLUMN, sa.Text()))
    for kind, items in CHECKLIST_0_3.items():
        op.execute(findings.update().where(findings.c.item.in_(items)).values({COLUMN: kind}))


def downgrade() -> None:
    op.drop_constraint(op.f("ck_findings_risk_kind"), TABLE, type_="check")
    op.drop_column(TABLE, COLUMN)
