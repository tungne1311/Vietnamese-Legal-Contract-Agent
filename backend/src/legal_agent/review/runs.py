"""Một lần rà soát lưu trong cơ sở dữ liệu (việc 2.4) — docs/review-api.md.

Không phụ thuộc FastAPI: tạo lần rà soát, chạy đồ thị LangGraph, báo tiến độ từng bước qua callback,
lưu kết quả (đề xuất kèm đoạn sửa, hồ sơ Plan, tóm tắt, lỗi, token, chi phí).

Không ghi nội dung hợp đồng vào log hay audit_log.
"""

import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine, func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col

from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import AuditLog, Contract, ContractVersion, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.llm import StructuredLlm
from legal_agent.review.agent import AgentReview
from legal_agent.review.approvals import latest_version, lock_contract, locked_note
from legal_agent.review.models import ReviewResult
from legal_agent.review.service import ReviewToolkit

logger = logging.getLogger(__name__)

# Lần rà soát "đang chạy" lâu hơn timeout của Cloud Run là đã chết (máy chủ tắt giữa chừng)
STALE_RUN = timedelta(minutes=15)
STALE_MESSAGE = "Bị dừng giữa chừng (máy chủ khởi động lại hoặc chạy quá 15 phút) — hãy rà soát lại"
FAILED_MESSAGE = "Lần rà soát bị lỗi — hãy thử lại; lỗi lặp lại thì báo quản trị"

# Tên hiển thị của từng bước (nút của đồ thị trong review/graph.py)
STEP_LABELS = {
    "nap_mo_hinh": "Nạp mô hình (máy chủ vừa khởi động)",
    "plan": "Xác định loại hợp đồng, vai trò của X, loại điều khoản từng Điều",
    "prepare": "Ẩn danh hóa tên, mã số trước khi gửi cho LLM",
    "digest": "Tóm tắt hợp đồng",
    "assign": "Chọn câu hỏi checklist cho từng Điều",
    "ask": "Hỏi LLM theo từng Điều",
    "verify": "Kiểm tra trích dẫn nguyên văn, so ngưỡng",
    "ask_again": "Hỏi lại các câu bị sót hoặc trích sai",
    "verify_again": "Kiểm tra lần hỏi lại",
    "propose": "Viết đoạn sửa đề xuất",
    "finalize": "Sắp xếp đề xuất theo mức độ",
}

Step = Literal[
    "nap_mo_hinh",
    "plan",
    "prepare",
    "digest",
    "assign",
    "ask",
    "verify",
    "ask_again",
    "verify_again",
    "propose",
    "finalize",
]
assert set(get_args(Step)) == set(STEP_LABELS)


# --- Sự kiện gửi về trình duyệt (SSE) ----------------------------------------------------
# Mỗi sự kiện là một dòng `data: {json}`; trường `type` cho biết loại. OpenAPI mô tả đủ các loại
# (oneOf + discriminator) → giao diện có kiểu TypeScript sinh tự động (việc 2.8).


class _Event(BaseModel):
    # Trường có giá trị mặc định (vd `type`) luôn có mặt khi gửi đi → ghi là bắt buộc trong
    # OpenAPI, để TypeScript phân biệt được loại sự kiện theo `type`
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class RunEvent(_Event):
    """Gửi ngay khi lần rà soát bắt đầu."""

    type: Literal["run"] = "run"
    run_id: int


class PlanSummary(_Event):
    """Kết quả bước plan — không có nội dung hợp đồng."""

    contract_type: str | None  # mua_ban_hang_hoa | dich_vu | lao_dong; None: chưa nhận ra
    x_role: str | None  # ben_mua | ben_ban | nsdld
    condition: Literal["thuong_mai", "dan_su"] | None
    articles: int  # số Điều
    missing: int  # số rủi ro kiểu "thiếu" tìm được ngay ở bước này


class StepEvent(_Event):
    """Một bước của Agent bắt đầu hoặc xong."""

    type: Literal["step"] = "step"
    step: Step
    label: str  # tên tiếng Việt để hiển thị
    status: Literal["bat_dau", "xong"]
    plan: PlanSummary | None = None  # chỉ khi bước plan xong
    findings_so_far: int | None = None  # chỉ khi bước verify / verify_again xong


class DoneEvent(_Event):
    """Lần rà soát xong, kết quả đã lưu — xem chi tiết ở GET /reviews/{run_id}."""

    type: Literal["done"] = "done"
    run_id: int
    findings: int  # số rủi ro
    needs_review: int  # số chỗ cần xem xét
    with_proposal: int  # số đề xuất có đoạn sửa riêng
    errors: int  # số lỗi (lần gọi LLM lỗi, câu không được trả lời)
    cost_usd: float | None
    seconds: float


class ErrorEvent(_Event):
    """Lần rà soát lỗi, không có kết quả."""

    type: Literal["error"] = "error"
    run_id: int
    message: str


