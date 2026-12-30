"""Rà soát hợp đồng qua API (việc 2.4) — docs/review-api.md.

`POST …/reviews` chạy đồ thị LangGraph và đẩy tiến độ từng bước về trình duyệt bằng Server-Sent
Events NGAY TRONG request đó (Cloud Run chỉ cấp CPU khi đang xử lý request). Việc rà soát chạy ở
một luồng riêng: trình duyệt ngắt kết nối giữa chừng thì lần rà soát vẫn chạy nốt và lưu kết quả;
xem lại bằng `GET /reviews/{id}`.
"""

import logging
import queue
import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, HTTPException, Request, status
from fastapi.sse import EventSourceResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from legal_agent.api.contracts import can_see, load_contract, load_version
from legal_agent.api.decisions import DecisionOut, decision_out, user_names
from legal_agent.api.deps import CurrentUser, CurrentUserDep, DbDep, SettingsDep, limit
from legal_agent.api.review_summary import (
    ReviewSummary,
    expire_stale,
    finding_counts,
    runs_of_version,
    summarize_runs,
    summary_fields,
)
from legal_agent.api.warmup import NotReady, Warmup
from legal_agent.config import Settings
from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import (
    CheckMethod,
    Contract,
    ContractVersion,
    Outcome,
    ProposalKind,
    ReviewRun,
    RiskKind,
    Severity,
)
from legal_agent.db.models import Finding as FindingRow
from legal_agent.knowledge import KnowledgeBase, load_knowledge
from legal_agent.knowledge.models import ChecklistItem, LegalSource, RuleGroup
from legal_agent.legal_corpus.citations import CitationError, LegalCorpus, LegalRef
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review import approvals, decisions, item_notes, library, runs
from legal_agent.review.incremental import PreviousReview
from legal_agent.review.models import BasisStatus
from legal_agent.review.rules import readable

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
    scope: Literal["thay_doi", "toan_bo"] = Field(
        default="thay_doi",
        description=(
            "thay_doi: phần không đổi so với bản trước đã rà soát thì dùng lại kết quả và quyết "
            "định của lần đó, chỉ hỏi lại phần sửa / thêm (việc 5.2); toan_bo: rà soát cả hợp đồng"
        ),
    )


class ProposalOut(BaseModel):
    kind: ProposalKind  # thay: thay câu đang có | chen: chèn điều khoản còn thiếu
    before: str | None  # thay: nguyên văn trong hợp đồng; chen: null
    after: str
    note: str | None


class CitationOut(BaseModel):
    """Một căn cứ pháp lý kèm nguyên văn từ kho luật (data/processed/legal)."""

    ref: str  # "BLLD2019#D21.1"
    label: str  # "khoản 1 Điều 21"
    document: str | None  # "Bộ luật Lao động"; None: mã văn bản lạ
    document_number: str | None  # "45/2019/QH14"
    text: str | None  # nguyên văn; None: kho luật chưa có (chưa crawl) hoặc chưa xác định Điều


class CarriedFrom(BaseModel):
    """Đề xuất chép từ lần rà soát bản trước, vì phần đó không đổi (việc 5.2)."""

    finding_id: int
    version_no: int  # phiên bản của lần rà soát đó
    article: str | None  # số Điều ở bản đó (khác rticle khi Điều đã đổi số)


