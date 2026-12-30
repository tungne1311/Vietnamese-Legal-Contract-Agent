"""Một lần rà soát lưu trong cơ sở dữ liệu (việc 2.4) — docs/review-api.md.

Không phụ thuộc FastAPI: tạo lần rà soát, chạy đồ thị LangGraph, báo tiến độ từng bước qua callback,
lưu kết quả (đề xuất kèm đoạn sửa, hồ sơ Plan, tóm tắt, lỗi, token, chi phí). Phiên bản mới của hợp
đồng dùng lại kết quả của lần rà soát bản trước cho phần không đổi, kèm quyết định của luật sư
(việc 5.2, review/incremental.py — docs/rereview.md).

Không ghi nội dung hợp đồng vào log hay audit_log.
"""

import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Engine, func, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import AuditLog, Contract, ContractVersion, Decision, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review.agent import AgentReview, Digest, RuleCheck
from legal_agent.review.approvals import latest_version, lock_contract, locked_note
from legal_agent.review.decisions import latest_decisions
from legal_agent.review.incremental import PreviousReview
from legal_agent.review.models import (
    ArticleTypes,
    ContractProfile,
    Finding,
    Proposal,
    ReviewResult,
    is_illegal,
)
from legal_agent.review.service import ReviewToolkit

logger = logging.getLogger(__name__)

# Nhịp tim (việc 7.3): lần đang chạy cập nhật `heartbeat_at` mỗi HEARTBEAT và mỗi khi sang bước
# mới. Quá STALE_RUN không có nhịp tim là máy chủ đã tắt giữa chừng. Hợp đồng dài rà soát lâu bao
# nhiêu cũng được, miễn còn nhịp tim — nhưng không quá MAX_RUN (timeout tối đa của Cloud Run):
# quá nữa là treo (vd lần gọi API không trả lời).
HEARTBEAT = timedelta(minutes=1)
STALE_RUN = timedelta(minutes=5)
MAX_RUN = timedelta(minutes=60)
STALE_MESSAGE = "Bị dừng giữa chừng (máy chủ khởi động lại hoặc chạy quá 60 phút) — hãy rà soát lại"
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
    "explore": "Tìm rủi ro ngoài checklist và tra luật",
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
    "explore",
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
    preamble: int = 0  # số đề xuất cho phần căn cứ, cũng tìm ở bước này (việc 5.4)


class ReuseInfo(_Event):
    """Dùng lại kết quả của lần rà soát bản trước cho phần không đổi (việc 5.2) — chỉ số."""

    base_version_no: int  # phiên bản có lần rà soát được dùng lại
    parts_reused: int  # số phần (thông tin các bên, Điều, phụ lục) không hỏi lại
    parts_total: int
    questions_skipped: int  # số câu hỏi checklist không phải hỏi lại
    message: str | None  # rà soát toàn bộ: vì sao (vd "Bản mới bỏ Điều 14 …")


class StepEvent(_Event):
    """Một bước của Agent bắt đầu hoặc xong."""

    type: Literal["step"] = "step"
    step: Step
    label: str  # tên tiếng Việt để hiển thị
    status: Literal["bat_dau", "xong"]
    plan: PlanSummary | None = None  # chỉ khi bước plan xong
    findings_so_far: int | None = None  # chỉ khi bước verify / verify_again / explore xong
    reuse: ReuseInfo | None = None  # chỉ khi bước assign xong và có lần rà soát bản trước


