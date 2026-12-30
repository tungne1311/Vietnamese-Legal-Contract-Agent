"""Học từ quyết định (việc 6.2) — docs/item-notes.md.

- Trưởng phòng: xem quyết định của luật sư gom theo item checklist (`GET /checklist-feedback`) —
  số đề xuất, chấp nhận / sửa / từ chối, lý do từ chối mới nhất, tỷ lệ chấp nhận trước và sau khi
  item có ghi chú; viết / sửa ghi chú áp dụng (`POST /item-notes`), bỏ ghi chú
  (`POST /item-notes/{id}/retire`).
- Ai cũng xem được ghi chú (`GET /item-notes`): ghi chú đi kèm câu hỏi ở mọi lần rà soát nên
  chuyên viên cũng cần biết Agent đang được dặn gì.

Không gọi LLM. Quyền kiểm ở máy chủ (review/item_notes.py).
"""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from legal_agent.api.contracts import can_see
from legal_agent.api.deps import CurrentUserDep, DbDep, ManagerDep, SettingsDep
from legal_agent.api.reviews import knowledge
from legal_agent.auth import user_names
from legal_agent.config import Settings
from legal_agent.db.models import ITEM_NOTE_CHARS, Contract, ItemNote
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.review import item_notes
from legal_agent.review.item_notes import ItemFeedback, Rate

router = APIRouter(tags=["ghi chú checklist"])

REJECTED_STATUS = {
    "khong_co": status.HTTP_404_NOT_FOUND,
    "khong_duoc_phep": status.HTTP_403_FORBIDDEN,
    "khong_dung_duoc": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "thong_tin_rieng": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "trung": status.HTTP_409_CONFLICT,
}


class ItemNoteIn(BaseModel):
    item: str = Field(min_length=1, max_length=50, description="Mã item checklist, vd CH-13")
    body: str = Field(
        min_length=1,
        max_length=ITEM_NOTE_CHARS,
        description="Quy tắc chung — không có họ tên, email, điện thoại, mã số",
    )


class ItemNoteRetire(BaseModel):
    reason: str = Field(min_length=1, max_length=2000)


class ItemNoteOut(BaseModel):
    id: int
    item: str
    clause_type_label: str | None  # "Phạt vi phạm"; null: item không còn trong checklist
    body: str
    active: bool
    replaces_id: int | None  # bản cũ mà ghi chú này thay
    created_by: int
    created_by_name: str
    created_at: datetime
    retired_by: int | None
    retired_by_name: str | None
    retired_at: datetime | None
    retire_note: str | None  # lý do bỏ hẳn; null nếu thôi dùng vì có bản mới


class RateOut(BaseModel):
    decided: int  # số đề xuất đã quyết định
    accepted: int  # chấp nhận + sửa rồi chấp nhận
    rate: float | None  # accepted / decided; null khi chưa có quyết định nào


class RejectReasonOut(BaseModel):
    decision_id: int
    finding_id: int
    # Hợp đồng của đề xuất — null khi người xem không mở được (chỉ để phòng xa)
    contract_id: int | None
    contract_title: str | None
    reason: str
    decided_by_name: str
    created_at: datetime
    with_note: bool  # lần rà soát đó đã có ghi chú cho item


class ItemFeedbackOut(BaseModel):
    item: str
    question: str
    clause_type: str
    clause_type_label: str
    check_method: str
    severity: str
    note_blocker: str | None  # vì sao item này không có ghi chú được; null: được
    findings: int
    chap_nhan: int
    sua_chap_nhan: int
    tu_choi: int
    undecided: int
    without_note: RateOut  # các lần rà soát chưa có ghi chú cho item
    with_note: RateOut  # các lần rà soát đã có ghi chú (bất kỳ bản nào)
    rejected_total: int
    reasons: list[RejectReasonOut]  # mới trước, tối đa REASONS_SHOWN
    note: ItemNoteOut | None  # ghi chú đang dùng


class ChecklistFeedback(BaseModel):
    items: list[ItemFeedbackOut]  # theo thứ tự checklist
    max_note_chars: int
    reasons_shown: int


def _items(settings: Settings) -> list[ChecklistItem]:
    return list(knowledge(settings).checklist.items)


def _clause_names(settings: Settings) -> dict[str, str]:
    return {ct.code: ct.name for ct in knowledge(settings).taxonomy.clause_types}


def _note_outs(db: Session, settings: Settings, rows: list[ItemNote]) -> list[ItemNoteOut]:
    clause_names = _clause_names(settings)
    clause_of = {item.id: item.clause_type for item in _items(settings)}
    people = {r.created_by for r in rows} | {r.retired_by for r in rows if r.retired_by}
    names = user_names(db, people)
    outs = []
    for row in rows:
        assert row.id is not None
        clause = clause_of.get(row.item)
        outs.append(
            ItemNoteOut(
                id=row.id,
                item=row.item,
                clause_type_label=clause_names.get(clause, clause) if clause else None,
                body=row.body,
                active=row.retired_at is None,
                replaces_id=row.replaces_id,
                created_by=row.created_by,
                created_by_name=names.get(row.created_by, ""),
                created_at=row.created_at,
                retired_by=row.retired_by,
                retired_by_name=names.get(row.retired_by) if row.retired_by else None,
                retired_at=row.retired_at,
                retire_note=row.retire_note,
            )
        )
    return outs