class FindingOut(BaseModel):
    id: int
    position: int
    item: str  # mã item checklist
    question: str | None  # câu hỏi kiểm tra của item; None: item không còn trong checklist
    clause_type: str | None  # loại điều khoản, vd "phat_vi_pham"
    clause_type_label: str | None  # "Phạt vi phạm"
    # số Điều; "PL1": Phụ lục 1; "CC": phần căn cứ (việc 5.4); null: thiếu điều khoản / cả hợp đồng
    article: str | None
    outcome: Outcome  # finding (rủi ro) | needs_review (cần xem xét)
    # missing (thiếu) | rule (so ngưỡng) | llm (đọc hiểu) | can_cu (văn bản ở phần căn cứ) |
    # ngoai_checklist (rủi ro checklist chưa hỏi, Agent tự nêu rồi tra luật — việc 5.5)
    method: CheckMethod
    severity: Severity | None
    # loại rủi ro của item; trai_luat: cảnh báo trái luật (việc 5.3) — "cần xem xét" của item đó
    # là "có thể trái luật". None: đề xuất cũ của item không còn trong checklist
    risk_kind: RiskKind | None
    explanation: str
    quote: str | None  # nguyên văn trong hợp đồng, đã kiểm tra
    legal_basis: list[str]  # "LTM2005#D301"
    citations: list[CitationOut]  # cùng thứ tự legal_basis, kèm nguyên văn
    fix: str | None  # hướng sửa chung của checklist
    proposal: ProposalOut | None  # đoạn sửa riêng cho hợp đồng này
    decision: DecisionOut | None  # quyết định hiện hành của luật sư; null: chưa quyết định
    carried_from: CarriedFrom | None  # chép từ lần rà soát bản trước; null: tìm ở lần này


class SuspiciousLine(BaseModel):
    """Câu trong hợp đồng giống lệnh cho công cụ AI (prompt injection, việc 4.6)."""

    article: str | None  # số Điều, "PL1"; null: phần khác (tên hợp đồng, các bên, ký tên…)
    where: str  # "Điều 17", "Phụ lục 1", "Thông tin các bên"
    text: str  # nguyên văn, tối đa 300 ký tự
    reason: str  # "bảo bỏ qua hướng dẫn", "giả làm cấu trúc của hệ thống"…


class LegalBasisOut(BaseModel):
    """Một văn bản pháp luật viện dẫn ở phần "Căn cứ" và tình trạng hiệu lực (việc 5.4)."""

    text: str  # như hợp đồng ghi, vd "Bộ luật Dân sự số 33/2005/QH11"
    # con_hieu_luc | het_hieu_luc_mot_phan | het_hieu_luc | sai_so_hieu (số hiệu của văn bản
    # khác tên) | chua_co (văn bản nhà nước chưa có trong danh mục) | khong_ro (không ghi số, năm)
    status: BasisStatus
    code: str | None  # mã trong data/knowledge/cited_laws.yaml
    label: str | None  # tên chuẩn, vd "Bộ luật Dân sự số 33/2005/QH11"
    replaced_by: str | None  # văn bản đang áp dụng thay nó (khi hết hiệu lực)


class ReviewDetail(ReviewSummary):
    x_party_override: str | None
    profile: dict[str, Any] | None  # loại hợp đồng, vai trò của X, thương mại / dân sự + lý do
    articles: list[Any] | None  # loại điều khoản của từng Điều
    digest: dict[str, Any] | None  # tóm tắt + dữ kiện chính
    usage: dict[str, Any]  # số lần gọi, token
    findings: list[FindingOut]
    # câu giống lệnh cho công cụ AI; rỗng: không có (hoặc lần rà soát trước việc 4.6)
    suspicious: list[SuspiciousLine]
    # văn bản viện dẫn ở phần căn cứ; rỗng: không có (hoặc lần rà soát trước việc 5.4)
    legal_bases: list[LegalBasisOut]


# --- Bắt đầu rà soát -----------------------------------------------------------------


@dataclass(frozen=True)
class StartedReview:
    run_id: int
    events: "queue.Queue[runs.AnyReviewEvent | None]"


