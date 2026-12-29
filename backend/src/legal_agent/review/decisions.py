"""Quyết định của luật sư với từng đề xuất (việc 2.5) — docs/decisions.md.

Bảng `decisions` CHỈ THÊM (trigger trong migration 0001): đổi ý thì thêm dòng mới, dòng mới nhất (id
lớn nhất) của mỗi đề xuất là quyết định hiện hành. Không phụ thuộc FastAPI.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import distinct_on
from sqlmodel import Session, col, select

from legal_agent.db.models import AuditLog, Contract, ContractVersion, Decision, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.review.approvals import lock_contract, locked_note
from legal_agent.review.models import ILLEGAL

Action = Literal["chap_nhan", "tu_choi", "sua_chap_nhan"]


class DecisionRejected(Exception):
    """Không được quyết định: không phải người phụ trách (khong_phai_nguoi_phu_trach), hoặc kết
    quả đã cũ / hợp đồng đã khóa (khoa)."""

    def __init__(self, message: str, reason: Literal["khong_phai_nguoi_phu_trach", "khoa"]):
        super().__init__(message)
        self.reason = reason


def check_can_decide(
    session: Session, user_id: int, contract: Contract, version: ContractVersion, run: ReviewRun
) -> None:
    # Khóa dòng hợp đồng tới khi ghi xong quyết định: không chen được với lúc trình (approvals.py)
    lock_contract(session, contract)
    if contract.created_by != user_id:
        raise DecisionRejected(
            "Chỉ chuyên viên phụ trách hợp đồng mới quyết định từng đề xuất; "
            "trưởng phòng duyệt hoặc trả lại cả hợp đồng",
            "khong_phai_nguoi_phu_trach",
        )
    if (note := locked_note(contract)) is not None:
        raise DecisionRejected(f"{note} — không đổi quyết định được", "khoa")
    latest_version = session.exec(
        select(func.max(ContractVersion.version_no)).where(
            ContractVersion.contract_id == contract.id
        )
    ).one()
    if version.version_no != latest_version:
        raise DecisionRejected("Đã có phiên bản mới hơn của hợp đồng", "khoa")
    latest_run = session.exec(
        select(func.max(ReviewRun.id)).where(
            ReviewRun.version_id == version.id, ReviewRun.status == "xong"
        )
    ).one()
    if run.id != latest_run:
        raise DecisionRejected(
            "Đã có lần rà soát mới hơn — hãy quyết định trên kết quả mới nhất", "khoa"
        )


def latest_decisions(session: Session, finding_ids: Iterable[int]) -> dict[int, Decision]:
    """Quyết định hiện hành của từng đề xuất (chưa quyết định thì không có trong kết quả)."""
    ids = list(finding_ids)
    if not ids:
        return {}
    rows = session.exec(
        select(Decision)
        .where(col(Decision.finding_id).in_(ids))
        .ext(distinct_on(col(Decision.finding_id)))
        .order_by(col(Decision.finding_id), col(Decision.id).desc())
    ).all()
    return {row.finding_id: row for row in rows}


def _clean(text: str | None) -> str | None:
    text = (text or "").strip()
    return text or None


def record_decision(
    session: Session,
    *,
    finding: FindingRow,
    contract: Contract,
    user_id: int,
    action: Action,
    reason: str | None = None,
    edited_text: str | None = None,
) -> tuple[Decision, bool]:
    """Thêm một quyết định (đã commit). Trả về (quyết định, có thêm dòng mới không).

    Trùng hệt quyết định hiện hành (bấm hai lần) thì trả lại dòng cũ, không thêm.
    """
    assert finding.id is not None and contract.id is not None
    reason, edited_text = _clean(reason), _clean(edited_text)
    current = latest_decisions(session, [finding.id]).get(finding.id)
    if current is not None and (
        current.decided_by,
        current.action,
        current.reason,
        current.edited_text,
    ) == (user_id, action, reason, edited_text):
        return current, False
    decision = Decision(
        finding_id=finding.id,
        decided_by=user_id,
        action=action,
        reason=reason,
        edited_text=edited_text,
    )
    session.add(decision)
    contract.updated_at = datetime.now(UTC)
    session.add(contract)
    # Nhật ký chỉ ghi mã: lý do, câu đã sửa là nội dung hợp đồng — nằm trong bảng decisions
    session.add(
        AuditLog(
            actor_id=user_id,
            action="quyet_dinh",
            entity_type="contract",
            entity_id=contract.id,
            details={
                "finding_id": finding.id,
                "run_id": finding.run_id,
                "item": finding.item,
                "action": action,
                # cảnh báo trái luật (việc 5.3): nhật ký nêu rõ, nhất là khi bị từ chối
                **(
                    {"trai_luat": True}
                    if finding.risk_kind == ILLEGAL and finding.outcome == "finding"
                    else {}
                ),
            },
        )
    )
    session.commit()
    session.refresh(decision)
    return decision, True


def decision_counts(session: Session, run_ids: Iterable[int]) -> dict[int, dict[str, int]]:
    """Số đề xuất theo quyết định HIỆN HÀNH, cho từng lần rà soát: {run_id: {"chap_nhan": 5, …}}.

    Chỉ có các hành động có ít nhất một đề xuất; đề xuất chưa quyết định không đếm ở đây.
    """
    ids = list(run_ids)
    if not ids:
        return {}
    rows = session.exec(
        select(FindingRow.run_id, Decision.action)
        .select_from(Decision)
        .join(FindingRow, col(FindingRow.id) == col(Decision.finding_id))
        .where(col(FindingRow.run_id).in_(ids))
        .ext(distinct_on(col(Decision.finding_id)))
        .order_by(col(Decision.finding_id), col(Decision.id).desc())
    ).all()
    counts: dict[int, Counter[str]] = {}
    for run_id, action in rows:
        counts.setdefault(run_id, Counter())[action] += 1
    return {run_id: dict(counter) for run_id, counter in counts.items()}
