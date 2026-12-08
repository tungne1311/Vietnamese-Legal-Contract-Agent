"""Trình trưởng phòng, duyệt, trả lại (việc 4.1) — docs/approvals.md.

Chuyên viên phụ trách trình khi đã quyết định hết các đề xuất; chỉ trưởng phòng duyệt hoặc trả lại
(kèm nhận xét) — kiểm tra ở máy chủ, gọi thẳng API cũng không lách được (FR-02).
"""

from datetime import datetime
from typing import Self

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator

from legal_agent.api.contracts import load_contract
from legal_agent.api.deps import CurrentUserDep, DbDep
from legal_agent.auth import user_names
from legal_agent.db.models import Approval, ApprovalAction, ContractStatus, ContractVersion
from legal_agent.review import approvals

router = APIRouter(tags=["trình duyệt"])

REJECTED_STATUS = {
    "khong_duoc_phep": status.HTTP_403_FORBIDDEN,
    "sai_trang_thai": status.HTTP_409_CONFLICT,
    "chua_san_sang": status.HTTP_409_CONFLICT,
}


class ApprovalRequest(BaseModel):
    action: ApprovalAction
    comment: str | None = Field(
        default=None,
        max_length=4000,
        description="Bắt buộc khi trả lại; ghi chú khi trình hoặc duyệt",
    )

    @model_validator(mode="after")
    def _comment_when_returning(self) -> Self:
        if self.action == "tra_lai" and not (self.comment or "").strip():
            raise ValueError("Trả lại phải kèm nhận xét cho chuyên viên")
        return self


class ApprovalOut(BaseModel):
    id: int
    contract_id: int
    version_no: int
    action: ApprovalAction
    comment: str | None
    actor_id: int
    actor_name: str
    created_at: datetime


class ApprovalResult(BaseModel):
    status: ContractStatus  # trạng thái hợp đồng sau khi chuyển
    approval: ApprovalOut


def _out(approval: Approval, version_no: int, names: dict[int, str]) -> ApprovalOut:
    assert approval.id is not None
    return ApprovalOut(
        id=approval.id,
        contract_id=approval.contract_id,
        version_no=version_no,
        action=approval.action,
        comment=approval.comment,
        actor_id=approval.actor_id,
        actor_name=names.get(approval.actor_id, ""),
        created_at=approval.created_at,
    )


@router.post("/contracts/{contract_id}/approvals", status_code=status.HTTP_201_CREATED)
def change_status(
    contract_id: int, body: ApprovalRequest, user: CurrentUserDep, db: DbDep
) -> ApprovalResult:
    """Chuyển trạng thái hợp đồng:

    - `trinh` — chuyên viên phụ trách; hợp đồng chưa trình hoặc bị trả lại; phiên bản mới nhất đã
      rà soát xong và **mọi** đề xuất đã có quyết định → `da_trinh`. Từ lúc này quyết định bị khóa.
    - `duyet` — trưởng phòng; hợp đồng đang `da_trinh` → `da_duyet`.
    - `tra_lai` — trưởng phòng, **bắt buộc** `comment`; `da_trinh` → `tra_lai`: chuyên viên sửa
      quyết định (hoặc rà soát lại) rồi trình lại.

    Sai người: 403. Sai trạng thái (kể cả bấm hai lần) hoặc chưa đủ điều kiện trình: 409.
    """
    contract = load_contract(db, contract_id, user)
    assert user.id is not None
    try:
        approval = approvals.transition(
            db,
            contract=contract,
            user_id=user.id,
            role=user.role,
            action=body.action,
            comment=body.comment,
        )
    except approvals.ApprovalRejected as exc:
        raise HTTPException(REJECTED_STATUS[exc.reason], str(exc)) from None
    version_no = db.get_one(ContractVersion, approval.version_id).version_no
    return ApprovalResult(
        status=contract.status,  # type: ignore[arg-type]
        approval=_out(approval, version_no, {user.id: user.full_name}),
    )


@router.get("/contracts/{contract_id}/approvals")
def approval_history(contract_id: int, user: CurrentUserDep, db: DbDep) -> list[ApprovalOut]:
    """Các lần trình / duyệt / trả lại, cũ trước — dòng cuối khớp trạng thái hiện tại."""
    contract = load_contract(db, contract_id, user)
    assert contract.id is not None
    rows = approvals.history(db, contract.id)
    names = user_names(db, {approval.actor_id for approval, _ in rows})
    return [_out(approval, version_no, names) for approval, version_no in rows]
