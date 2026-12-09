"""Trình / duyệt / trả lại một hợp đồng (việc 4.1) — docs/approvals.md.

Trạng thái hợp đồng (`contracts.status`):

    dang_ra_soat ──trình──▶ da_trinh ──duyệt──▶ da_duyet
                              │  ▲
          trả lại (có nhận xét) ▼  │ trình lại
                             tra_lai

Mỗi lần chuyển trạng thái = một dòng `approvals` (CHỈ THÊM) + đổi `contracts.status` + một dòng
`audit_log`, trong CÙNG giao dịch. Trong lúc kiểm tra, dòng hợp đồng bị khóa (SELECT … FOR
UPDATE): quyết định từng đề xuất, bắt đầu rà soát và trình / duyệt trên cùng hợp đồng nối tiếp nhau,
không thao tác nào đọc phải trạng thái cũ. Không phụ thuộc FastAPI.
"""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import exists, func
from sqlalchemy.dialects.postgresql import distinct_on
from sqlmodel import Session, col, select

from legal_agent.db.models import (
    Approval,
    ApprovalAction,
    AuditLog,
    Contract,
    ContractStatus,
    ContractVersion,
    Decision,
    ReviewRun,
)
from legal_agent.db.models import Finding as FindingRow

# Còn quyết định / rà soát lại được: chưa trình, hoặc bị trưởng phòng trả lại
EDITABLE_STATUSES: tuple[ContractStatus, ...] = ("dang_ra_soat", "tra_lai")
# Hành động → (trạng thái được phép trước đó, trạng thái sau)
TRANSITIONS: dict[ApprovalAction, tuple[tuple[ContractStatus, ...], ContractStatus]] = {
    "trinh": (EDITABLE_STATUSES, "da_trinh"),
    "duyet": (("da_trinh",), "da_duyet"),
    "tra_lai": (("da_trinh",), "tra_lai"),
}
STATUS_NOTES: dict[ContractStatus, str] = {
    "dang_ra_soat": "Hợp đồng chưa được trình trưởng phòng",
    "da_trinh": "Hợp đồng đã trình trưởng phòng, đang chờ duyệt",
    "da_duyet": "Hợp đồng đã được duyệt",
    "tra_lai": "Hợp đồng đã bị trả lại, chờ chuyên viên trình lại",
}
_VERBS: dict[ApprovalAction, str] = {"trinh": "trình", "duyet": "duyệt", "tra_lai": "trả lại"}

Reason = Literal["khong_duoc_phep", "sai_trang_thai", "chua_san_sang"]


class ApprovalRejected(Exception):
    """Không chuyển được trạng thái: sai người (khong_duoc_phep), sai trạng thái (sai_trang_thai)
    hoặc chưa đủ điều kiện trình (chua_san_sang)."""

    def __init__(self, message: str, reason: Reason):
        super().__init__(message)
        self.reason = reason


def lock_contract(session: Session, contract: Contract) -> None:
    """Đọc lại dòng hợp đồng và khóa nó tới hết giao dịch (SELECT … FOR UPDATE)."""
    session.refresh(contract, with_for_update=True)


def locked_note(contract: Contract) -> str | None:
    """Lý do hợp đồng đang khóa (đã trình / đã duyệt); None: còn sửa được."""
    status: ContractStatus = contract.status  # type: ignore[assignment]
    return None if status in EDITABLE_STATUSES else STATUS_NOTES[status]


def latest_version(session: Session, contract_id: int) -> ContractVersion:
    return session.exec(
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract_id)
        .order_by(col(ContractVersion.version_no).desc())
        .limit(1)
    ).one()


def check_ready_to_submit(
    session: Session, contract: Contract
) -> tuple[ContractVersion, ReviewRun]:
    """Trình được khi phiên bản mới nhất đã rà soát xong, không có lần nào đang chạy, và MỌI đề xuất
    của lần rà soát xong gần nhất (kể cả "cần xem xét") đã có quyết định."""
    assert contract.id is not None
    version = latest_version(session, contract.id)
    runs = session.exec(
        select(ReviewRun.id, ReviewRun.status)
        .where(ReviewRun.version_id == version.id)
        .order_by(col(ReviewRun.id).desc())
    ).all()
    if any(status == "dang_chay" for _, status in runs):
        raise ApprovalRejected("Đang rà soát — chờ lần rà soát xong rồi trình", "chua_san_sang")
    run_id = next((run_id for run_id, status in runs if status == "xong"), None)
    if run_id is None:
        raise ApprovalRejected(
            "Chưa rà soát phiên bản mới nhất — rà soát và quyết định từng đề xuất rồi mới trình",
            "chua_san_sang",
        )
    undecided = session.exec(
        select(func.count())
        .select_from(FindingRow)
        .where(
            FindingRow.run_id == run_id,
            ~exists().where(col(Decision.finding_id) == col(FindingRow.id)),
        )
    ).one()
    if undecided:
        raise ApprovalRejected(
            f"Còn {undecided} đề xuất chưa quyết định — "
            "chấp nhận, từ chối hoặc sửa hết rồi mới trình",
            "chua_san_sang",
        )
    return version, session.get_one(ReviewRun, run_id)


