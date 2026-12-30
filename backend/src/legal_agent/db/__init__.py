"""Cơ sở dữ liệu PostgreSQL của ứng dụng — bảng trong models.py, migration trong backend/migrations.

Xem docs/database.md.
"""

from sqlalchemy import Engine, delete, text
from sqlmodel import Session, col, create_engine

from legal_agent.db.models import Contract, PreferredClause

# Cờ cho phép xóa dòng ở các bảng chỉ-thêm (decisions, approvals) — trigger trong migration 0001
PURGE_SETTING = "legal_agent.purge"


def make_engine(url: str) -> Engine:
    # pool_pre_ping: Cloud SQL / container có thể đóng kết nối nhàn rỗi.
    # connect_timeout: server chưa chạy thì báo lỗi sau 10 giây thay vì treo.
    return create_engine(url, pool_pre_ping=True, connect_args={"connect_timeout": 10})


def purge_contract(session: Session, contract_id: int) -> bool:
    """Xóa hẳn một hợp đồng theo yêu cầu: mọi phiên bản, lần rà soát, đề xuất, quyết định, lượt
    trình/duyệt. Nhật ký (audit_log) vẫn giữ. Chưa commit — người gọi ghi nhật ký rồi commit.

    Kho điều khoản ưa dùng (việc 6.1): điều khoản đề nghị từ hợp đồng này mà chưa duyệt hoặc bị từ
    chối bị xóa cùng; điều khoản đã duyệt (kể cả đã ngừng dùng) ở lại kho, chỉ mất liên kết.

    File gốc trên Cloud Storage phải xóa riêng.
    """
    # SET LOCAL: cờ chỉ có hiệu lực tới hết giao dịch này
    session.connection().execute(text(f"SET LOCAL {PURGE_SETTING} = 'on'"))
    session.exec(
        delete(PreferredClause).where(
            col(PreferredClause.contract_id) == contract_id,
            col(PreferredClause.status).in_(("cho_duyet", "tu_choi")),
        )
    )
    result = session.exec(delete(Contract).where(col(Contract.id) == contract_id))
    return result.rowcount > 0
