"""Rà soát hợp đồng qua API (việc 2.4) — docs/review-api.md.

`POST …/reviews` chạy đồ thị LangGraph và đẩy tiến độ từng bước về trình duyệt bằng Server-Sent
Events NGAY TRONG request đó (Cloud Run chỉ cấp CPU khi đang xử lý request). Việc rà soát chạy ở
một luồng riêng: trình duyệt ngắt kết nối giữa chừng thì lần rà soát vẫn chạy nốt và lưu kết quả;
xem lại bằng `GET /reviews/{id}`.
"""

import itertools
import logging
import queue
import threading
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import defer
from sqlmodel import Session, col, select

from legal_agent.api.contracts import can_see, load_contract, load_version
from legal_agent.api.decisions import DecisionOut, decision_out, user_names
from legal_agent.api.deps import CurrentUser, CurrentUserDep, DbDep
from legal_agent.api.warmup import NotReady, Warmup
from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import DECISION_ACTIONS, Contract, ContractVersion, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.llm import StructuredLlm
from legal_agent.review import decisions, runs

logger = logging.getLogger("uvicorn.error")
router = APIRouter(tags=["rà soát"])

# Máy chủ vừa khởi động: rà soát chờ mô hình + bộ công cụ tối đa ngần này
TOOLKIT_WAIT_SECONDS = 600
NOT_READY_MESSAGE = "Máy chủ chưa nạp xong mô hình — thử lại sau ít phút"


class ReviewRequest(BaseModel):
    x_party: Literal["A", "B"] | None = Field(
        default=None,
        description="Chỉ định X là Bên A hay Bên B khi hệ thống không tự nhận ra (x_party = null)",
    )


class ProposalOut(BaseModel):
    kind: str  # thay | chen
    before: str | None  # thay: nguyên văn trong hợp đồng; chen: null
    after: str
    note: str | None


class FindingOut(BaseModel):
    id: int
    position: int
    item: str  # mã item checklist
    article: str | None  # số Điều; null: thiếu điều khoản / cả hợp đồng
    outcome: str  # finding (rủi ro) | needs_review (cần xem xét)
    method: str  # missing | rule | llm
    severity: str | None  # cao | trung_binh | thap
    explanation: str
    quote: str | None  # nguyên văn trong hợp đồng, đã kiểm tra
    legal_basis: list[str]  # "LTM2005#D301"
    fix: str | None  # hướng sửa chung của checklist
    proposal: ProposalOut | None  # đoạn sửa riêng cho hợp đồng này
    decision: DecisionOut | None  # quyết định hiện hành của luật sư; null: chưa quyết định


class ReviewSummary(BaseModel):
    id: int
    contract_id: int
    version_no: int
    status: str  # dang_chay | xong | loi
    current_step: str | None
    current_step_label: str | None
    started_by: int
    started_at: datetime
    finished_at: datetime | None
    llm_model: str | None
    cost_usd: float | None
    finding_count: int
    needs_review_count: int
    decided_count: int  # số đề xuất đã có quyết định
    errors: list[str]


class ReviewDetail(ReviewSummary):
    x_party_override: str | None
    profile: dict[str, Any] | None  # loại hợp đồng, vai trò của X, thương mại / dân sự + lý do
    articles: list[Any] | None  # loại điều khoản của từng Điều
    digest: dict[str, Any] | None  # tóm tắt + dữ kiện chính
    usage: dict[str, Any]  # số lần gọi, token
    # quyết định hiện hành: {chap_nhan, tu_choi, sua_chap_nhan, chua_quyet_dinh: số đề xuất}
    decision_counts: dict[str, int]
    findings: list[FindingOut]


# --- Bắt đầu rà soát -----------------------------------------------------------------


@dataclass(frozen=True)
class StartedReview:
    run_id: int
    events: "queue.Queue[tuple[str, dict[str, Any]] | None]"