def _work(
    state: Any,
    run_id: int,
    contract: ParsedContract,
    llm: StructuredLlm,
    events: "queue.Queue[runs.AnyReviewEvent | None]",
    previous: PreviousReview | None = None,
    preferred: Sequence[TemplateClause] = (),
    notes: Mapping[str, str] | None = None,
) -> None:
    """Chạy trong luồng riêng: chờ mô hình nếu máy chủ vừa khởi động, rồi chạy đồ thị."""
    emit = events.put
    try:
        warmup: Warmup = state.warmup
        waiting = not warmup.toolkit_ready()
        if waiting:
            runs.set_step(state.engine, run_id, "nap_mo_hinh")
            emit(runs.step_event("nap_mo_hinh", "bat_dau"))
        try:
            toolkit = warmup.wait_toolkit(TOOLKIT_WAIT_SECONDS)
        except NotReady:
            runs.mark_failed(state.engine, run_id, NOT_READY_MESSAGE)
            emit(runs.ErrorEvent(run_id=run_id, message=NOT_READY_MESSAGE))
            return
        if waiting:
            emit(runs.step_event("nap_mo_hinh", "xong"))
        runs.execute_run(
            state.engine, run_id, contract, toolkit, llm, emit, previous, preferred, notes
        )
    except Exception as exc:  # lỗi ngoài đồ thị (cơ sở dữ liệu…) — không để luồng chết im lặng
        logger.warning("Rà soát %s lỗi: %s", run_id, type(exc).__name__)
        try:
            runs.mark_failed(state.engine, run_id)
        except Exception:
            logger.exception("Không ghi được trạng thái lỗi cho lần rà soát %s", run_id)
        emit(runs.ErrorEvent(run_id=run_id, message=runs.FAILED_MESSAGE))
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
    if (note := approvals.locked_note(contract)) is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, f"{note} — không rà soát lại được")
    assert contract.id is not None
    if (newest := approvals.latest_version(db, contract.id).version_no) != version_no:
        # Kiểm tra lại trong runs.start_run, khi đã khóa dòng hợp đồng (việc 5.1)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Đã có phiên bản mới hơn (phiên bản {newest}) — không rà soát lại được",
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
    # Lần rà soát bản trước: phần không đổi dùng lại kết quả (việc 5.2)
    wanted = body.scope if body else "thay_doi"
    previous = runs.previous_review(db, version) if wanted == "thay_doi" else None
    # Kho điều khoản ưa dùng đã duyệt lúc bắt đầu (việc 6.1): cả lần rà soát dùng cùng một kho
    preferred = library.approved_clauses(db)
    # Ghi chú áp dụng của trưởng phòng (việc 6.2): đọc cùng lúc, lần rà soát ghi lại mã đã dùng
    active = item_notes.active_notes(db)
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
            item_notes={code: note.id for code, note in active.items() if note.id is not None},
        )
    except runs.RunAlreadyActive:
        state.review_slots.release()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Phiên bản này đang được rà soát, chờ lần đó xong"
        ) from None
    except runs.ContractLocked as exc:
        state.review_slots.release()
        raise HTTPException(status.HTTP_409_CONFLICT, f"{exc} — không rà soát lại được") from None
    except BaseException:
        state.review_slots.release()
        raise
    parsed = ParsedContract.model_validate(version.parsed)
    if x_party is not None:
        parsed = parsed.with_x_party(x_party)
    assert run.id is not None
    events: queue.Queue[runs.AnyReviewEvent | None] = queue.Queue()
    threading.Thread(
        target=_work,
        args=(
            state,
            run.id,
            parsed,
            llm,
            events,
            previous,
            preferred,
            {code: note.body for code, note in active.items()},
        ),
        name=f"review-{run.id}",
        daemon=True,
    ).start()
    return StartedReview(run.id, events)


@router.post(
    "/contracts/{contract_id}/versions/{version_no}/reviews",
    response_class=EventSourceResponse,
    dependencies=[Depends(limit("ra_soat"))],
)
def run_review(
    started: Annotated[StartedReview, Depends(start_review)],
) -> Iterable[runs.ReviewEvent]:
    """Rà soát một phiên bản; tiến độ đẩy về bằng **Server-Sent Events**.

    Mỗi sự kiện là một dòng `data: {json}`, trường `type` cho biết loại:

    - `run`: `{run_id}` — ngay khi bắt đầu
    - `step`: `{step, label, status: bat_dau | xong, plan?, findings_so_far?}` — mỗi bước của
      Agent (plan, prepare, digest, assign, ask, verify, [ask_again, verify_again], propose,
      finalize; `nap_mo_hinh` nếu máy chủ vừa khởi động)
    - `done`: `{run_id, findings, needs_review, with_proposal, errors, cost_usd, seconds}`
    - `error`: `{run_id, message}`

    Ngắt kết nối giữa chừng thì lần rà soát vẫn chạy tiếp; xem kết quả ở `GET /reviews/{run_id}`.
    Trên Swagger kết quả chỉ hiện khi đã xong; giao diện web đọc từng sự kiện.
    """
    yield runs.RunEvent(run_id=started.run_id)
    while (item := started.events.get()) is not None:
        yield item


