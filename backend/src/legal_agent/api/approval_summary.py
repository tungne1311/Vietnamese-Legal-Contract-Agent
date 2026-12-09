"""Một lần trình / duyệt / trả lại khi trả về qua API.

Dùng chung cho api/approvals.py (lịch sử) và api/contracts.py (lần gần nhất, cho hàng chờ của trưởng
phòng). Tách riêng để hai module không import vòng.
"""

from collections.abc import Iterable
from datetime import datetime

from pydantic import BaseModel
from sqlmodel import Session

from legal_agent.auth import user_names
from legal_agent.db.models import Approval, ApprovalAction
from legal_agent.review import approvals


class ApprovalOut(BaseModel):
    id: int
    contract_id: int
    version_no: int
    action: ApprovalAction
    comment: str | None  # ghi chú khi trình / duyệt; nhận xét khi trả lại
    actor_id: int
    actor_name: str
    created_at: datetime


def approval_out(approval: Approval, version_no: int, names: dict[int, str]) -> ApprovalOut:
    assert approval.id is not None
    return ApprovalOut(
        id=approval.id,
        contract_id=approval.contract_id,
        version_no=version_no,
        action=approval.action,  # type: ignore[arg-type]
        comment=approval.comment,
        actor_id=approval.actor_id,
        actor_name=names.get(approval.actor_id, ""),
        created_at=approval.created_at,
    )


def latest_approvals(db: Session, contract_ids: Iterable[int]) -> dict[int, ApprovalOut]:
    """Lần trình / duyệt / trả lại gần nhất của mỗi hợp đồng (contract_id → …); chưa có thì không
    có trong kết quả."""
    rows = approvals.latest(db, contract_ids)
    names = user_names(db, {approval.actor_id for approval, _ in rows.values()})
    return {
        contract_id: approval_out(approval, version_no, names)
        for contract_id, (approval, version_no) in rows.items()
    }
