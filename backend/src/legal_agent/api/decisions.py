"""Chấp nhận / Từ chối / Sửa rồi chấp nhận từng đề xuất (việc 2.5) — docs/decisions.md.

Chỉ chuyên viên phụ trách hợp đồng (người tải lên) được quyết định; trưởng phòng xem được mọi quyết
định kèm lý do (duyệt / trả lại cả hợp đồng ở Sprint 4).
"""

from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, model_validator
from sqlmodel import Session, col, select

from legal_agent.api.contracts import can_see, load_contract
from legal_agent.api.deps import CurrentUser, CurrentUserDep, DbDep
from legal_agent.auth import user_names
from legal_agent.db.models import (
    Contract,
    ContractVersion,
    Decision,
    DecisionAction,
    Outcome,
    PreferredClause,
    PreferredStatus,
    ReviewRun,
    Severity,
)
from legal_agent.db.models import Finding as FindingRow
from legal_agent.review import decisions, library
from legal_agent.review.decisions import Action

router = APIRouter(tags=["quyết định"])

DECISION_STATUS = {
    "khong_phai_nguoi_phu_trach": status.HTTP_403_FORBIDDEN,
    "khoa": status.HTTP_409_CONFLICT,
}


class DecisionRequest(BaseModel):
    action: Action
    reason: str | None = Field(
        default=None, max_length=2000, description="Bắt buộc khi từ chối; ghi chú khi chấp nhận"
    )
    edited_text: str | None = Field(
        default=None,
        max_length=20000,
        description="Chỉ khi sua_chap_nhan: câu / điều khoản luật sư đã sửa lại",
    )

    @model_validator(mode="after")
    def _required_fields(self) -> Self:
        if self.action == "tu_choi" and not (self.reason or "").strip():
            raise ValueError("Từ chối phải ghi lý do")
        if self.action == "sua_chap_nhan" and not (self.edited_text or "").strip():
            raise ValueError("Sửa rồi chấp nhận phải có câu đã sửa (edited_text)")
        if self.action != "sua_chap_nhan" and self.edited_text is not None:
            raise ValueError("Chỉ sua_chap_nhan mới gửi kèm edited_text")
        return self


class PreferredClauseBrief(BaseModel):
    """Câu đã sửa của quyết định này trong kho điều khoản ưa dùng (việc 6.1)."""

    id: int
    status: PreferredStatus  # cho_duyet | da_duyet | tu_choi | ngung_dung
    review_note: str | None  # lý do từ chối (hoặc ghi chú khi duyệt)
    retire_note: str | None  # lý do ngừng dùng


class DecisionOut(BaseModel):
    id: int
    finding_id: int
    action: DecisionAction
    reason: str | None
    edited_text: str | None
    decided_by: int
    decided_by_name: str
    created_at: datetime
    # Việc 5.2: giữ từ quyết định này của lần rà soát bản trước (phần hợp đồng không đổi); người
    # quyết định và lúc quyết định là của quyết định gốc
    carried_from_id: int | None
    # Đã đề nghị đưa câu đã sửa vào kho điều khoản ưa dùng (việc 6.1); null: chưa
    preferred_clause: PreferredClauseBrief | None = None


class ContractDecisionOut(DecisionOut):
    """Một quyết định kèm đề xuất mà nó áp vào — cho màn hình của trưởng phòng."""

    run_id: int
    version_no: int
    item: str
    article: str | None
    outcome: Outcome
    severity: Severity | None
    is_current: bool  # là quyết định hiện hành của đề xuất (chưa bị quyết định sau thay thế)


def brief(clause: PreferredClause) -> PreferredClauseBrief:
    assert clause.id is not None
    return PreferredClauseBrief(
        id=clause.id,
        status=clause.status,  # type: ignore[arg-type]
        review_note=clause.review_note,
        retire_note=clause.retire_note,
    )


def decision_out(
    decision: Decision, names: dict[int, str], clause: PreferredClause | None = None
) -> DecisionOut:
    assert decision.id is not None
    return DecisionOut(
        id=decision.id,
        finding_id=decision.finding_id,
        action=decision.action,
        reason=decision.reason,
        edited_text=decision.edited_text,
        decided_by=decision.decided_by,
        decided_by_name=names.get(decision.decided_by, ""),
        created_at=decision.created_at,
        carried_from_id=decision.carried_from_id,
        preferred_clause=brief(clause) if clause is not None else None,
    )