# --- Xem lại -------------------------------------------------------------------------


@cache
def _knowledge(knowledge_dir: Path) -> KnowledgeBase:
    """Checklist, taxonomy, danh mục văn bản luật — đọc một lần cho mỗi tiến trình."""
    return load_knowledge(knowledge_dir)


def knowledge(settings: Settings) -> KnowledgeBase:
    return _knowledge(settings.knowledge_dir)


def clause_titles(settings: Settings) -> dict[str, str]:
    """Mã item checklist → tên loại điều khoản ("CH-12" → "Phạt vi phạm")."""
    kb = _knowledge(settings.knowledge_dir)
    names = {ct.code: ct.name for ct in kb.taxonomy.clause_types}
    return {
        item.id: names[item.clause_type] for item in kb.checklist.items if item.clause_type in names
    }


@cache
def _corpus(legal_dir: Path) -> LegalCorpus:
    """Kho toàn văn luật; mỗi văn bản chỉ đọc file JSON lần đầu được trích."""
    return LegalCorpus(legal_dir)


@dataclass(frozen=True)
class _Reference:
    """Tra câu hỏi checklist, tên loại điều khoản, nguyên văn luật cho các đề xuất."""

    items: dict[str, ChecklistItem]
    clause_types: dict[str, str]
    sources: dict[str, LegalSource]
    corpus: LegalCorpus
    groups: dict[str, RuleGroup]  # tên nhóm chọn ngưỡng (taxonomy.rule_groups)

    @classmethod
    def load(cls, settings: Settings) -> "_Reference":
        kb = _knowledge(settings.knowledge_dir)
        return cls(
            items={item.id: item for item in kb.checklist.items},
            clause_types={ct.code: ct.name for ct in kb.taxonomy.clause_types},
            sources=kb.legal_sources.sources,
            corpus=_corpus(settings.processed_dir / "legal"),
            groups=dict(kb.taxonomy.rule_groups),
        )

    def citation(self, ref: str) -> CitationOut:
        code = ref.split("#", 1)[0]
        source = self.sources.get(code)
        try:
            parsed = LegalRef.parse(ref)
            # "khoản 1 Điều 21 (BLLD2019)" → bỏ mã văn bản, giao diện ghi tên văn bản riêng
            label = str(parsed).removesuffix(f" ({parsed.code})")
            text: str | None = self.corpus.cite(ref)
        except CitationError:
            label = "chưa xác định Điều" if ref.endswith("#?") else ref
            text = None
        return CitationOut(
            ref=ref,
            label=label,
            document=source.title if source else None,
            document_number=source.number if source else None,
            text=text,
        )


def _finding_out(
    row: FindingRow,
    decision: DecisionOut | None,
    reference: _Reference,
    carried: CarriedFrom | None = None,
) -> FindingOut:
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
    item = reference.items.get(row.item)
    return FindingOut(
        id=row.id,
        position=row.position,
        item=row.item,
        question=item.question if item else None,
        clause_type=item.clause_type if item else None,
        clause_type_label=reference.clause_types.get(item.clause_type) if item else None,
        article=row.article,
        outcome=row.outcome,
        method=row.method,
        severity=row.severity,
        risk_kind=row.risk_kind,
        # Đề xuất kiểm ngưỡng lưu trước khi có tên nhóm còn mã (vd "dieu_kien_lam_viec")
        explanation=readable(row.explanation, reference.groups)
        if row.method == "rule"
        else row.explanation,
        quote=row.quote,
        legal_basis=list(row.legal_basis),
        citations=[reference.citation(ref) for ref in row.legal_basis],
        fix=row.fix,
        proposal=proposal,
        decision=decision,
        carried_from=carried,
    )