def _check_actor(contract: Contract, user_id: int, role: str, action: ApprovalAction) -> None:
    if action == "trinh" and contract.created_by != user_id:
        raise ApprovalRejected(
            "Chỉ chuyên viên phụ trách hợp đồng mới trình được", "khong_duoc_phep"
        )
    if action != "trinh" and role != "truong_phong":
        raise ApprovalRejected(
            "Chỉ trưởng phòng mới duyệt hoặc trả lại hợp đồng", "khong_duoc_phep"
        )


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    return text or None


def transition(
    session: Session,
    *,
    contract: Contract,
    user_id: int,
    role: str,
    action: ApprovalAction,
    comment: str | None = None,
    commit: bool = True,
) -> tuple[Approval, ContractVersion]:
    """Trình (chuyên viên phụ trách), duyệt hoặc trả lại (trưởng phòng); trả về dòng approvals và
    phiên bản được trình / duyệt. `commit=False`: người gọi làm tiếp trong cùng giao dịch (duyệt →
    sinh phiên bản đã duyệt, việc 4.3) rồi tự commit; hợp đồng vẫn bị khóa tới lúc đó."""
    assert contract.id is not None
    comment = _clean(comment)
    if action == "tra_lai" and comment is None:
        raise ValueError("Trả lại phải kèm nhận xét")
    lock_contract(session, contract)
    _check_actor(contract, user_id, role, action)
    allowed, target = TRANSITIONS[action]
    before: ContractStatus = contract.status  # type: ignore[assignment]
    if before not in allowed:
        raise ApprovalRejected(
            f"{STATUS_NOTES[before]} — không {_VERBS[action]} được", "sai_trang_thai"
        )
    if action == "trinh":
        version, run = check_ready_to_submit(session, contract)
        run_ids = {"run_id": run.id}
    else:
        version, run_ids = latest_version(session, contract.id), {}
    assert version.id is not None
    approval = Approval(
        contract_id=contract.id,
        version_id=version.id,
        actor_id=user_id,
        action=action,
        comment=comment,
    )
    session.add(approval)
    contract.status = target
    contract.updated_at = datetime.now(UTC)
    session.add(contract)
    session.flush()
    # Nhật ký chỉ ghi mã và trạng thái; nhận xét có thể nhắc nội dung hợp đồng → bảng approvals
    session.add(
        AuditLog(
            actor_id=user_id,
            action=action,
            entity_type="contract",
            entity_id=contract.id,
            details={
                "approval_id": approval.id,
                "version_no": version.version_no,
                "from": before,
                "to": target,
                **run_ids,
            },
        )
    )
    session.flush()
    if commit:
        session.commit()
        session.refresh(approval)
    return approval, version


def history(session: Session, contract_id: int) -> list[tuple[Approval, int]]:
    """Các lần trình / duyệt / trả lại, cũ trước, kèm số phiên bản."""
    rows = session.exec(
        select(Approval, ContractVersion.version_no)
        .join(ContractVersion, col(ContractVersion.id) == col(Approval.version_id))
        .where(Approval.contract_id == contract_id)
        .order_by(col(Approval.id))
    ).all()
    return [(approval, version_no) for approval, version_no in rows]


def latest(session: Session, contract_ids: Iterable[int]) -> dict[int, tuple[Approval, int]]:
    """Lần chuyển trạng thái gần nhất của mỗi hợp đồng, kèm số phiên bản — một câu truy vấn cho cả
    danh sách (index ix_approvals_contract_id_id)."""
    ids = list(contract_ids)
    if not ids:
        return {}
    rows = session.exec(
        select(Approval, ContractVersion.version_no)
        .join(ContractVersion, col(ContractVersion.id) == col(Approval.version_id))
        .where(col(Approval.contract_id).in_(ids))
        .ext(distinct_on(col(Approval.contract_id)))
        .order_by(col(Approval.contract_id), col(Approval.id).desc())
    ).all()
    return {approval.contract_id: (approval, version_no) for approval, version_no in rows}