def _load_finding(
    db: Session, finding_id: int, user: CurrentUser
) -> tuple[FindingRow, ReviewRun, ContractVersion, Contract]:
    finding = db.get(FindingRow, finding_id)
    if finding is not None:
        run = db.get_one(ReviewRun, finding.run_id)
        version = db.get_one(ContractVersion, run.version_id)
        contract = db.get_one(Contract, version.contract_id)
        if can_see(user, contract):
            return finding, run, version, contract
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có đề xuất này")


@router.post("/findings/{finding_id}/decisions", status_code=status.HTTP_201_CREATED)
def decide(
    finding_id: int, body: DecisionRequest, response: Response, user: CurrentUserDep, db: DbDep
) -> DecisionOut:
    """Chấp nhận, Từ chối (bắt buộc lý do) hoặc Sửa rồi chấp nhận (bắt buộc câu đã sửa) một đề xuất.

    Đổi ý thì gọi lại: quyết định mới được THÊM, quyết định cũ vẫn giữ trong lịch sử. Gửi trùng hệt
    quyết định hiện hành (bấm hai lần) trả 200 và không thêm dòng.
    """
    finding, run, version, contract = _load_finding(db, finding_id, user)
    try:
        decisions.check_can_decide(db, user.id, contract, version, run)
    except decisions.DecisionRejected as exc:
        raise HTTPException(DECISION_STATUS[exc.reason], str(exc)) from None
    decision, created = decisions.record_decision(
        db,
        finding=finding,
        contract=contract,
        user_id=user.id,
        action=body.action,
        reason=body.reason,
        edited_text=body.edited_text,
    )
    if not created:
        response.status_code = status.HTTP_200_OK
    return decision_out(decision, {user.id: user.full_name})


@router.get("/findings/{finding_id}/decisions")
def finding_history(finding_id: int, user: CurrentUserDep, db: DbDep) -> list[DecisionOut]:
    """Mọi quyết định với một đề xuất, cũ trước — dòng cuối là quyết định hiện hành."""
    _load_finding(db, finding_id, user)
    rows = db.exec(
        select(Decision).where(Decision.finding_id == finding_id).order_by(col(Decision.id))
    ).all()
    names = user_names(db, {row.decided_by for row in rows})
    clauses = library.clauses_of_decisions(db, rows)
    return [decision_out(row, names, clauses.get(row.id or 0)) for row in rows]


@router.get("/contracts/{contract_id}/decisions")
def contract_decisions(
    contract_id: int,
    user: CurrentUserDep,
    db: DbDep,
    run_id: Annotated[int | None, Query(description="Chỉ lần rà soát này")] = None,
) -> list[ContractDecisionOut]:
    """Mọi quyết định trên một hợp đồng, mới nhất trước, kèm đề xuất và lý do — trưởng phòng xem
    chuyên viên đã quyết định gì, vì sao."""
    contract = load_contract(db, contract_id, user)
    query = (
        select(Decision, FindingRow, ReviewRun.id, ContractVersion.version_no)
        .join(FindingRow, col(FindingRow.id) == col(Decision.finding_id))
        .join(ReviewRun, col(ReviewRun.id) == col(FindingRow.run_id))
        .join(ContractVersion, col(ContractVersion.id) == col(ReviewRun.version_id))
        .where(ContractVersion.contract_id == contract.id)
    )
    if run_id is not None:
        query = query.where(ReviewRun.id == run_id)
    rows = db.exec(query.order_by(col(Decision.id).desc())).all()
    names = user_names(db, {decision.decided_by for decision, *_ in rows})
    current = decisions.latest_decisions(db, {finding.id for _, finding, *_ in rows if finding.id})
    clauses = library.clauses_of_decisions(db, [decision for decision, *_ in rows])
    return [
        ContractDecisionOut(
            **decision_out(decision, names, clauses.get(decision.id or 0)).model_dump(),
            run_id=run,
            version_no=version_no,
            item=finding.item,
            article=finding.article,
            outcome=finding.outcome,
            severity=finding.severity,
            is_current=current[decision.finding_id].id == decision.id,
        )
        for decision, finding, run, version_no in rows
    ]