def _carried(db: Session, rows: Iterable[FindingRow]) -> dict[int, CarriedFrom]:
    """Đề xuất gốc (ở lần rà soát bản trước) của các đề xuất được chép: mã đề xuất gốc → nguồn."""
    ids = {row.carried_from_id for row in rows if row.carried_from_id is not None}
    if not ids:
        return {}
    found = db.exec(
        select(FindingRow.id, FindingRow.article, ContractVersion.version_no)
        .join(ReviewRun, col(ReviewRun.id) == col(FindingRow.run_id))
        .join(ContractVersion, col(ContractVersion.id) == col(ReviewRun.version_id))
        .where(col(FindingRow.id).in_(ids))
    ).all()
    return {
        finding_id: CarriedFrom(finding_id=finding_id, version_no=version_no, article=article)
        for finding_id, article, version_no in found
    }


@router.get("/contracts/{contract_id}/versions/{version_no}/reviews")
def list_reviews(
    contract_id: int, version_no: int, user: CurrentUserDep, db: DbDep
) -> list[ReviewSummary]:
    """Các lần rà soát của một phiên bản, mới nhất trước."""
    contract = load_contract(db, contract_id, user)
    version = load_version(db, contract, version_no)
    expire_stale(db)
    assert contract.id is not None and version.id is not None
    rows = runs_of_version(db, version.id)
    return summarize_runs(db, rows, {version.id: (contract.id, version.version_no)})


def _load_run(db: Session, run_id: int, user: CurrentUser) -> tuple[ReviewRun, Contract, int]:
    run = db.get(ReviewRun, run_id)
    if run is not None:
        version = db.get_one(ContractVersion, run.version_id)
        contract = db.get_one(Contract, version.contract_id)
        if can_see(user, contract):
            return run, contract, version.version_no
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có lần rà soát này")


@router.get("/reviews/{run_id}")
def get_review(run_id: int, user: CurrentUserDep, db: DbDep, settings: SettingsDep) -> ReviewDetail:
    """Kết quả một lần rà soát: hồ sơ Plan, tóm tắt, đề xuất (kèm đoạn sửa), lỗi, chi phí."""
    _load_run(db, run_id, user)  # kiểm quyền trước khi làm gì khác
    expire_stale(db)
    reference = _Reference.load(settings)
    run, contract, version_no = _load_run(db, run_id, user)
    findings = db.exec(
        select(FindingRow).where(FindingRow.run_id == run_id).order_by(col(FindingRow.position))
    ).all()
    current = decisions.latest_decisions(db, [row.id for row in findings if row.id is not None])
    clauses = library.clauses_of_decisions(db, current.values())
    sources = _carried(db, findings)
    names = user_names(db, {decision.decided_by for decision in current.values()})
    assert contract.id is not None
    return ReviewDetail(
        **summary_fields(
            run,
            contract.id,
            version_no,
            finding_counts(db, [run_id]),
            decisions.decision_counts(db, [run_id]),
        ),
        x_party_override=run.diagnostics.get("x_party_override"),
        profile=run.profile,
        articles=run.articles,
        digest=run.digest,
        usage=run.usage,
        findings=[
            _finding_out(
                row,
                (
                    decision_out(current[row.id], names, clauses.get(current[row.id].id or 0))
                    if row.id in current
                    else None
                ),
                reference,
                sources.get(row.carried_from_id or 0),
            )
            for row in findings
        ],
        suspicious=[SuspiciousLine(**s) for s in run.diagnostics.get("suspicious", [])],
        legal_bases=[LegalBasisOut(**b) for b in run.diagnostics.get("legal_bases", [])],
    )
