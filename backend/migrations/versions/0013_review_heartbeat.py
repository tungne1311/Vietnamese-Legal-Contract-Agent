"""Nhịp tim của lần rà soát (việc 7.3) — docs/review-api.md.

`heartbeat_at`: máy chủ cập nhật mỗi phút và mỗi khi sang bước mới trong lúc rà soát. Lần "đang
chạy" chỉ bị coi là kẹt (máy chủ tắt giữa chừng) khi lâu không có nhịp tim, chứ không còn theo 15
phút kể từ lúc bắt đầu — hợp đồng dài (trên 30 trang) rà soát lâu hơn thế vẫn chạy bình thường.

Dòng cũ lấy nhịp tim bằng lúc bắt đầu, nên lần "đang chạy" có sẵn được xét như trước.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-30 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "review_runs",
        sa.Column(
            "heartbeat_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.execute("UPDATE review_runs SET heartbeat_at = started_at")


def downgrade() -> None:
    op.drop_column("review_runs", "heartbeat_at")
