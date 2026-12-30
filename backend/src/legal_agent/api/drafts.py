"""Soạn dự thảo từ mẫu của X (việc 6.4) — docs/drafting.md.

GET  /drafts/forms   phiếu của từng loại hợp đồng + điều khoản ưa dùng đã duyệt chọn được
POST /drafts/intake  (LLM) đọc mô tả bằng lời → điền sẵn phiếu; người soạn xem lại
POST /drafts         ghép dự thảo, tự rà soát (không LLM), lưu thành hợp đồng mới (phiên bản 1,
                     origin du_thao) — rà soát đầy đủ bằng LLM là nút "Rà soát" như mọi hợp đồng.
                     Kèm `contract_id` (việc 6.5): soạn tiếp từ phiếu của dự thảo đó, thành phiên
                     bản mới của cùng hợp đồng (vd đã có thông tin cho các ô còn trống)

Không ghi giá trị người soạn nhập, mô tả hay nội dung dự thảo vào log / audit_log: chỉ mã và số.
"""

import logging
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints
from sqlmodel import Session

from legal_agent import uploads
from legal_agent.api.contracts import (
    ContractDetail,
    Received,
    audit,
    contract_detail,
    load_contract,
    store_upload,
    version_row,
)
from legal_agent.api.deps import (
    CurrentUser,
    CurrentUserDep,
    DbDep,
    SettingsDep,
    StorageDep,
    limit,
)
from legal_agent.api.versions import check_can_upload
from legal_agent.api.warmup import NotReady, Warmup
from legal_agent.config import Settings
from legal_agent.db.models import Contract, ContractVersion
from legal_agent.drafting.build import DraftError, missing_required, read_values, target_article
from legal_agent.drafting.intake import REQUEST_CHARS, read_request
from legal_agent.drafting.service import DraftInfo, DraftKit, draft_title, kit_for, make_draft
from legal_agent.drafting.values import TEXT_CHARS
from legal_agent.knowledge.models import FieldKind
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review import approvals, library, runs
from legal_agent.review.versions import delete_quietly

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/drafts", tags=["soạn dự thảo"])

TOOLKIT_WAIT_SECONDS = 5
MAX_PREFERRED = 20
Key = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,40}$")]


class DraftOption(BaseModel):
    value: str
    label: str


class DraftFieldOut(BaseModel):
    key: str
    label: str
    kind: FieldKind
    required: bool
    hint: str | None
    unit: str | None
    min: float | None
    max: float | None
    options: list[DraftOption]
    example: str | None


class DraftClauseOut(BaseModel):
    """Một điều khoản ưa dùng đã duyệt, cùng loại hợp đồng: thêm được vào dự thảo."""

    id: int
    clause_type: str
    clause_type_name: str
    title: str
    body: str
    # Điều của mẫu sẽ nhận điều khoản; null: mẫu không có Điều cho loại này (không thêm được)
    article: str | None
    article_title: str | None


class DraftFormOut(BaseModel):
    contract_type: str
    name: str  # "Hợp đồng dịch vụ"
    template: str  # mã hợp đồng mẫu
    x_role: str  # vai trò của X trong mẫu
    blanks: int  # số ô trống của mẫu
    fields: list[DraftFieldOut]
    preferred: list[DraftClauseOut]


class DraftForms(BaseModel):
    forms: list[DraftFormOut]
    intake_enabled: bool  # máy chủ có LLM để đọc mô tả bằng lời


class IntakeRequest(BaseModel):
    request: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5)] = Field(
        max_length=REQUEST_CHARS
    )


class IntakeOut(BaseModel):
    contract_type: str | None  # null: không nhận ra loại hợp đồng có phiếu
    x_note: str | None  # mô tả cho X ở phía khác vai trò của mẫu
    values: dict[str, str]  # mã → đoạn chép nguyên văn từ mô tả (lựa chọn: mã lựa chọn)
    problems: dict[str, str]  # mã → vì sao không đọc được theo kiểu của thông tin
    dropped: int  # số đoạn LLM đưa nhưng không có trong mô tả — đã bỏ