def _work(
    state: Any,
    run_id: int,
    contract: ParsedContract,
    llm: StructuredLlm,
    events: "queue.Queue[tuple[str, dict[str, Any]] | None]",
) -> None:
    """Chạy trong luồng riêng: chờ mô hình nếu máy chủ vừa khởi động, rồi chạy đồ thị."""

    def emit(event: str, data: dict[str, Any]) -> None:
        events.put((event, data))

    try:
        warmup: Warmup = state.warmup
        waiting = not warmup.toolkit_ready()
        step = {"step": "nap_mo_hinh", "label": runs.STEP_LABELS["nap_mo_hinh"]}
        if waiting:
            runs.set_step(state.engine, run_id, "nap_mo_hinh")
            emit("step", {**step, "status": "bat_dau"})
        try:
            toolkit = warmup.wait_toolkit(TOOLKIT_WAIT_SECONDS)
        except NotReady:
            runs.mark_failed(state.engine, run_id, NOT_READY_MESSAGE)
            emit("error", {"run_id": run_id, "message": NOT_READY_MESSAGE})
            return
        if waiting:
            emit("step", {**step, "status": "xong"})
        runs.execute_run(state.engine, run_id, contract, toolkit, llm, emit)
    except Exception as exc:  # lỗi ngoài đồ thị (cơ sở dữ liệu…) — không để luồng chết im lặng
        logger.warning("Rà soát %s lỗi: %s", run_id, type(exc).__name__)
        try:
            runs.mark_failed(state.engine, run_id)
        except Exception:
            logger.exception("Không ghi được trạng thái lỗi cho lần rà soát %s", run_id)
        emit("error", {"run_id": run_id, "message": runs.FAILED_MESSAGE})
    finally:
        state.review_slots.release()
        events.put(None)  # báo cho luồng SSE là đã hết sự kiện


def start_review(
    contract_id: int,
    version_no: int,
    request: Request,
    user: CurrentUserDep,
    db: DbDep,
    body: Annotated[ReviewRequest | None, Body()] = None,
) -> StartedReview:
    """Kiểm tra và tạo lần rà soát TRƯỚC khi mở luồng SSE — để còn trả được đúng mã lỗi."""
    state = request.app.state
    contract = load_contract(db, contract_id, user)
    version = load_version(db, contract, version_no)
    if version.read_status != "da_doc" or version.parsed is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Hợp đồng chưa đọc xong (bản scan cần đồng ý OCR trước khi rà soát)",
        )
    warmup: Warmup = state.warmup
    if not warmup.reviews_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Máy chủ này không được cấu hình để rà soát"
        )
    if warmup.status == "loi":
        # vd Qdrant chưa chạy, chưa nạp kho điều khoản mẫu, thiếu dữ liệu trong image
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Máy chủ chưa sẵn sàng để rà soát: nạp mô hình / dữ liệu bị lỗi — xem GET /health",
        )
    llm = state.llm_factory()
    if llm is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Máy chủ chưa cấu hình khóa Anthropic (LCA_ANTHROPIC_API_KEY)",
        )
    if not state.review_slots.acquire(blocking=False):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Máy chủ đang rà soát các hợp đồng khác, thử lại sau ít phút",
            headers={"Retry-After": "60"},
        )
    x_party = body.x_party if body else None
    try:
        assert user.id is not None
        run = runs.start_run(
            db,
            contract,
            version,
            user.id,
            llm_model=getattr(llm, "model", None),
            llm_effort=state.settings.llm_effort,
            x_party=x_party,
        )
    except runs.RunAlreadyActive:
        state.review_slots.release()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Phiên bản này đang được rà soát, chờ lần đó xong"
        ) from None
    except BaseException:
        state.review_slots.release()
        raise
    parsed = ParsedContract.model_validate(version.parsed)
    if x_party is not None:
        parsed = parsed.with_x_party(x_party)
    assert run.id is not None
    events: queue.Queue[tuple[str, dict[str, Any]] | None] = queue.Queue()
    threading.Thread(
        target=_work,
        args=(state, run.id, parsed, llm, events),
        name=f"review-{run.id}",
        daemon=True,
    ).start()
    return StartedReview(run.id, events)


@router.post(
    "/contracts/{contract_id}/versions/{version_no}/reviews", response_class=EventSourceResponse
)
def run_review(
    started: Annotated[StartedReview, Depends(start_review)],
) -> Iterable[ServerSentEvent]:
    """Rà soát một phiên bản; tiến độ đẩy về bằng **Server-Sent Events**:

    - `run`: `{run_id}` — ngay khi bắt đầu
    - `step`: `{step, label, status: bat_dau | xong, …}` — mỗi bước của Agent
      (plan, prepare, digest, assign, ask, verify, [ask_again, verify_again], propose, finalize;
      `nap_mo_hinh` nếu máy chủ vừa khởi động)
    - `done`: `{run_id, findings, needs_review, with_proposal, errors, cost_usd, seconds}`
    - `error`: `{run_id, message}`

    Ngắt kết nối giữa chừng thì lần rà soát vẫn chạy tiếp; xem kết quả ở `GET /reviews/{run_id}`.
    Trên Swagger kết quả chỉ hiện khi đã xong; giao diện web đọc từng sự kiện.
    """
    yield ServerSentEvent(event="run", data={"run_id": started.run_id}, id="0")
    for number in itertools.count(1):
        item = started.events.get()
        if item is None:
            return
        event, data = item
        yield ServerSentEvent(event=event, data=data, id=str(number))


