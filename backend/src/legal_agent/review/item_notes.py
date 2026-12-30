"""Học từ quyết định (việc 6.2) — docs/item-notes.md.

Luật sư Từ chối một đề xuất thì phải ghi lý do. Ở đây:
1. `feedback`: gom các quyết định theo từng item checklist — bao nhiêu đề xuất, bao nhiêu chấp nhận
   / sửa / từ chối, các lý do từ chối mới nhất, tỷ lệ chấp nhận trước và sau khi item có ghi chú.
2. `save_note` / `retire_note`: trưởng phòng đọc các lý do đó rồi viết một **ghi chú áp dụng** cho
   item (vd "X chấp nhận mức phạt tới 8% trong hợp đồng dịch vụ đã đàm phán; chỉ coi là rủi ro khi
   cao hơn"). Mỗi item tối đa một ghi chú đang dùng; sửa là thêm bản mới, bản cũ thôi dùng.
3. `active_notes`: mỗi lần rà soát đọc ghi chú đang dùng lúc bắt đầu; Agent đưa ghi chú vào câu hỏi
   của đúng item đó (review/agent.py), và lần rà soát ghi lại mã ghi chú đã dùng
   (`diagnostics.item_notes`) — để đo tỷ lệ chấp nhận trước / sau.

Không gọi LLM ở đâu cả: lý do từ chối do luật sư viết, có thể chứa tên đối tác, con số của hợp
đồng — không gửi đi, cũng không tự đưa vào prompt. Chỉ câu ghi chú do trưởng phòng viết mới vào
prompt, và câu đó được kiểm không có họ tên, email, điện thoại, mã số.

Nhật ký chỉ ghi mã — câu ghi chú nằm trong bảng `item_notes`. Không phụ thuộc FastAPI.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from legal_agent.db.models import (
    ITEM_NOTE_CHARS,
    AuditLog,
    ContractVersion,
    Decision,
    ItemNote,
    ReviewRun,
)
from legal_agent.db.models import Finding as FindingRow
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.llm.redact import private_patterns
from legal_agent.review.decisions import latest_decisions

# Item được hỏi LLM: ghi chú đi kèm câu hỏi. Item do code kiểm (thiếu điều khoản, phần căn cứ) hoặc
# không có câu hỏi riêng (rủi ro ngoài checklist): ghi chú không có tác dụng gì
NOTE_METHODS = ("llm", "rule")
REASONS_SHOWN = 20  # số lý do từ chối mới nhất trả về cho mỗi item

Reason = Literal["khong_co", "khong_duoc_phep", "khong_dung_duoc", "thong_tin_rieng", "trung"]


class NoteRejected(Exception):
    """Không làm được: không có (khong_co), không phải trưởng phòng (khong_duoc_phep), item không
    hỏi LLM (khong_dung_duoc), câu còn thông tin riêng (thong_tin_rieng), giống hệt ghi chú đang
    dùng / ghi chú đã thôi dùng (trung)."""

    def __init__(self, message: str, reason: Reason):
        super().__init__(message)
        self.reason = reason


def can_note(item: ChecklistItem) -> bool:
    return item.check_method in NOTE_METHODS


def note_blocker(item: ChecklistItem) -> str | None:
    """Vì sao item này không có ghi chú áp dụng được; None: được."""
    if can_note(item):
        return None
    if item.check_method == "ngoai_checklist":
        return "Rủi ro ngoài checklist không có câu hỏi riêng cho LLM"
    return "Item do code kiểm, không hỏi LLM: ghi chú không có tác dụng — sửa checklist nếu cần"


# --- Ghi chú ----------------------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def active_notes(session: Session) -> dict[str, ItemNote]:
    """Ghi chú đang dùng theo mã item — đọc một lần lúc bắt đầu MỘT lần rà soát."""
    rows = session.exec(select(ItemNote).where(col(ItemNote.retired_at).is_(None))).all()
    return {row.item: row for row in rows}


def history(session: Session, item: str | None = None) -> list[ItemNote]:
    """Mọi ghi chú (cả đã thôi dùng), mới trước."""
    query = select(ItemNote)
    if item is not None:
        query = query.where(ItemNote.item == item)
    return list(session.exec(query.order_by(col(ItemNote.id).desc())).all())


def _audit(session: Session, user_id: int, action: str, note: ItemNote, **details) -> None:
    session.add(
        AuditLog(
            actor_id=user_id,
            action=action,
            entity_type="item_note",
            entity_id=note.id,
            details={"item": note.item, "note_id": note.id, **details},
        )
    )


def _require_head(role: str, what: str) -> None:
    if role != "truong_phong":
        raise NoteRejected(f"Chỉ trưởng phòng {what}", "khong_duoc_phep")


def save_note(
    session: Session,
    *,
    item: ChecklistItem | None,
    user_id: int,
    role: str,
    body: str,
) -> ItemNote:
    """Ghi chú mới cho item; đã có thì thay (bản cũ thôi dùng, bản mới trỏ về nó). Commit."""
    _require_head(role, "viết ghi chú áp dụng cho checklist")
    if item is None:
        raise NoteRejected("Không có item này trong checklist", "khong_co")
    if (blocker := note_blocker(item)) is not None:
        raise NoteRejected(blocker, "khong_dung_duoc")
    body = body.strip()
    if not body or len(body) > ITEM_NOTE_CHARS:
        raise NoteRejected(f"Ghi chú từ 1 đến {ITEM_NOTE_CHARS} ký tự", "khong_dung_duoc")
    if kinds := private_patterns(body):
        raise NoteRejected(
            f"Ghi chú còn thông tin riêng ({', '.join(kinds)}): ghi chú đi kèm mọi lần rà soát nên "
            "chỉ viết quy tắc chung, không viết thông tin của một hợp đồng hay một người",
            "thong_tin_rieng",
        )
    # Khóa ghi chú đang dùng: hai trưởng phòng cùng lưu thì người sau chờ người trước
    current = session.exec(
        select(ItemNote)
        .where(ItemNote.item == item.id, col(ItemNote.retired_at).is_(None))
        .with_for_update()
    ).first()
    if current is not None and _norm(current.body) == _norm(body):
        raise NoteRejected("Ghi chú đang dùng đã đúng như vậy", "trung")
    if current is not None:
        current.retired_by = user_id
        current.retired_at = _now()
        session.add(current)
        session.flush()  # index UNIQUE một phần: bản cũ phải thôi dùng trước khi thêm bản mới
    note = ItemNote(
        item=item.id,
        body=body,
        replaces_id=current.id if current is not None else None,
        created_by=user_id,
    )
    session.add(note)
    try:
        session.flush()
    except IntegrityError:  # người khác vừa thêm ghi chú cho item này (chưa có bản nào để khóa)
        session.rollback()
        raise NoteRejected("Item này vừa có ghi chú khác — tải lại trang", "trung") from None
    _audit(
        session,
        user_id,
        "ghi_chu_item",
        note,
        **({"replaces_id": current.id} if current is not None else {}),
    )
    session.commit()
    session.refresh(note)
    return note


def retire_note(
    session: Session, *, note_id: int, user_id: int, role: str, reason: str | None
) -> ItemNote:
    """Bỏ một ghi chú đang dùng, không thay bằng ghi chú mới (bắt buộc lý do). Commit."""
    _require_head(role, "bỏ ghi chú áp dụng")
    note = session.exec(select(ItemNote).where(ItemNote.id == note_id).with_for_update()).first()
    if note is None:
        raise NoteRejected("Không có ghi chú này", "khong_co")
    if note.retired_at is not None:
        raise NoteRejected("Ghi chú này đã thôi dùng", "trung")
    reason = (reason or "").strip()
    if not reason:
        raise NoteRejected("Cần lý do bỏ ghi chú", "khong_dung_duoc")
    note.retired_by = user_id
    note.retired_at = _now()
    note.retire_note = reason
    session.add(note)
    _audit(session, user_id, "bo_ghi_chu_item", note)
    session.commit()
    session.refresh(note)
    return note


# --- Gom quyết định theo item ------------------------------------------------------------------


@dataclass
class Rate:
    """Tỷ lệ chấp nhận: (chấp nhận + sửa rồi chấp nhận) / số đề xuất đã quyết định."""

    decided: int = 0
    accepted: int = 0

    @property
    def value(self) -> float | None:
        return self.accepted / self.decided if self.decided else None


@dataclass(frozen=True)
class RejectReason:
    decision_id: int
    finding_id: int
    contract_id: int
    reason: str
    decided_by: int
    created_at: datetime
    note_id: int | None  # ghi chú của item đã dùng ở lần rà soát đó


@dataclass
class ItemFeedback:
    item: str
    findings: int = 0
    counts: dict[str, int] = field(
        default_factory=lambda: {"chap_nhan": 0, "sua_chap_nhan": 0, "tu_choi": 0}
    )
    undecided: int = 0
    without_note: Rate = field(default_factory=Rate)
    with_note: Rate = field(default_factory=Rate)
    rejected_total: int = 0
    reasons: list[RejectReason] = field(default_factory=list)


def _counted(finding: FindingRow, decision: Decision | None) -> bool:
    """Mỗi lần luật sư quyết định một lần. Đề xuất chép từ lần rà soát bản trước (việc 5.2) kèm
    quyết định chép theo là bản sao — không đếm lại; chỉ đếm khi luật sư quyết định lại trên nó."""
    if finding.carried_from_id is None:
        return True
    return decision is not None and decision.carried_from_id is None


def feedback(session: Session, items: Sequence[ChecklistItem]) -> dict[str, ItemFeedback]:
    """Quyết định hiện hành của mọi đề xuất trên các lần rà soát đã xong, gom theo item."""
    rows = session.exec(
        select(FindingRow, ReviewRun, ContractVersion.contract_id)
        .join(ReviewRun, col(ReviewRun.id) == FindingRow.run_id)
        .join(ContractVersion, col(ContractVersion.id) == ReviewRun.version_id)
        .where(ReviewRun.status == "xong")
    ).all()
    decisions = latest_decisions(session, [f.id for f, _, _ in rows if f.id is not None])
    result = {item.id: ItemFeedback(item.id) for item in items}
    reasons: dict[str, list[RejectReason]] = defaultdict(list)
    for finding, run, contract_id in rows:
        stats = result.get(finding.item)
        assert finding.id is not None
        decision = decisions.get(finding.id)
        if stats is None or not _counted(finding, decision):
            continue
        applied: Mapping[str, int] = run.diagnostics.get("item_notes") or {}
        note_id = applied.get(finding.item)
        stats.findings += 1
        if decision is None:
            stats.undecided += 1
            continue
        stats.counts[decision.action] += 1
        rate = stats.with_note if note_id is not None else stats.without_note
        rate.decided += 1
        rate.accepted += decision.action != "tu_choi"
        if decision.action == "tu_choi" and decision.reason:
            assert decision.id is not None
            reasons[finding.item].append(
                RejectReason(
                    decision_id=decision.id,
                    finding_id=finding.id,
                    contract_id=contract_id,
                    reason=decision.reason,
                    decided_by=decision.decided_by,
                    created_at=decision.created_at,
                    note_id=note_id,
                )
            )
    for code, found in reasons.items():
        found.sort(key=lambda r: r.decision_id, reverse=True)
        result[code].rejected_total = len(found)
        result[code].reasons = found[:REASONS_SHOWN]
    return result
