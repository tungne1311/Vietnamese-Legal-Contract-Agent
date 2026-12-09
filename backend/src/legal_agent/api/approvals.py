"""Trình trưởng phòng, duyệt, trả lại (việc 4.1); duyệt thì sinh phiên bản đã duyệt (việc 4.3) —
docs/approvals.md.

Chuyên viên phụ trách trình khi đã quyết định hết các đề xuất; chỉ trưởng phòng duyệt hoặc trả lại
(kèm nhận xét) — kiểm tra ở máy chủ, gọi thẳng API cũng không lách được (FR-02).
"""

import logging
from typing import Self

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field, model_validator

from legal_agent.api.approval_summary import ApprovalOut, approval_out
from legal_agent.api.contracts import load_contract
from legal_agent.api.deps import CurrentUserDep, DbDep, SettingsDep, StorageDep
from legal_agent.api.reviews import clause_titles
from legal_agent.auth import user_names
from legal_agent.db.models import ApprovalAction, ContractStatus
from legal_agent.review import approvals, versions
from legal_agent.storage import StorageError

logger = logging.getLogger("uvicorn.error")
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


class ApprovalResult(BaseModel):
    status: ContractStatus  # trạng thái hợp đồng sau khi chuyển
    approval: ApprovalOut
    # Duyệt: số phiên bản mới gồm các thay đổi đã chấp nhận (tải .docx ở …/versions/{số}/file)
    approved_version_no: int | None


@router.post("/contracts/{contract_id}/approvals", status_code=status.HTTP_201_CREATED)
def change_status(
    contract_id: int,
    body: ApprovalRequest,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> ApprovalResult:
    """Chuyển trạng thái hợp đồng:

    - `trinh` — chuyên viên phụ trách; hợp đồng chưa trình hoặc bị trả lại; phiên bản mới nhất đã
      rà soát xong và **mọi** đề xuất đã có quyết định → `da_trinh`. Từ lúc này quyết định bị khóa.
    - `duyet` — trưởng phòng; hợp đồng đang `da_trinh` → `da_duyet`. Cùng lúc đó sinh **phiên bản
      mới** chỉ gồm các thay đổi đã chấp nhận (`approved_version_no`), kèm file .docx; thay đổi nào
      không áp dụng tự động được thì ghi lý do (`applied_changes` của phiên bản đó).
    - `tra_lai` — trưởng phòng, **bắt buộc** `comment`; `da_trinh` → `tra_lai`: chuyên viên sửa
      quyết định (hoặc rà soát lại) rồi trình lại.

    Sai người: 403. Sai trạng thái (kể cả bấm hai lần) hoặc chưa đủ điều kiện trình: 409. Không ghi
    được file bản đã duyệt: 503, chưa duyệt.
    """
    contract = load_contract(db, contract_id, user)
    assert user.id is not None
    try:
        approval, version = approvals.transition(
            db,
            contract=contract,
            user_id=user.id,
            role=user.role,
            action=body.action,
            comment=body.comment,
            commit=False,
        )
    except approvals.ApprovalRejected as exc:
        db.rollback()
        raise HTTPException(REJECTED_STATUS[exc.reason], str(exc)) from None

    approved_version_no = None
    if body.action == "duyet":
        try:
            created = versions.create_approved_version(
                db,
                version=version,
                user_id=user.id,
                storage=storage,
                titles=clause_titles(settings),
            )
        except StorageError as exc:
            db.rollback()
            logger.error("Không lưu được file bản đã duyệt: %s", exc)
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Không lưu được file bản đã duyệt — chưa duyệt, thử lại sau",
            ) from None
        approved_version_no = created.version_no
        try:
            db.commit()
        except BaseException:
            db.rollback()
            versions.delete_quietly(storage, created.storage_key)
            raise
    else:
        db.commit()
    db.refresh(approval)
    return ApprovalResult(
        status=contract.status,  # type: ignore[arg-type]
        approval=approval_out(approval, version.version_no, {user.id: user.full_name}),
        approved_version_no=approved_version_no,
    )


@router.get("/contracts/{contract_id}/approvals")
def approval_history(contract_id: int, user: CurrentUserDep, db: DbDep) -> list[ApprovalOut]:
    """Các lần trình / duyệt / trả lại, cũ trước — dòng cuối khớp trạng thái hiện tại."""
    contract = load_contract(db, contract_id, user)
    assert contract.id is not None
    rows = approvals.history(db, contract.id)
    names = user_names(db, {approval.actor_id for approval, _ in rows})
    return [approval_out(approval, version_no, names) for approval, version_no in rows]
