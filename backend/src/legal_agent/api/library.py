"""Kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md.

- Chuyên viên phụ trách: từ một quyết định "Sửa rồi chấp nhận", lấy bản nháp đã ẩn thông tin riêng
  (`GET …/preferred-clause-draft`), sửa rồi đề nghị đưa vào kho (`POST …/preferred-clause`).
- Trưởng phòng: duyệt / từ chối đề nghị, ngừng dùng điều khoản đã duyệt
  (`POST /preferred-clauses/{id}/review`). Chỉ điều khoản đã duyệt được bước đề xuất sửa dùng.
- Ai cũng xem được kho (`GET /preferred-clauses`): trưởng phòng thấy hết, chuyên viên thấy điều
  khoản đã duyệt / ngừng dùng và đề nghị của chính mình.

Quyền kiểm ở máy chủ (review/library.py): gọi thẳng API cũng không lách được.
"""

from datetime import datetime
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field, model_validator
from sqlmodel import Session, col, select

from legal_agent.api.contracts import can_see
from legal_agent.api.deps import CurrentUser, CurrentUserDep, DbDep, SettingsDep
from legal_agent.api.reviews import knowledge
from legal_agent.auth import user_names
from legal_agent.config import Settings
from legal_agent.db.models import (
    PREFERRED_CHARS,
    Contract,
    ContractTypeCode,
    PreferredClause,
    PreferredStatus,
    XParty,
)
from legal_agent.review import library
from legal_agent.review.library import TITLE_CHARS, Action

router = APIRouter(tags=["kho điều khoản"])

REJECTED_STATUS = {
    "khong_co": status.HTTP_404_NOT_FOUND,
    "khong_duoc_phep": status.HTTP_403_FORBIDDEN,
    "khong_dung_duoc": status.HTTP_409_CONFLICT,
    "thong_tin_rieng": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "trung": status.HTTP_409_CONFLICT,
    "sai_trang_thai": status.HTTP_409_CONFLICT,
}


class PreferredDraft(BaseModel):
    """Bản nháp từ câu đã sửa: tên các bên thành "Bên A" / "Bên B", thông tin riêng thành "[…]"."""

    decision_id: int
    contract_type: ContractTypeCode
    contract_type_label: str
    clause_type: str
    clause_type_label: str
    x_party: XParty  # X là Bên nào trong câu chữ này
    item: str  # item checklist của đề xuất
    title: str
    body: str
    max_title_chars: int
    max_body_chars: int


class PreferredProposal(BaseModel):
    title: str = Field(min_length=1, max_length=TITLE_CHARS)
    body: str = Field(
        min_length=1,
        max_length=PREFERRED_CHARS,
        description="Câu chữ đưa vào kho — không còn tên, họ tên, mã số, email, điện thoại",
    )
    note: str | None = Field(
        default=None, max_length=2000, description="Vì sao nên dùng (trưởng phòng xem khi duyệt)"
    )


class PreferredReview(BaseModel):
    action: Action
    note: str | None = Field(
        default=None, max_length=2000, description="Bắt buộc khi từ chối hoặc ngừng dùng"
    )

    @model_validator(mode="after")
    def _note_when_needed(self) -> Self:
        if self.action != "duyet" and not (self.note or "").strip():
            raise ValueError("Từ chối hoặc ngừng dùng phải ghi lý do")
        return self


class PreferredClauseOut(BaseModel):
    id: int
    contract_type: ContractTypeCode
    contract_type_label: str
    clause_type: str
    clause_type_label: str
    x_party: XParty
    title: str
    body: str
    note: str | None
    status: PreferredStatus
    item: str | None
    # Hợp đồng gốc — chỉ khi người xem mở được hợp đồng đó; null: đã xóa hoặc không có quyền
    contract_id: int | None
    contract_title: str | None
    proposed_by: int
    proposed_by_name: str
    proposed_at: datetime
    reviewed_by: int | None
    reviewed_by_name: str | None
    reviewed_at: datetime | None
    review_note: str | None
    retired_by: int | None
    retired_by_name: str | None
    retired_at: datetime | None
    retire_note: str | None


def _labels(settings: Settings) -> tuple[dict[str, str], dict[str, str]]:
    """(loại hợp đồng → tên, loại điều khoản → tên)."""
    taxonomy = knowledge(settings).taxonomy
    contract_types = {code: ct.name for code, ct in taxonomy.contract_types.items()}
    return contract_types, {ct.code: ct.name for ct in taxonomy.clause_types}


def _outs(
    db: Session, user: CurrentUser, settings: Settings, rows: list[PreferredClause]
) -> list[PreferredClauseOut]:
    contract_types, clause_types = _labels(settings)
    ids = {r.contract_id for r in rows if r.contract_id is not None}
    contracts = (
        {c.id: c for c in db.exec(select(Contract).where(col(Contract.id).in_(ids))).all()}
        if ids
        else {}
    )
    people = {r.proposed_by for r in rows} | {
        uid for r in rows for uid in (r.reviewed_by, r.retired_by) if uid is not None
    }
    names = user_names(db, people)
    outs = []
    for row in rows:
        assert row.id is not None
        contract = contracts.get(row.contract_id or 0)
        shown = contract is not None and can_see(user, contract)
        outs.append(
            PreferredClauseOut(
                id=row.id,
                contract_type=row.contract_type,  # type: ignore[arg-type]
                contract_type_label=contract_types.get(row.contract_type, row.contract_type),
                clause_type=row.clause_type,
                clause_type_label=clause_types.get(row.clause_type, row.clause_type),
                x_party=row.x_party,  # type: ignore[arg-type]
                title=row.title,
                body=row.body,
                note=row.note,
                status=row.status,  # type: ignore[arg-type]
                item=row.item,
                contract_id=row.contract_id if shown else None,
                contract_title=contract.title if shown and contract else None,
                proposed_by=row.proposed_by,
                proposed_by_name=names.get(row.proposed_by, ""),
                proposed_at=row.proposed_at,
                reviewed_by=row.reviewed_by,
                reviewed_by_name=names.get(row.reviewed_by) if row.reviewed_by else None,
                reviewed_at=row.reviewed_at,
                review_note=row.review_note,
                retired_by=row.retired_by,
                retired_by_name=names.get(row.retired_by) if row.retired_by else None,
                retired_at=row.retired_at,
                retire_note=row.retire_note,
            )
        )
    return outs