# --- Xem lại -------------------------------------------------------------------------


def _counts(db: Session, run_ids: list[int]) -> dict[tuple[int, str], int]:
    rows = db.exec(
        select(FindingRow.run_id, FindingRow.outcome, func.count())
        .where(col(FindingRow.run_id).in_(run_ids))
        .group_by(col(FindingRow.run_id), col(FindingRow.outcome))
    ).all()
    return {(run_id, outcome): count for run_id, outcome, count in rows}


def _summary(
    run: ReviewRun,
    contract_id: int,
    version_no: int,
    counts: dict[tuple[int, str], int],
    decided: dict[int, int],
) -> dict[str, Any]:
    assert run.id is not None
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
        "decided_count": decided.get(run.id, 0),
        "errors": list(run.errors),
    }


def _finding_out(row: FindingRow, decision: DecisionOut | None) -> FindingOut:
    proposal = (
        ProposalOut(
            kind=row.proposal_kind,
            before=row.proposal_before,
            after=row.proposal_after or "",
            note=row.proposal_note,
        )
        if row.proposal_kind
        else None
    )
    assert row.id is not None
    return FindingOut(
        id=row.id,
        position=row.position,
        item=row.item,
        article=row.article,
        outcome=row.outcome,
        method=row.method,
        severity=row.severity,
        explanation=row.explanation,
        quote=row.quote,
        legal_basis=list(row.legal_basis),
        fix=row.fix,
        proposal=proposal,
        decision=decision,
    )


def _expire_stale(db: Session) -> None:
    if runs.expire_stale_runs(db):
        db.commit()


@router.get("/contracts/{contract_id}/versions/{version_no}/reviews")
def list_reviews(
    contract_id: int, version_no: int, user: CurrentUserDep, db: DbDep
) -> list[ReviewSummary]:
    """Các lần rà soát của một phiên bản, mới nhất trước."""
    contract = load_contract(db, contract_id, user)
    version = load_version(db, contract, version_no)
    _expire_stale(db)
    rows = db.exec(
        select(ReviewRun)
        .options(*(defer(c) for c in (ReviewRun.profile, ReviewRun.articles, ReviewRun.digest)))  # type: ignore[arg-type]
        .where(ReviewRun.version_id == version.id)
        .order_by(col(ReviewRun.id).desc())
    ).all()
    run_ids = [run.id for run in rows if run.id is not None]
    counts, decided = _counts(db, run_ids), decisions.decided_counts(db, run_ids)
    assert contract.id is not None
    return [
        ReviewSummary(**_summary(run, contract.id, version.version_no, counts, decided))
        for run in rows
    ]


def _load_run(db: Session, run_id: int, user: CurrentUser) -> tuple[ReviewRun, Contract, int]:
    run = db.get(ReviewRun, run_id)
    if run is not None:
        version = db.get_one(ContractVersion, run.version_id)
        contract = db.get_one(Contract, version.contract_id)
        if can_see(user, contract):
            return run, contract, version.version_no
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có lần rà soát này")


@router.get("/reviews/{run_id}")
def get_review(run_id: int, user: CurrentUserDep, db: DbDep) -> ReviewDetail:
    """Kết quả một lần rà soát: hồ sơ Plan, tóm tắt, đề xuất (kèm đoạn sửa), lỗi, chi phí."""
    _load_run(db, run_id, user)  # kiểm quyền trước khi làm gì khác
    _expire_stale(db)
    run, contract, version_no = _load_run(db, run_id, user)
    findings = db.exec(
        select(FindingRow).where(FindingRow.run_id == run_id).order_by(col(FindingRow.position))
    ).all()
    current = decisions.latest_decisions(db, [row.id for row in findings if row.id is not None])
    names = user_names(db, {decision.decided_by for decision in current.values()})
    actions = Counter(decision.action for decision in current.values())
    decision_counts = {action: actions.get(action, 0) for action in DECISION_ACTIONS}
    decision_counts["chua_quyet_dinh"] = len(findings) - len(current)
    assert contract.id is not None
    return ReviewDetail(
        **_summary(
            run,
            contract.id,
            version_no,
            _counts(db, [run_id]),
            decisions.decided_counts(db, [run_id]),
        ),
        x_party_override=run.diagnostics.get("x_party_override"),
        profile=run.profile,
        articles=run.articles,
        digest=run.digest,
        usage=run.usage,
        decision_counts=decision_counts,
        findings=[
            _finding_out(
                row,
                decision_out(current[row.id], names) if row.id in current else None,
            )
            for row in findings
        ],
    )