class DoneEvent(_Event):
    """Lần rà soát xong, kết quả đã lưu — xem chi tiết ở GET /reviews/{run_id}."""

    type: Literal["done"] = "done"
    run_id: int
    findings: int  # số rủi ro
    illegal: int  # trong đó: số cảnh báo trái luật (việc 5.3)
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
    """Chuyển các lần "đang chạy" đã chết sang lỗi, ghi nhật ký (người làm: hệ thống) — chưa
    commit. Chết: quá STALE_RUN không có nhịp tim, hoặc đã chạy quá MAX_RUN. Trả về số lần bị
    chuyển."""
    now = now or _now()
    expired = session.exec(
        update(ReviewRun)
        .where(
            col(ReviewRun.status) == "dang_chay",
            (col(ReviewRun.heartbeat_at) < now - STALE_RUN)
            | (col(ReviewRun.started_at) < now - MAX_RUN),
        )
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
    item_notes: Mapping[str, int] | None = None,
) -> ReviewRun:
    """Tạo lần rà soát ở trạng thái đang chạy (đã commit).

    item_notes: mã ghi chú áp dụng (việc 6.2) mà lần này dùng, theo mã item — lưu lại để so tỷ
    lệ chấp nhận trước / sau khi có ghi chú (review/item_notes.py).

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
    diagnostics: dict[str, Any] = {"x_party_override": x_party} if x_party else {}
    if item_notes:
        diagnostics["item_notes"] = dict(sorted(item_notes.items()))
    run = ReviewRun(
        version_id=version.id,
        started_by=user_id,
        llm_model=llm_model,
        llm_effort=llm_effort,
        diagnostics=diagnostics,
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


# --- Lần rà soát bản trước (việc 5.2) --------------------------------------------------------


def reviewed_runs(session: Session, version_ids: list[int]) -> dict[int, int]:
    """Lần rà soát xong (có LLM) mới nhất của từng phiên bản: version_id → run_id."""
    if not version_ids:
        return {}
    rows = session.exec(
        select(ReviewRun.version_id, func.max(ReviewRun.id))
        .where(
            col(ReviewRun.version_id).in_(version_ids),
            ReviewRun.status == "xong",
            col(ReviewRun.llm_model).is_not(None),
        )
        .group_by(col(ReviewRun.version_id))
    ).all()
    return {version_id: run_id for version_id, run_id in rows}


def base_version(
    version: ContractVersion, versions: dict[int, ContractVersion], reviewed: dict[int, int]
) -> ContractVersion | None:
    """Bản trước gần nhất có lần rà soát xong, đi ngược theo bản mà `version` sửa từ đó. Bản đã
    duyệt (`ap_dung`) không rà soát: đi tiếp tới bản được trình. `versions`: mọi phiên bản của hợp
    đồng theo id; `reviewed`: kết quả của reviewed_runs.

    None khi chính `version` đã có lần rà soát xong: rà soát lại một bản là rà soát toàn bộ (dùng
    lại bản trước nữa sẽ bỏ qua các quyết định vừa ghi trên bản này)."""
    if version.id in reviewed:
        return None
    seen: set[int] = set()
    current = versions.get(version.parent_version_id or 0)
    while current is not None and current.id is not None and current.id not in seen:
        seen.add(current.id)
        if current.origin != "ap_dung" and current.id in reviewed:
            return current
        current = versions.get(current.parent_version_id or 0)
    return None


def _finding(row: FindingRow) -> Finding:
    return Finding(
        item=row.item,
        article=row.article,
        outcome=row.outcome,  # type: ignore[arg-type]
        explanation=row.explanation,
        method=row.method,  # type: ignore[arg-type]
        severity=row.severity,
        risk_kind=row.risk_kind,
        quote=row.quote,
        legal_basis=list(row.legal_basis),
        fix=row.fix,
        proposal=(
            Proposal(
                kind=row.proposal_kind,  # type: ignore[arg-type]
                before=row.proposal_before,
                after=row.proposal_after or "",
                note=row.proposal_note or "",
            )
            if row.proposal_kind
            else None
        ),
    )


def previous_review(session: Session, version: ContractVersion) -> PreviousReview | None:
    """Lần rà soát của bản trước để dùng lại cho phần không đổi; None: không có (bản đầu tiên, bản
    trước chưa rà soát xong, hoặc lần đó thiếu dữ liệu cần thiết)."""
    versions = {
        v.id: v
        for v in session.exec(
            select(ContractVersion).where(ContractVersion.contract_id == version.contract_id)
        ).all()
        if v.id is not None
    }
    reviewed = reviewed_runs(session, list(versions))
    base = base_version(version, versions, reviewed)
    if base is None or base.id is None or base.parsed is None:
        return None
    run = session.get_one(ReviewRun, reviewed[base.id])
    if run.id is None or run.profile is None or run.articles is None:
        return None
    contract = ParsedContract.model_validate(base.parsed)
    if override := run.diagnostics.get("x_party_override"):
        contract = contract.with_x_party(override)
    rows = session.exec(
        select(FindingRow).where(FindingRow.run_id == run.id).order_by(col(FindingRow.position))
    ).all()
    try:
        checks = [RuleCheck.model_validate(c) for c in run.diagnostics.get("rule_checks", [])]
    except ValidationError:
        checks = []  # chỉ để xem lại lỗi; dạng cũ thì bỏ
    return PreviousReview(
        run_id=run.id,
        version_no=base.version_no,
        contract=contract,
        profile=ContractProfile.model_validate(run.profile),
        articles=[ArticleTypes.model_validate(a) for a in run.articles],
        findings=[(row.id, _finding(row)) for row in rows if row.id is not None],
        digest=Digest.model_validate(run.digest) if run.digest else None,
        rule_checks=checks,
        fingerprint=run.diagnostics.get("fingerprint"),
    )


def _carry_decisions(session: Session, rows: list[FindingRow]) -> int:
    """Đề xuất chép từ lần rà soát trước: chép luôn quyết định hiện hành của đề xuất cũ thành một
    dòng mới (người quyết định, lúc quyết định giữ như cũ; trỏ về dòng gốc). Trả về số dòng."""
    sources = {row.carried_from_id: row for row in rows if row.carried_from_id is not None}
    current = latest_decisions(session, [i for i in sources if i is not None])
    for source_id, decision in current.items():
        target = sources[source_id]
        assert target.id is not None
        session.add(
            Decision(
                finding_id=target.id,
                decided_by=decision.decided_by,
                action=decision.action,
                reason=decision.reason,
                edited_text=decision.edited_text,
                created_at=decision.created_at,
                carried_from_id=decision.id,
            )
        )
    return len(current)


def set_step(engine: Engine, run_id: int, step: str) -> None:
    with Session(engine) as session:
        session.exec(
            update(ReviewRun)
            .where(col(ReviewRun.id) == run_id, col(ReviewRun.status) == "dang_chay")
            .values(current_step=step, heartbeat_at=_now())
        )
        session.commit()


def beat(engine: Engine, run_id: int) -> None:
    """Một nhịp tim: lần rà soát còn đang chạy."""
    with Session(engine) as session:
        session.exec(
            update(ReviewRun)
            .where(col(ReviewRun.id) == run_id, col(ReviewRun.status) == "dang_chay")
            .values(heartbeat_at=_now())
        )
        session.commit()


class Heartbeat:
    """Luồng nền gửi nhịp tim mỗi HEARTBEAT trong lúc đồ thị chạy (một bước có thể dài hàng phút:
    bước plan nhúng từng đoạn, bước hỏi chờ nhiều lần gọi LLM)."""

    def __init__(self, engine: Engine, run_id: int, every: timedelta = HEARTBEAT) -> None:
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, args=(engine, run_id, every.total_seconds()), daemon=True
        )

    def _run(self, engine: Engine, run_id: int, seconds: float) -> None:
        while not self._stop.wait(seconds):
            try:
                beat(engine, run_id)
            except Exception as exc:  # mất kết nối cơ sở dữ liệu một lúc: nhịp sau thử lại
                logger.warning("Nhịp tim lần rà soát %s lỗi: %s", run_id, type(exc).__name__)

    def __enter__(self) -> "Heartbeat":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)


class RunExpired(Exception):
    """Lần rà soát đã bị coi là chết (expire_stale_runs) trước khi kịp lưu kết quả."""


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
        illegal=sum(map(is_illegal, result.findings)),
        needs_review=len(result.findings) - findings,
        with_proposal=sum(f.proposal is not None for f in result.findings),
        errors=len(result.errors),
        cost_usd=cost,
        seconds=round(seconds, 1),
    )
    with Session(engine) as session:
        # khóa dòng: không chen được với expire_stale_runs; đã bị chuyển sang lỗi thì không lưu đè
        run = session.get_one(ReviewRun, run_id, with_for_update=True)
        if run.status != "dang_chay":
            raise RunExpired(run_id)
        rows: list[FindingRow] = []
        for position, finding in enumerate(result.findings):
            proposal = finding.proposal
            rows.append(
                FindingRow(
                    run_id=run_id,
                    position=position,
                    item=finding.item,
                    article=finding.article,
                    outcome=finding.outcome,
                    method=finding.method,
                    severity=finding.severity,
                    risk_kind=finding.risk_kind,
                    explanation=finding.explanation,
                    quote=finding.quote,
                    legal_basis=list(finding.legal_basis),
                    fix=finding.fix,
                    proposal_kind=proposal.kind if proposal else None,
                    proposal_before=proposal.before if proposal else None,
                    proposal_after=proposal.after if proposal else None,
                    proposal_note=(proposal.note or None) if proposal else None,
                    carried_from_id=finding.carried_from,
                )
            )
        session.add_all(rows)
        session.flush()  # cần mã đề xuất mới để chép quyết định
        kept = _carry_decisions(session, rows)
        reuse = dict(result.reuse) if result.reuse else None
        reused = reuse is not None and reuse["full_reason"] is None
        if reuse is not None:
            reuse["decisions_carried"] = kept
        run.base_run_id = reuse["base_run_id"] if reuse is not None and reused else None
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
            # văn bản viện dẫn ở phần căn cứ và tình trạng hiệu lực (review/legal_bases.py, 5.4)
            "legal_bases": [b.model_dump(mode="json") for b in base.legal_bases],
            # checklist + câu lệnh + mô hình: lần rà soát sau chỉ dùng lại kết quả khi khớp (5.2)
            "fingerprint": result.fingerprint,
            **({"reuse": reuse} if reuse is not None else {}),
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
            **({"trai_luat": summary.illegal} if summary.illegal else {}),
            chi_phi_usd=cost,
            # chỉ số câu, không ghi nội dung hợp đồng vào nhật ký
            **({"cau_nghi_cai_lenh": len(result.suspicious)} if result.suspicious else {}),
            **_reuse_audit(reuse),
        )
        session.commit()
    return summary


def _reuse_audit(reuse: dict[str, Any] | None) -> dict[str, Any]:
    if reuse is None:
        return {}
    if reuse["full_reason"] is not None:
        return {"toan_bo_so_voi_phien_ban": reuse["base_version_no"], "ly_do": reuse["full_reason"]}
    return {
        "dung_lai_tu_phien_ban": reuse["base_version_no"],
        "phan_dung_lai": reuse["parts_reused"],
        "so_phan": reuse["parts_total"],
        "giu_quyet_dinh": reuse["decisions_carried"],
    }


def _step_details(step: str, update: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    """Vài con số cho giao diện khi một bước xong — không có nội dung hợp đồng."""
    if step == "assign" and (reuse := state.get("reuse")) is not None:
        info = ReuseInfo(
            base_version_no=reuse.base_version_no,
            parts_reused=len(reuse.parts) if reuse.active else 0,
            parts_total=reuse.parts_total,
            questions_skipped=update.get("questions_skipped", 0),
            message=reuse.message(),
        )
        return {"reuse": info}
    if step == "plan" and "base" in update:
        base: ReviewResult = update["base"]
        plan = PlanSummary(
            contract_type=base.profile.contract_type,
            x_role=base.profile.x_role,
            condition=base.profile.condition,
            articles=len(base.articles),
            missing=sum(f.method == "missing" for f in base.findings),
            preamble=sum(f.method == "can_cu" for f in base.findings),
        )
        return {"plan": plan}
    if step in ("verify", "verify_again", "explore") and "findings" in update:
        return {"findings_so_far": len(update["findings"])}
    return {}


def execute_run(
    engine: Engine,
    run_id: int,
    contract: ParsedContract,
    toolkit: ReviewToolkit,
    llm: StructuredLlm,
    emit: Emit,
    previous: PreviousReview | None = None,
    preferred: Sequence[TemplateClause] = (),
    notes: Mapping[str, str] | None = None,
) -> None:
    """Chạy đồ thị, báo từng bước, lưu kết quả. Không ném lỗi: lỗi → lần rà soát "loi" + sự kiện
    "error". previous: lần rà soát bản trước — phần không đổi dùng lại kết quả (việc 5.2).
    preferred: điều khoản ưa dùng đã duyệt (việc 6.1) cho bước đề xuất sửa. notes: ghi chú áp
    dụng theo mã item (việc 6.2), đi kèm câu hỏi của item."""
    inputs: dict[str, Any] = {"contract": contract}
    if previous is not None:
        inputs["previous"] = previous
    started = time.monotonic()
    try:
        graph = toolkit.build_graph(llm, preferred, notes)
        state: dict[str, Any] = {}
        with Heartbeat(engine, run_id):
            for task in graph.stream(inputs, stream_mode="tasks"):
                step = task["name"]
                if "result" not in task:  # bước bắt đầu
                    set_step(engine, run_id, step)
                    emit(step_event(step, "bat_dau"))
                    continue
                update_ = task["result"] or {}
                state.update(update_)
                emit(step_event(step, "xong", **_step_details(step, update_, state)))
        summary = save_result(
            engine, run_id, state["base"], state["result"], time.monotonic() - started
        )
    except RunExpired:
        logger.warning("Rà soát %s xong khi đã bị coi là dừng giữa chừng: không lưu", run_id)
        emit(ErrorEvent(run_id=run_id, message=STALE_MESSAGE))
        return
    except Exception as exc:
        # Chỉ log loại lỗi: thông điệp lỗi có thể chứa nội dung hợp đồng (vd lỗi kiểm tra dữ liệu)
        logger.warning("Rà soát %s lỗi: %s", run_id, type(exc).__name__)
        mark_failed(engine, run_id)
        emit(ErrorEvent(run_id=run_id, message=FAILED_MESSAGE))
        return
    emit(summary)