AnyReviewEvent = RunEvent | StepEvent | DoneEvent | ErrorEvent
ReviewEvent = Annotated[AnyReviewEvent, Field(discriminator="type")]
Emit = Callable[[AnyReviewEvent], None]


def step_event(step: Step, status: Literal["bat_dau", "xong"], **details: Any) -> StepEvent:
    return StepEvent(step=step, label=STEP_LABELS[step], status=status, **details)


class RunAlreadyActive(Exception):
    """Phiên bản này đang được rà soát (index uq_review_runs_running_version)."""


class ContractLocked(Exception):
    """Hợp đồng đã trình / đã duyệt (review/approvals.py), hoặc đã có phiên bản mới hơn (việc 5.1)
    — không rà soát lại được."""


def _now() -> datetime:
    return datetime.now(UTC)


def _audit(session: Session, actor_id: int | None, action: str, contract_id: int, **details: Any):
    session.add(
        AuditLog(
            actor_id=actor_id,
            action=action,
            entity_type="contract",
            entity_id=contract_id,
            details=details,
        )
    )


def expire_stale_runs(session: Session, *, now: datetime | None = None) -> int:
    """Chuyển các lần "đang chạy" quá 15 phút sang lỗi, ghi nhật ký (người làm: hệ thống) — chưa
    commit. Trả về số lần bị chuyển."""
    now = now or _now()
    expired = session.exec(
        update(ReviewRun)
        .where(col(ReviewRun.status) == "dang_chay", col(ReviewRun.started_at) < now - STALE_RUN)
        .values(
            status="loi",
            finished_at=now,
            current_step=None,
            errors=func.array_append(col(ReviewRun.errors), STALE_MESSAGE),
        )
        .returning(col(ReviewRun.id), col(ReviewRun.version_id))
    ).all()
    for run_id, version_id in expired:
        contract_id = session.get_one(ContractVersion, version_id).contract_id
        _audit(session, None, "ra_soat_loi", contract_id, run_id=run_id, ly_do="qua_han")
    return len(expired)


def start_run(
    session: Session,
    contract: Contract,
    version: ContractVersion,
    user_id: int,
    *,
    llm_model: str | None,
    llm_effort: str | None,
    x_party: str | None = None,
) -> ReviewRun:
    """Tạo lần rà soát ở trạng thái đang chạy (đã commit).

    Phiên bản đang có lần khác chạy → RunAlreadyActive; hợp đồng đã trình / đã duyệt, hoặc phiên
    bản không còn là bản mới nhất → ContractLocked (kiểm tra trong khi khóa dòng hợp đồng, nên
    không chen được với lúc trình hay lúc tải phiên bản mới).
    """
    expire_stale_runs(session)
    session.commit()
    assert version.id is not None and contract.id is not None
    lock_contract(session, contract)
    if (note := locked_note(contract)) is not None:
        session.rollback()
        raise ContractLocked(note)
    newest = latest_version(session, contract.id).version_no
    if version.version_no != newest:
        session.rollback()
        raise ContractLocked(f"Đã có phiên bản mới hơn (phiên bản {newest})")
    run = ReviewRun(
        version_id=version.id,
        started_by=user_id,
        llm_model=llm_model,
        llm_effort=llm_effort,
        diagnostics={"x_party_override": x_party} if x_party else {},
    )
    session.add(run)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        if "uq_review_runs_running_version" in str(exc.orig):
            raise RunAlreadyActive from None
        raise
    assert run.id is not None
    contract.updated_at = _now()
    session.add(contract)
    details: dict[str, Any] = {"version_no": version.version_no, "run_id": run.id}
    if x_party:
        details["x_la_ben"] = x_party  # người dùng chỉ định X là Bên nào
    _audit(session, user_id, "ra_soat", contract.id, **details)
    session.commit()
    session.refresh(run)
    return run


def _contract_id(session: Session, run: ReviewRun) -> int:
    version = session.get_one(ContractVersion, run.version_id)
    return version.contract_id


def set_step(engine: Engine, run_id: int, step: str) -> None:
    with Session(engine) as session:
        session.exec(
            update(ReviewRun)
            .where(col(ReviewRun.id) == run_id, col(ReviewRun.status) == "dang_chay")
            .values(current_step=step)
        )
        session.commit()


def mark_failed(engine: Engine, run_id: int, message: str = FAILED_MESSAGE) -> None:
    with Session(engine) as session:
        run = session.get_one(ReviewRun, run_id)
        if run.status != "dang_chay":
            return
        run.status = "loi"
        run.finished_at = _now()
        run.current_step = None
        run.errors = [*run.errors, message]
        session.add(run)
        _audit(session, run.started_by, "ra_soat_loi", _contract_id(session, run), run_id=run_id)
        session.commit()


