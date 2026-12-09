"""Xóa hợp đồng theo yêu cầu (việc 4.5) — docs/security.md.

Xóa hẳn: file gốc và file bản đã duyệt (kho lưu trữ), mọi phiên bản (gồm nội dung đã đọc), lần rà
soát, đề xuất, quyết định, lượt trình / duyệt. Chỉ còn nhật ký (không có nội dung hợp đồng), thêm
một dòng `xoa_hop_dong`: ai xóa, lúc nào, bao nhiêu phiên bản.

Thứ tự trong MỘT giao dịch: khóa dòng hợp đồng → xóa file → xóa dữ liệu (`purge_contract`) → ghi
nhật ký → commit. Xóa file lỗi giữa chừng thì người gọi hủy giao dịch: dữ liệu còn nguyên, chỉ một
số file đã mất — xóa lại là xong (file không còn thì bỏ qua). Không bao giờ có trường hợp dữ liệu đã
xóa mà file còn nằm lại.

Không phụ thuộc FastAPI.
"""

from dataclasses import dataclass

from sqlmodel import Session, col, func, select

from legal_agent.db import purge_contract
from legal_agent.db.models import AuditLog, Contract, ContractVersion, ReviewRun
from legal_agent.review.approvals import lock_contract
from legal_agent.review.runs import expire_stale_runs
from legal_agent.storage import Storage


class ContractBusy(Exception):
    """Đang có lần rà soát chạy: luồng nền còn ghi kết quả vào hợp đồng này."""


@dataclass(frozen=True)
class Deleted:
    versions: int  # số phiên bản đã xóa, mỗi phiên bản một file


def delete_contract(
    session: Session, contract: Contract, *, user_id: int, storage: Storage
) -> Deleted:
    """Xóa hẳn hợp đồng và commit. Lỗi (ContractBusy, StorageError…) thì chưa commit gì — người
    gọi rollback."""
    assert contract.id is not None
    expire_stale_runs(session)  # lần rà soát kẹt từ lâu không chặn việc xóa
    lock_contract(session, contract)  # chờ / chặn trình, duyệt, rà soát mới chen vào
    versions = session.exec(
        select(ContractVersion).where(ContractVersion.contract_id == contract.id)
    ).all()
    running = session.exec(
        select(func.count())
        .select_from(ReviewRun)
        .where(
            col(ReviewRun.version_id).in_([v.id for v in versions]),
            ReviewRun.status == "dang_chay",
        )
    ).one()
    if running:
        raise ContractBusy
    for version in versions:
        storage.delete(version.storage_key)
    status = contract.status
    purge_contract(session, contract.id)
    session.add(
        AuditLog(
            actor_id=user_id,
            action="xoa_hop_dong",
            entity_type="contract",
            entity_id=contract.id,
            details={"so_phien_ban": len(versions), "trang_thai": status},
        )
    )
    session.commit()
    return Deleted(versions=len(versions))