def _rate(rate: Rate) -> RateOut:
    return RateOut(decided=rate.decided, accepted=rate.accepted, rate=rate.value)


def _raise(exc: item_notes.NoteRejected) -> HTTPException:
    return HTTPException(REJECTED_STATUS[exc.reason], str(exc))


@router.get("/checklist-feedback")
def checklist_feedback(user: ManagerDep, db: DbDep, settings: SettingsDep) -> ChecklistFeedback:
    """Trưởng phòng: quyết định của luật sư gom theo item checklist, kèm ghi chú đang dùng.

    Đếm quyết định hiện hành của đề xuất trên các lần rà soát đã xong; đề xuất chép từ bản trước
    kèm quyết định chép theo không đếm lại. Không gọi LLM.
    """
    items = _items(settings)
    clause_names = _clause_names(settings)
    stats = item_notes.feedback(db, items)
    notes = item_notes.active_notes(db)
    note_outs = {n.item: n for n in _note_outs(db, settings, list(notes.values()))}
    reasons = [r for s in stats.values() for r in s.reasons]
    contract_ids = {r.contract_id for r in reasons}
    contracts = (
        {c.id: c for c in db.exec(select(Contract).where(col(Contract.id).in_(contract_ids))).all()}
        if contract_ids
        else {}
    )
    names = user_names(db, {r.decided_by for r in reasons})

    def reason_out(r: item_notes.RejectReason) -> RejectReasonOut:
        contract = contracts.get(r.contract_id)
        shown = contract is not None and can_see(user, contract)
        return RejectReasonOut(
            decision_id=r.decision_id,
            finding_id=r.finding_id,
            contract_id=r.contract_id if shown else None,
            contract_title=contract.title if shown and contract else None,
            reason=r.reason,
            decided_by_name=names.get(r.decided_by, ""),
            created_at=r.created_at,
            with_note=r.note_id is not None,
        )

    def out(item: ChecklistItem, s: ItemFeedback) -> ItemFeedbackOut:
        return ItemFeedbackOut(
            item=item.id,
            question=item.question,
            clause_type=item.clause_type,
            clause_type_label=clause_names.get(item.clause_type, item.clause_type),
            check_method=item.check_method,
            severity=item.severity,
            note_blocker=item_notes.note_blocker(item),
            findings=s.findings,
            chap_nhan=s.counts["chap_nhan"],
            sua_chap_nhan=s.counts["sua_chap_nhan"],
            tu_choi=s.counts["tu_choi"],
            undecided=s.undecided,
            without_note=_rate(s.without_note),
            with_note=_rate(s.with_note),
            rejected_total=s.rejected_total,
            reasons=[reason_out(r) for r in s.reasons],
            note=note_outs.get(item.id),
        )

    return ChecklistFeedback(
        items=[out(item, stats[item.id]) for item in items],
        max_note_chars=ITEM_NOTE_CHARS,
        reasons_shown=item_notes.REASONS_SHOWN,
    )


@router.get("/item-notes")
def list_item_notes(
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    item: Annotated[str | None, Query(max_length=50)] = None,
    active: bool | None = None,
) -> list[ItemNoteOut]:
    """Ghi chú áp dụng, mới trước — cả bản đã thôi dùng (`active=false`) hoặc chỉ bản đang dùng
    (`active=true`). Ai cũng xem được: ghi chú đi kèm câu hỏi ở mọi lần rà soát."""
    rows = item_notes.history(db, item)
    if active is not None:
        rows = [r for r in rows if (r.retired_at is None) == active]
    return _note_outs(db, settings, rows)


@router.post("/item-notes", status_code=status.HTTP_201_CREATED)
def save_item_note(
    body: ItemNoteIn, user: CurrentUserDep, db: DbDep, settings: SettingsDep
) -> ItemNoteOut:
    """Trưởng phòng viết ghi chú áp dụng cho một item; item đã có ghi chú thì bản cũ thôi dùng.

    Từ lần rà soát sau, Agent đọc ghi chú này kèm câu hỏi của item. Không phải trưởng phòng: 403.
    Item không hỏi LLM, hoặc câu còn họ tên / email / điện thoại / mã số: 422. Giống hệt ghi chú
    đang dùng: 409.
    """
    assert user.id is not None
    found = {i.id: i for i in _items(settings)}.get(body.item)
    try:
        note = item_notes.save_note(db, item=found, user_id=user.id, role=user.role, body=body.body)
    except item_notes.NoteRejected as exc:
        db.rollback()
        raise _raise(exc) from None
    return _note_outs(db, settings, [note])[0]


@router.post("/item-notes/{note_id}/retire")
def retire_item_note(
    note_id: int, body: ItemNoteRetire, user: CurrentUserDep, db: DbDep, settings: SettingsDep
) -> ItemNoteOut:
    """Trưởng phòng bỏ một ghi chú đang dùng, không thay bản mới (bắt buộc lý do) — từ lần rà soát
    sau item được hỏi như trước khi có ghi chú. Không phải trưởng phòng: 403. Đã thôi dùng: 409."""
    assert user.id is not None
    try:
        note = item_notes.retire_note(
            db, note_id=note_id, user_id=user.id, role=user.role, reason=body.reason
        )
    except item_notes.NoteRejected as exc:
        db.rollback()
        raise _raise(exc) from None
    return _note_outs(db, settings, [note])[0]