def save_result(
    engine: Engine, run_id: int, base: ReviewResult, result: AgentReview, seconds: float
) -> DoneEvent:
    """Lưu đề xuất + hồ sơ của lần rà soát (một giao dịch). Trả về sự kiện "done"."""
    usage = dict(result.usage)
    cost = usage.pop("cost_usd", None)
    findings = sum(f.outcome == "finding" for f in result.findings)
    summary = DoneEvent(
        run_id=run_id,
        findings=findings,
        needs_review=len(result.findings) - findings,
        with_proposal=sum(f.proposal is not None for f in result.findings),
        errors=len(result.errors),
        cost_usd=cost,
        seconds=round(seconds, 1),
    )
    with Session(engine) as session:
        run = session.get_one(ReviewRun, run_id)
        for position, finding in enumerate(result.findings):
            proposal = finding.proposal
            session.add(
                FindingRow(
                    run_id=run_id,
                    position=position,
                    item=finding.item,
                    article=finding.article,
                    outcome=finding.outcome,
                    method=finding.method,
                    severity=finding.severity,
                    explanation=finding.explanation,
                    quote=finding.quote,
                    legal_basis=list(finding.legal_basis),
                    fix=finding.fix,
                    proposal_kind=proposal.kind if proposal else None,
                    proposal_before=proposal.before if proposal else None,
                    proposal_after=proposal.after if proposal else None,
                    proposal_note=(proposal.note or None) if proposal else None,
                )
            )
        run.status = "xong"
        run.finished_at = _now()
        run.current_step = None
        run.profile = base.profile.model_dump(mode="json")
        run.articles = [article.model_dump(mode="json") for article in base.articles]
        run.digest = result.digest.model_dump(mode="json")
        run.errors = list(result.errors)
        run.diagnostics = {
            **run.diagnostics,
            "present_types": list(base.present_types),
            "rejected": [r.model_dump(mode="json") for r in result.rejected],
            "proposals_rejected": [r.model_dump(mode="json") for r in result.proposals_rejected],
            "retried": list(result.retried),
            # giá trị LLM trích cho item `rule`, kể cả khi đạt — xem lại vì sao một rủi ro bị sót
            "rule_checks": [c.model_dump(mode="json") for c in result.rule_checks],
            "seconds": summary.seconds,
            # câu giống lệnh cho công cụ AI (review/injection.py) — màn rà soát cảnh báo luật sư
            "suspicious": [s.model_dump(mode="json") for s in result.suspicious],
        }
        run.usage = usage
        run.cost_usd = Decimal(str(cost)) if cost is not None else None
        session.add(run)
        _audit(
            session,
            run.started_by,
            "ra_soat_xong",
            _contract_id(session, run),
            run_id=run_id,
            de_xuat=summary.findings,
            can_xem_xet=summary.needs_review,
            chi_phi_usd=cost,
            # chỉ số câu, không ghi nội dung hợp đồng vào nhật ký
            **({"cau_nghi_cai_lenh": len(result.suspicious)} if result.suspicious else {}),
        )
        session.commit()
    return summary


def _step_details(step: str, update: dict[str, Any]) -> dict[str, Any]:
    """Vài con số cho giao diện khi một bước xong — không có nội dung hợp đồng."""
    if step == "plan" and "base" in update:
        base: ReviewResult = update["base"]
        plan = PlanSummary(
            contract_type=base.profile.contract_type,
            x_role=base.profile.x_role,
            condition=base.profile.condition,
            articles=len(base.articles),
            missing=len(base.findings),
        )
        return {"plan": plan}
    if step in ("verify", "verify_again") and "findings" in update:
        return {"findings_so_far": len(update["findings"])}
    return {}


def execute_run(
    engine: Engine,
    run_id: int,
    contract: ParsedContract,
    toolkit: ReviewToolkit,
    llm: StructuredLlm,
    emit: Emit,
) -> None:
    """Chạy đồ thị, báo từng bước, lưu kết quả. Không ném lỗi: lỗi → lần rà soát "loi" + sự kiện
    "error"."""
    started = time.monotonic()
    try:
        graph = toolkit.build_graph(llm)
        state: dict[str, Any] = {}
        for task in graph.stream({"contract": contract}, stream_mode="tasks"):
            step = task["name"]
            if "result" not in task:  # bước bắt đầu
                set_step(engine, run_id, step)
                emit(step_event(step, "bat_dau"))
                continue
            update_ = task["result"] or {}
            state.update(update_)
            emit(step_event(step, "xong", **_step_details(step, update_)))
        summary = save_result(
            engine, run_id, state["base"], state["result"], time.monotonic() - started
        )
    except Exception as exc:
        # Chỉ log loại lỗi: thông điệp lỗi có thể chứa nội dung hợp đồng (vd lỗi kiểm tra dữ liệu)
        logger.warning("Rà soát %s lỗi: %s", run_id, type(exc).__name__)
        mark_failed(engine, run_id)
        emit(ErrorEvent(run_id=run_id, message=FAILED_MESSAGE))
        return
    emit(summary)