class DraftRequest(BaseModel):
    contract_type: Key
    # mã → giá trị như người soạn nhập ("600 triệu", "15/1/2027"); chuỗi rỗng: để trống
    values: dict[Key, Annotated[str, Field(max_length=TEXT_CHARS + 100)]] = Field(max_length=80)
    leave_blank: list[Key] = Field(default_factory=list, max_length=80)
    preferred_ids: list[int] = Field(default_factory=list, max_length=MAX_PREFERRED)
    from_request: list[Key] = Field(default_factory=list, max_length=80)
    title: Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=300)] = None
    # Soạn tiếp (việc 6.5): phiên bản mới của hợp đồng này, khi phiên bản mới nhất của nó là dự
    # thảo cùng loại; bỏ qua `title`
    contract_id: int | None = None


def _kit(settings: Settings) -> DraftKit:
    try:
        return kit_for(settings)
    except DraftError as exc:  # phiếu không khớp mẫu: `legal-agent knowledge validate` báo trước
        logger.error("Phiếu soạn dự thảo lỗi: %s", type(exc).__name__)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Phiếu soạn dự thảo chưa dùng được"
        ) from None


def _clause_out(kit: DraftKit, contract_type: str, clause: TemplateClause) -> DraftClauseOut:
    names = {c.code: c.name for c in kit.taxonomy.clause_types}
    clause_type = clause.clause_types[0]
    template = kit.template(contract_type)
    number = target_article(template, clause_type)
    article = template.article(number) if number else None
    return DraftClauseOut(
        id=clause.order,
        clause_type=clause_type,
        clause_type_name=names.get(clause_type, clause_type),
        title=clause.title,
        body=clause.body,
        article=number,
        article_title=article.title if article else None,
    )


@router.get("/forms")
def draft_forms(
    request: Request, user: CurrentUserDep, db: DbDep, settings: SettingsDep
) -> DraftForms:
    """Phiếu thông tin của từng loại hợp đồng X có mẫu, và các điều khoản ưa dùng đã duyệt."""
    kit = _kit(settings)
    approved = library.approved_clauses(db)
    forms = []
    for contract_type, form in kit.drafting.forms.items():
        template = kit.template(contract_type)
        forms.append(
            DraftFormOut(
                contract_type=contract_type,
                name=kit.type_name(contract_type),
                template=template.id,
                x_role=kit.taxonomy.x_roles.get(template.x_role, template.x_role),
                blanks=kit.blanks(contract_type),
                fields=[
                    DraftFieldOut(
                        **f.model_dump(include={"key", "label", "kind", "required", "hint"}),
                        unit=f.unit,
                        min=f.min,
                        max=f.max,
                        options=[DraftOption(value=o.value, label=o.label) for o in f.options],
                        example=f.example,
                    )
                    for f in form.fields
                ],
                preferred=[
                    _clause_out(kit, contract_type, c)
                    for c in approved
                    if c.contract_type == contract_type and c.clause_types
                ],
            )
        )
    return DraftForms(forms=forms, intake_enabled=request.app.state.llm_factory() is not None)


@router.post("/intake", dependencies=[Depends(limit("ra_soat"))])
def draft_intake(
    body: IntakeRequest, request: Request, user: CurrentUserDep, settings: SettingsDep
) -> IntakeOut:
    """Đọc mô tả bằng lời thành thông tin của phiếu — một lần gọi Claude (có tính tiền). Họ tên,
    email, điện thoại, dãy số dài được thay bằng ký hiệu trước khi gửi; tên công ty, địa chỉ thì
    không. Mỗi giá trị là một đoạn chép nguyên văn từ mô tả, đã kiểm có trong mô tả."""
    kit = _kit(settings)
    llm = request.app.state.llm_factory()
    if llm is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Máy chủ chưa cấu hình khóa Anthropic — điền thẳng vào phiếu",
        )
    try:
        intake = read_request(
            llm,
            body.request,
            kit.drafting,
            kit.taxonomy,
            kit.templates,
            redact=settings.llm_redact,
        )
    except Exception as exc:  # lỗi gọi API, hết hạn mức… — không log mô tả
        logger.warning("Đọc mô tả soạn dự thảo lỗi: %s", type(exc).__name__)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Không đọc được mô tả lúc này — điền thẳng vào phiếu"
        ) from None
    return IntakeOut(
        contract_type=intake.contract_type,
        x_note=intake.x_note,
        values=intake.values,
        problems=intake.problems,
        dropped=intake.dropped,
    )