def _source(db: Session, decision_id: int, user: CurrentUser) -> library.Source:
    source = library.load_source(db, decision_id)
    if source is None or not can_see(user, source.contract):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có quyết định này")
    return source


def _raise(exc: library.LibraryRejected) -> HTTPException:
    return HTTPException(REJECTED_STATUS[exc.reason], str(exc))


@router.get("/decisions/{decision_id}/preferred-clause-draft")
def preferred_draft(
    decision_id: int, user: CurrentUserDep, db: DbDep, settings: SettingsDep
) -> PreferredDraft:
    """Bản nháp để đề nghị đưa câu đã sửa vào kho: chỉ chuyên viên phụ trách, chỉ quyết định "Sửa
    rồi chấp nhận" hiện hành, chưa đề nghị lần nào. Không ghi gì."""
    source = _source(db, decision_id, user)
    kb = knowledge(settings)
    contract_types, clause_types = _labels(settings)
    if source.contract.created_by != user.id or source.decision.decided_by != user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Chỉ chuyên viên phụ trách, người đã sửa câu này, mới đề nghị đưa vào kho",
        )
    if existing := library.clauses_of_decisions(db, [source.decision]):
        clause = next(iter(existing.values()))
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Câu này đã được đề nghị đưa vào kho (#{clause.id})"
        )
    try:
        draft = library.draft(source, {i.id: i for i in kb.checklist.items}, clause_types)
    except library.LibraryRejected as exc:
        raise _raise(exc) from None
    return PreferredDraft(
        decision_id=decision_id,
        contract_type=draft.contract_type,  # type: ignore[arg-type]
        contract_type_label=contract_types[draft.contract_type],
        clause_type=draft.clause_type,
        clause_type_label=clause_types[draft.clause_type],
        x_party=draft.x_party,  # type: ignore[arg-type]
        item=draft.item,
        title=draft.title,
        body=draft.body,
        max_title_chars=TITLE_CHARS,
        max_body_chars=PREFERRED_CHARS,
    )


@router.post("/decisions/{decision_id}/preferred-clause", status_code=status.HTTP_201_CREATED)
def propose_preferred(
    decision_id: int,
    body: PreferredProposal,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
) -> PreferredClauseOut:
    """Đề nghị đưa câu đã sửa vào kho; trưởng phòng duyệt rồi mới dùng.

    Câu còn tên các bên, họ tên, mã số thuế / số tài khoản, email hay điện thoại của hợp đồng gốc:
    422, chưa ghi gì. Đã đề nghị rồi, hoặc kho đã có đúng câu này: 409.
    """
    source = _source(db, decision_id, user)
    kb = knowledge(settings)
    _, clause_types = _labels(settings)
    assert user.id is not None
    try:
        clause = library.propose(
            db,
            source=source,
            user_id=user.id,
            title=body.title,
            body=body.body,
            note=body.note,
            items={i.id: i for i in kb.checklist.items},
            clause_names=clause_types,
        )
    except library.LibraryRejected as exc:
        db.rollback()
        raise _raise(exc) from None
    return _outs(db, user, settings, [clause])[0]


@router.get("/preferred-clauses")
def list_preferred(
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    status_: Annotated[PreferredStatus | None, Query(alias="status")] = None,
    contract_type: ContractTypeCode | None = None,
    clause_type: Annotated[str | None, Query(max_length=100)] = None,
) -> list[PreferredClauseOut]:
    """Điều khoản trong kho, mới đề nghị trước. Trưởng phòng thấy mọi đề nghị; chuyên viên thấy
    điều khoản đã duyệt / ngừng dùng và đề nghị của chính mình."""
    assert user.id is not None
    rows = library.visible_clauses(
        db,
        user_id=user.id,
        role=user.role,
        status=status_,
        contract_type=contract_type,
        clause_type=clause_type,
    )
    return _outs(db, user, settings, list(rows))


@router.post("/preferred-clauses/{clause_id}/review")
def review_preferred(
    clause_id: int,
    body: PreferredReview,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
) -> PreferredClauseOut:
    """Trưởng phòng: `duyet` hoặc `tu_choi` (bắt buộc lý do) một đề nghị đang chờ; `ngung_dung`
    (bắt buộc lý do) một điều khoản đã duyệt — từ lần rà soát sau không dùng nữa.

    Không phải trưởng phòng: 403. Sai trạng thái (kể cả bấm hai lần): 409.
    """
    assert user.id is not None
    try:
        clause = library.review(
            db,
            clause_id=clause_id,
            user_id=user.id,
            role=user.role,
            action=body.action,
            note=body.note,
        )
    except library.LibraryRejected as exc:
        db.rollback()
        raise _raise(exc) from None
    return _outs(db, user, settings, [clause])[0]
