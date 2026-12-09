"""Tóm tắt một lần rà soát — dùng chung cho API rà soát (api/reviews.py) và danh sách hợp đồng
(api/contracts.py, cột "lần rà soát gần nhất"). Tách riêng để hai module không import vòng.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import defer
from sqlmodel import Session, col, select

from legal_agent.db.models import DECISION_ACTIONS, ContractVersion, ReviewRun, RunStatus
from legal_agent.db.models import Finding as FindingRow
from legal_agent.review import decisions, runs


class ReviewSummary(BaseModel):
    id: int
    contract_id: int
    version_no: int
    status: RunStatus
    current_step: runs.Step | None
    current_step_label: str | None
    started_by: int
    started_at: datetime
    finished_at: datetime | None
    llm_model: str | None
    cost_usd: float | None
    finding_count: int
    needs_review_count: int
    decided_count: int  # số đề xuất đã có quyết định
    # quyết định hiện hành: {chap_nhan, tu_choi, sua_chap_nhan, chua_quyet_dinh: số đề xuất}
    decision_counts: dict[str, int]
    errors: list[str]


# Cột lớn (JSONB) không cần cho bản tóm tắt
_HEAVY_COLUMNS = (ReviewRun.profile, ReviewRun.articles, ReviewRun.digest)


def finding_counts(db: Session, run_ids: list[int]) -> dict[tuple[int, str], int]:
    """Số đề xuất theo (lần rà soát, outcome)."""
    rows = db.exec(
        select(FindingRow.run_id, FindingRow.outcome, func.count())
        .where(col(FindingRow.run_id).in_(run_ids))
        .group_by(col(FindingRow.run_id), col(FindingRow.outcome))
    ).all()
    return {(run_id, outcome): count for run_id, outcome, count in rows}


def summary_fields(
    run: ReviewRun,
    contract_id: int,
    version_no: int,
    counts: dict[tuple[int, str], int],
    decided: dict[int, dict[str, int]],
) -> dict[str, Any]:
    """`decided`: kết quả của decisions.decision_counts."""
    assert run.id is not None
    total = counts.get((run.id, "finding"), 0) + counts.get((run.id, "needs_review"), 0)
    current = decided.get(run.id, {})
    by_action = {action: current.get(action, 0) for action in DECISION_ACTIONS}
    return {
        "id": run.id,
        "contract_id": contract_id,
        "version_no": version_no,
        "status": run.status,
        "current_step": run.current_step,
        "current_step_label": runs.STEP_LABELS.get(run.current_step or "", run.current_step),
        "started_by": run.started_by,
        "started_at": run.started_at,
        "finished_at": run.finished_at,
        "llm_model": run.llm_model,
        "cost_usd": float(run.cost_usd) if run.cost_usd is not None else None,
        "finding_count": counts.get((run.id, "finding"), 0),
        "needs_review_count": counts.get((run.id, "needs_review"), 0),
        "decided_count": sum(current.values()),
        "decision_counts": by_action | {"chua_quyet_dinh": total - sum(current.values())},
        "errors": list(run.errors),
    }


def expire_stale(db: Session) -> None:
    """Lần rà soát kẹt "đang chạy" quá lâu (máy chủ tắt giữa chừng) → lỗi."""
    if runs.expire_stale_runs(db):
        db.commit()


def summarize_runs(
    db: Session, rows: Iterable[ReviewRun], versions: dict[int, tuple[int, int]]
) -> list[ReviewSummary]:
    """`versions`: version_id → (contract_id, version_no)."""
    rows = list(rows)
    run_ids = [run.id for run in rows if run.id is not None]
    counts, decided = finding_counts(db, run_ids), decisions.decision_counts(db, run_ids)
    return [
        ReviewSummary(**summary_fields(run, *versions[run.version_id], counts, decided))
        for run in rows
    ]


def runs_of_version(db: Session, version_id: int) -> list[ReviewRun]:
    """Các lần rà soát của một phiên bản, mới nhất trước (không tải cột lớn)."""
    return list(
        db.exec(
            select(ReviewRun)
            .options(*(defer(c) for c in _HEAVY_COLUMNS))  # type: ignore[arg-type]
            .where(ReviewRun.version_id == version_id)
            .order_by(col(ReviewRun.id).desc())
        ).all()
    )


def latest_reviews(db: Session, versions: Iterable[ContractVersion]) -> dict[int, ReviewSummary]:
    """Lần rà soát mới nhất của mỗi phiên bản (version_id → tóm tắt). Một câu truy vấn cho cả danh
    sách; phiên bản chưa rà soát lần nào thì không có trong kết quả."""
    by_id = {v.id: (v.contract_id, v.version_no) for v in versions if v.id is not None}
    if not by_id:
        return {}
    rows = list(
        db.exec(
            select(ReviewRun)
            .options(*(defer(c) for c in _HEAVY_COLUMNS))  # type: ignore[arg-type]
            .where(col(ReviewRun.version_id).in_(list(by_id)))
            .ext(distinct_on(col(ReviewRun.version_id)))
            .order_by(col(ReviewRun.version_id), col(ReviewRun.id).desc())
        ).all()
    )
    summaries = summarize_runs(db, rows, by_id)
    return {run.version_id: summary for run, summary in zip(rows, summaries, strict=True)}