def _labels(kit: DraftKit, contract_type: str) -> dict[str, str]:
    form = kit.drafting.forms[contract_type]
    return {f.key: f.label for f in form.fields}


def _chosen(db: Session, contract_type: str, ids: list[int]) -> list[TemplateClause]:
    wanted = list(dict.fromkeys(ids))
    approved = {c.order: c for c in library.approved_clauses(db)}
    gone = [i for i in wanted if i not in approved or approved[i].contract_type != contract_type]
    if gone:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Điều khoản ưa dùng "
            + ", ".join(f"#{i}" for i in gone)
            + " không còn dùng được cho loại hợp đồng này — tải lại trang",
        )
    return [approved[i] for i in wanted]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(limit("tai_len"))])
def create_draft(
    body: DraftRequest,
    request: Request,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> ContractDetail:
    """Ghép dự thảo từ mẫu của X: điền thông tin vào ô trống (thiếu thì giữ [●]), thêm các điều
    khoản ưa dùng đã chọn, tự rà soát bằng các bước không cần LLM, lưu thành hợp đồng mới.

    Thông tin bắt buộc chưa có mà không nằm trong `leave_blank` → 422 (hỏi lại người soạn).

    `contract_id` (soạn tiếp): phiên bản mới của hợp đồng đó, sửa tiếp từ phiên bản mới nhất. Như
    tải bản sửa: chỉ chuyên viên phụ trách (403); đang chờ duyệt / đang rà soát → 409. Phiên bản mới
    nhất phải là dự thảo cùng loại (409: bản tải lên hay bản đã duyệt có thể đã sửa tay — soạn lại
    từ phiếu sẽ mất phần đó); phiếu không đổi gì → 409."""
    kit = _kit(settings)
    form = kit.form(body.contract_type)
    if form is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "X chưa có mẫu cho loại hợp đồng này"
        )
    target: Contract | None = None
    previous: ContractVersion | None = None
    if body.contract_id is not None:
        target = load_contract(db, body.contract_id, user)
        runs.expire_stale_runs(db)
        db.commit()
        check_can_upload(db, target, user)
        previous = _previous_draft(db, target, body.contract_type, kit)
    labels = _labels(kit, body.contract_type)
    values, problems = read_values(form, body.values)
    if problems:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Thông tin chưa đọc được: "
            + "; ".join(f"{labels.get(k, k)} — {msg}" for k, msg in problems.items()),
        )
    unknown = [k for k in body.leave_blank if k not in labels]
    if unknown:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Có mã thông tin lạ")
    missing = [k for k in missing_required(form, values) if k not in body.leave_blank]
    if missing:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Còn thiếu: "
            + ", ".join(labels[k] for k in missing)
            + " — điền vào, hoặc chọn để trống (dự thảo giữ ô [●])",
        )
    preferred = _chosen(db, body.contract_type, body.preferred_ids)
    left_blank = [k for k in body.leave_blank if k not in values]
    entered = {k: body.values[k].strip() for k in values}
    if previous is not None:
        _check_changed(previous, entered, left_blank, [c.order for c in preferred])
    warmup: Warmup = request.app.state.warmup
    try:
        toolkit = warmup.wait_toolkit(TOOLKIT_WAIT_SECONDS)
    except NotReady:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Máy chủ đang nạp bộ rà soát (dùng để tự rà soát dự thảo), thử lại sau ít giây",
            headers={"Retry-After": "10"},
        ) from None
    made = make_draft(
        kit,
        body.contract_type,
        values,
        preferred,
        toolkit,
        settings,
        left_blank=left_blank,
        from_request=body.from_request,
        entered=entered,
    )
    file_name = f"du-thao-{body.contract_type.replace('_', '-')}.docx"
    received = Received(made.data, file_name, uploads.DOCX, made.parsed, "da_doc")
    key = store_upload(storage, received)
    try:
        assert user.id is not None
        if target is None:
            contract = Contract(
                title=body.title or draft_title(kit, body.contract_type, made.draft),
                created_by=user.id,
            )
            db.add(contract)
            db.flush()
            parent: ContractVersion | None = None
        else:
            contract, parent = target, _locked_parent(db, target, user, previous)
        assert contract.id is not None
        version_no = parent.version_no + 1 if parent else 1
        version = version_row(
            received,
            contract_id=contract.id,
            version_no=version_no,
            storage_key=key,
            user_id=user.id,
            parent_version_id=parent.id if parent else None,
        )
        version.origin = "du_thao"
        version.draft = made.info.model_dump(mode="json")
        db.add(version)
        if parent is not None:
            contract.updated_at = datetime.now(UTC)
            db.add(contract)
        audit(
            db,
            user,
            "soan_du_thao",
            contract.id,
            version_no=version_no,
            **({"tu_phien_ban": parent.version_no} if parent else {}),
            **_audit_details(made.info),
        )
        db.commit()
    except BaseException:
        db.rollback()
        delete_quietly(storage, key)
        raise
    db.refresh(contract)
    return contract_detail(db, contract, settings)


def _previous_draft(
    db: Session, contract: Contract, contract_type: str, kit: DraftKit
) -> ContractVersion:
    """Phiên bản dự thảo để soạn tiếp: phải là phiên bản mới nhất, cùng loại hợp đồng."""
    assert contract.id is not None
    latest = approvals.latest_version(db, contract.id)
    if latest.origin != "du_thao" or latest.draft is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Phiên bản mới nhất (phiên bản {latest.version_no}) không phải dự thảo soạn từ phiếu "
            "— bản đó có thể đã sửa tay; sửa tiếp trong file Word rồi tải lên phiên bản mới",
        )
    info = DraftInfo.model_validate(latest.draft)
    if info.contract_type != contract_type:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Dự thảo này là {kit.type_name(info.contract_type).lower()} — soạn tiếp không đổi "
            "được loại hợp đồng",
        )
    return latest


def _check_changed(
    previous: ContractVersion, entered: dict[str, str], left_blank: list[str], preferred: list[int]
) -> None:
    info = DraftInfo.model_validate(previous.draft)
    if not info.entered:  # dự thảo soạn trước việc 6.5: không có phiếu để so
        return
    same = (
        info.entered == entered
        and sorted(info.left_blank) == sorted(left_blank)
        and sorted(p.id for p in info.preferred) == sorted(set(preferred))
    )
    if same:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Phiếu chưa đổi gì so với phiên bản {previous.version_no}",
        )


def _locked_parent(
    db: Session, contract: Contract, user: CurrentUser, previous: ContractVersion | None
) -> ContractVersion:
    """Khóa dòng hợp đồng (không chen với lúc bắt đầu rà soát, trình, tải bản sửa) rồi kiểm lại."""
    approvals.lock_contract(db, contract)
    check_can_upload(db, contract, user)
    assert contract.id is not None and previous is not None
    latest = approvals.latest_version(db, contract.id)
    if latest.id != previous.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Hợp đồng vừa có phiên bản mới — tải lại trang"
        )
    return latest


def _audit_details(info: DraftInfo) -> dict[str, object]:
    """Nhật ký: mẫu nào, bao nhiêu thông tin / ô trống / điều khoản, tự rà soát ra bao nhiêu."""
    return {
        "mau": info.template,
        "da_dien": len(info.filled),
        "tu_mo_ta": len(info.from_request),
        "o_trong": info.blanks_after,
        "dieu_khoan_ua_dung": len(info.preferred),
        "rui_ro": len(info.self_check.findings),
        "can_xem_xet": len(info.self_check.needs_review),
    }
