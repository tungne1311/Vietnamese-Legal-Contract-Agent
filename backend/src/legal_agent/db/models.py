"""Các bảng của ứng dụng trên PostgreSQL — thiết kế và lý do: docs/database.md.

Quy ước:
- Khóa chính BIGINT GENERATED ALWAYS AS IDENTITY. PostgreSQL không tự tạo index cho khóa ngoại,
  nên mọi khóa ngoại đều có index (riêng hoặc là cột đầu của một index/UNIQUE nhiều cột).
- Chuỗi là TEXT, thời điểm là TIMESTAMPTZ, tiền là NUMERIC.
- Tập giá trị nhỏ (vai trò, trạng thái…) dùng TEXT + CHECK thay cho ENUM: thêm giá trị chỉ cần sửa
  CHECK. Giá trị là tiếng Việt không dấu, giống checklist (`thuong_mai`, `ben_mua`…).
- `decisions`, `approvals`, `audit_log` CHỈ ĐƯỢC THÊM: trigger trong migration chặn UPDATE /
  DELETE / TRUNCATE. `decisions`, `approvals` chỉ mất đi khi xóa cả hợp đồng theo yêu cầu
  (`purge_contract`); `audit_log` không bao giờ bị xóa, và không được ghi nội dung hợp đồng vào đó.

Model ở đây và migration trong `backend/migrations` phải khớp nhau — test_db.py kiểm tra điều này.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, get_args

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Identity,
    Index,
    Numeric,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlmodel import Field, SQLModel

# Tên ràng buộc cố định → migration về sau (sửa, xóa ràng buộc) gọi đúng tên
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

# --- Tập giá trị cho phép (CHECK) --------------------------------------------------------
# Kiểu Literal là nguồn duy nhất: CHECK trong cơ sở dữ liệu dùng tuple suy ra từ đây, API dùng
# chính kiểu này → OpenAPI ghi rõ tập giá trị → giao diện có kiểu TypeScript dạng hợp ("a" | "b").

Role = Literal["chuyen_vien", "truong_phong"]
ROLES: tuple[str, ...] = get_args(Role)
# Quy trình duyệt (Sprint 4): đang rà soát → đã trình → đã duyệt / trả lại
ContractStatus = Literal["dang_ra_soat", "da_trinh", "da_duyet", "tra_lai"]
CONTRACT_STATUSES: tuple[str, ...] = get_args(ContractStatus)
# upload: người dùng tải lên; ap_dung: sinh ra từ các đề xuất đã chấp nhận (Sprint 4.3); du_thao:
# hệ thống soạn từ hợp đồng mẫu của X (việc 6.4)
VersionOrigin = Literal["upload", "ap_dung", "du_thao"]
VERSION_ORIGINS: tuple[str, ...] = get_args(VersionOrigin)
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF_MIME = "application/pdf"
MimeType = Literal[
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/pdf"
]
MIME_TYPES: tuple[str, ...] = get_args(MimeType)
# can_dong_y_ocr: bản scan, chờ người dùng đồng ý gửi lên Google Document AI
# dang_doc: đang gửi OCR (migration 0003) — chặn bấm "Đồng ý" hai lần thành gửi hai lần
ReadStatus = Literal["da_doc", "can_dong_y_ocr", "dang_doc", "loi_doc"]
READ_STATUSES: tuple[str, ...] = get_args(ReadStatus)
SourceFormat = Literal["docx", "pdf", "ocr"]  # = ParsedContract.source_format
SOURCE_FORMATS: tuple[str, ...] = get_args(SourceFormat)
RunStatus = Literal["dang_chay", "xong", "loi"]
RUN_STATUSES: tuple[str, ...] = get_args(RunStatus)
Outcome = Literal["finding", "needs_review"]  # = review.models.Finding.outcome
OUTCOMES: tuple[str, ...] = get_args(Outcome)
# = review.models.CheckMethod
CheckMethod = Literal["missing", "rule", "llm", "can_cu", "ngoai_checklist"]
CHECK_METHODS: tuple[str, ...] = get_args(CheckMethod)
Severity = Literal["cao", "trung_binh", "thap"]  # mức độ trong checklist.yaml
SEVERITIES: tuple[str, ...] = get_args(Severity)
# loại rủi ro trong taxonomy.yaml (risk_kinds); trai_luat: cảnh báo trái luật (việc 5.3)
RiskKind = Literal["trai_luat", "thieu", "bat_loi", "mo_ho", "kho_thuc_thi", "noi_bo"]
RISK_KINDS: tuple[str, ...] = get_args(RiskKind)
ProposalKind = Literal["thay", "chen"]  # = review.models.Proposal.kind
PROPOSAL_KINDS: tuple[str, ...] = get_args(ProposalKind)
DecisionAction = Literal["chap_nhan", "tu_choi", "sua_chap_nhan"]
DECISION_ACTIONS: tuple[str, ...] = get_args(DecisionAction)
ApprovalAction = Literal["trinh", "duyet", "tra_lai"]
APPROVAL_ACTIONS: tuple[str, ...] = get_args(ApprovalAction)
# Kho điều khoản ưa dùng (việc 6.1): chờ trưởng phòng duyệt → đã duyệt / bị từ chối; đã duyệt thì
# vẫn ngừng dùng được về sau
PreferredStatus = Literal["cho_duyet", "da_duyet", "tu_choi", "ngung_dung"]
PREFERRED_STATUSES: tuple[str, ...] = get_args(PreferredStatus)
# = các loại hợp đồng trong taxonomy.yaml (contract_types) — test_db.py kiểm
ContractTypeCode = Literal["mua_ban_hang_hoa", "dich_vu", "lao_dong"]
CONTRACT_TYPES: tuple[str, ...] = get_args(ContractTypeCode)
XParty = Literal["A", "B"]
X_PARTIES: tuple[str, ...] = get_args(XParty)
# Độ dài tối đa của một điều khoản trong kho = review.agent.PROPOSAL_CHARS (một đoạn sửa)
PREFERRED_CHARS = 1_500
# Ghi chú áp dụng của một item checklist (việc 6.2): đi kèm câu hỏi trong mọi lần hỏi LLM → ngắn
ITEM_NOTE_CHARS = 600
assert (DOCX_MIME, PDF_MIME) == MIME_TYPES


def _one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    allowed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({allowed})", name=column)


def _not_blank(column: str) -> str:
    # Viết rõ IS NOT NULL: CHECK coi NULL là đạt, nên chỉ `length(...) > 0` sẽ để lọt NULL
    return f"({column} IS NOT NULL AND length(btrim({column})) > 0)"


# --- Cột dùng chung ----------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _id() -> Any:
    return Field(
        default=None,
        primary_key=True,
        sa_type=BigInteger,
        sa_column_args=[Identity(always=True)],
    )


def _fk(target: str, *, ondelete: str, index: bool = True, nullable: bool = False) -> Any:
    kwargs: dict[str, Any] = {"default": None} if nullable else {}
    return Field(foreign_key=target, ondelete=ondelete, index=index, sa_type=BigInteger, **kwargs)


def _timestamp(*, index: bool = False, on_update: bool = False) -> Any:
    column_kwargs: dict[str, Any] = {"server_default": func.now()}
    if on_update:
        column_kwargs["onupdate"] = func.now()
    return Field(
        default_factory=_now,
        index=index,
        sa_type=DateTime(timezone=True),
        sa_column_kwargs=column_kwargs,
    )


def _optional_timestamp() -> Any:
    return Field(default=None, sa_type=DateTime(timezone=True))


def _text_default(value: str) -> Any:
    return Field(default=value, sa_type=Text, sa_column_kwargs={"server_default": value})


def _empty_array() -> Any:
    return Field(
        default_factory=list,
        sa_type=ARRAY(Text),
        sa_column_kwargs={"server_default": text("'{}'")},
    )


def _empty_object() -> Any:
    return Field(
        default_factory=dict,
        sa_type=JSONB,
        sa_column_kwargs={"server_default": text("'{}'::jsonb")},
    )


# --- Bảng ----------------------------------------------------------------------------------


class User(SQLModel, table=True):
    """Tài khoản: chuyên viên pháp chế hoặc trưởng phòng. Không xóa, chỉ khóa (is_active)."""

    __tablename__ = "users"
    __table_args__ = (
        _one_of("role", ROLES),
        # lưu email chữ thường → UNIQUE không bị lách bằng chữ hoa
        CheckConstraint("email = lower(email) AND position('@' in email) > 1", name="email"),
        CheckConstraint("failed_logins >= 0", name="failed_logins"),
    )

    id: int | None = _id()
    email: str = Field(sa_type=Text, unique=True)
    full_name: str = Field(sa_type=Text)
    role: str = Field(sa_type=Text)
    password_hash: str = Field(sa_type=Text)  # argon2 (việc 2.2), không bao giờ lưu mật khẩu
    is_active: bool = Field(default=True, sa_column_kwargs={"server_default": text("true")})
    # giới hạn đăng nhập sai (việc 2.2)
    failed_logins: int = Field(default=0, sa_column_kwargs={"server_default": text("0")})
    locked_until: datetime | None = _optional_timestamp()
    last_login_at: datetime | None = _optional_timestamp()
    created_at: datetime = _timestamp()


class UserSession(SQLModel, table=True):
    """Một phiên đăng nhập (việc 2.2) — xem docs/auth.md.

    Chỉ lưu mã băm SHA-256 của token: lộ bảng này cũng không dùng được phiên nào. Đăng xuất,
    đổi mật khẩu → `revoked_at`; phiên hết hạn khi quá `expires_at` hoặc không thao tác quá lâu
    (`last_seen_at`).
    """

    __tablename__ = "user_sessions"
    __table_args__ = (
        CheckConstraint("token_hash ~ '^[0-9a-f]{64}$'", name="token_hash"),
        CheckConstraint("expires_at > created_at", name="expires_at"),
    )

    id: int | None = _id()
    user_id: int = _fk("users.id", ondelete="CASCADE")
    token_hash: str = Field(sa_type=Text, unique=True)
    created_at: datetime = _timestamp()
    last_seen_at: datetime = _timestamp()
    expires_at: datetime = Field(sa_type=DateTime(timezone=True))
    revoked_at: datetime | None = _optional_timestamp()


class Contract(SQLModel, table=True):
    """Một hợp đồng cần rà soát; nội dung nằm ở các phiên bản (contract_versions)."""

    __tablename__ = "contracts"
    __table_args__ = (
        _one_of("status", CONTRACT_STATUSES),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 300", name="title"),
        # hàng chờ của trưởng phòng: lọc theo trạng thái, mới cập nhật trước
        Index("ix_contracts_status_updated_at", "status", "updated_at"),
    )

    id: int | None = _id()
    title: str = Field(sa_type=Text)
    status: str = _text_default("dang_ra_soat")
    created_by: int = _fk("users.id", ondelete="RESTRICT")
    created_at: datetime = _timestamp()
    updated_at: datetime = _timestamp(on_update=True)


class ContractVersion(SQLModel, table=True):
    """Một file hợp đồng đã tải lên (hoặc sinh ra) và kết quả đọc thành cấu trúc.

    Thiết kế sẵn cho Sprint 5 (so sánh phiên bản): mỗi hợp đồng có nhiều phiên bản đánh số 1, 2, 3…;
    `parent_version_id` trỏ tới bản được sửa từ đó.
    """

    __tablename__ = "contract_versions"
    __table_args__ = (
        UniqueConstraint("contract_id", "version_no"),  # cũng là index cho khóa ngoại contract_id
        CheckConstraint("version_no >= 1", name="version_no"),
        _one_of("origin", VERSION_ORIGINS),
        _one_of("mime_type", MIME_TYPES),
        CheckConstraint("size_bytes > 0", name="size_bytes"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256"),
        _one_of("read_status", READ_STATUSES),
        _one_of("source_format", SOURCE_FORMATS),
        CheckConstraint(
            "read_status <> 'da_doc' OR (parsed IS NOT NULL AND source_format IS NOT NULL)",
            name="parsed_when_read",
        ),
        CheckConstraint(
            f"read_status <> 'loi_doc' OR {_not_blank('read_error')}", name="error_when_failed"
        ),
        # Bản scan chỉ được gửi Document AI khi đã có người đồng ý — chặn ngay trong cơ sở dữ liệu
        CheckConstraint(
            "(ocr_consent_by IS NULL) = (ocr_consent_at IS NULL)", name="ocr_consent_pair"
        ),
        CheckConstraint(
            "source_format IS DISTINCT FROM 'ocr' OR ocr_consent_at IS NOT NULL",
            name="ocr_needs_consent",
        ),
        # Bản sinh khi duyệt luôn kèm kết quả áp dụng; bản tải lên thì không (migration 0004)
        CheckConstraint(
            "(origin = 'ap_dung') = (applied_changes IS NOT NULL)", name="applied_changes"
        ),
        # Dự thảo soạn từ mẫu luôn kèm thông tin soạn; bản khác thì không (migration 0011)
        CheckConstraint("(origin = 'du_thao') = (draft IS NOT NULL)", name="draft"),
    )

    id: int | None = _id()
    contract_id: int = _fk("contracts.id", ondelete="CASCADE", index=False)
    version_no: int
    parent_version_id: int | None = _fk("contract_versions.id", ondelete="SET NULL", nullable=True)
    origin: str = _text_default("upload")
    # File gốc: Cloud Storage (trên máy: thư mục cục bộ) — việc 2.3
    file_name: str = Field(sa_type=Text)
    mime_type: str = Field(sa_type=Text)
    size_bytes: int = Field(sa_type=BigInteger)
    sha256: str = Field(sa_type=Text)
    storage_key: str = Field(sa_type=Text, unique=True)
    # Đọc thành cấu trúc (contract_reader)
    read_status: str = Field(sa_type=Text)
    source_format: str | None = Field(default=None, sa_type=Text)
    parsed: dict[str, Any] | None = Field(default=None, sa_type=JSONB)  # ParsedContract
    read_error: str | None = Field(default=None, sa_type=Text)
    ocr_consent_by: int | None = _fk("users.id", ondelete="RESTRICT", nullable=True)
    ocr_consent_at: datetime | None = _optional_timestamp()
    # Việc 4.3, chỉ ở bản ap_dung: từng đề xuất đã chấp nhận có vào văn bản không, ở Điều nào, vì
    # sao không (= review.apply.ChangeResult) — mã và số, không chứa nội dung hợp đồng
    applied_changes: list[Any] | None = Field(default=None, sa_type=JSONB(none_as_null=True))
    # Việc 6.4, chỉ ở bản du_thao: mẫu, mã các thông tin đã điền, số ô trống, điều khoản ưa dùng đã
    # thêm, kết quả tự rà soát (= drafting.service.DraftInfo) — mã và số, không chứa nội dung
    draft: dict[str, Any] | None = Field(default=None, sa_type=JSONB(none_as_null=True))
    # uploaded_by: người tải lên; với bản ap_dung là trưởng phòng đã duyệt
    uploaded_by: int = _fk("users.id", ondelete="RESTRICT")
    created_at: datetime = _timestamp()


class ReviewRun(SQLModel, table=True):
    """Một lần chạy Agent rà soát trên một phiên bản (việc 2.4)."""

    __tablename__ = "review_runs"
    __table_args__ = (
        _one_of("status", RUN_STATUSES),
        CheckConstraint("(status = 'dang_chay') = (finished_at IS NULL)", name="finished_at"),
        CheckConstraint("cost_usd >= 0", name="cost_usd"),
        # Mỗi phiên bản chỉ có tối đa một lần rà soát đang chạy (chặn bấm "Rà soát" hai lần)
        Index(
            "uq_review_runs_running_version",
            "version_id",
            unique=True,
            postgresql_where=text("status = 'dang_chay'"),
        ),
    )

    id: int | None = _id()
    version_id: int = _fk("contract_versions.id", ondelete="CASCADE")
    # Sprint 5.2: lần rà soát của bản trước — Điều không đổi thì dùng lại kết quả của lần đó
    base_run_id: int | None = _fk("review_runs.id", ondelete="SET NULL", nullable=True)
    started_by: int = _fk("users.id", ondelete="RESTRICT")
    status: str = _text_default("dang_chay")
    current_step: str | None = Field(default=None, sa_type=Text)  # nút đồ thị đang chạy
    llm_model: str | None = Field(default=None, sa_type=Text)  # None: chỉ chạy luật, không LLM
    llm_effort: str | None = Field(default=None, sa_type=Text)
    profile: dict[str, Any] | None = Field(default=None, sa_type=JSONB)  # ContractProfile
    articles: list[Any] | None = Field(default=None, sa_type=JSONB)  # list[ArticleTypes]
    digest: dict[str, Any] | None = Field(default=None, sa_type=JSONB)  # tóm tắt + dữ kiện chính
    errors: list[str] = _empty_array()  # lần gọi lỗi, câu không được trả lời
    # câu trả lời / đoạn sửa bị loại ở bước kiểm chứng, câu đã hỏi lại — để xem lỗi, chỉnh prompt
    diagnostics: dict[str, Any] = _empty_object()
    usage: dict[str, Any] = _empty_object()  # số lần gọi, token vào / ra / cache
    cost_usd: Decimal | None = Field(default=None, sa_type=Numeric(10, 6))
    started_at: datetime = _timestamp()
    finished_at: datetime | None = _optional_timestamp()
    # nhịp tim (việc 7.3): cập nhật mỗi phút và mỗi bước khi đang chạy — lâu không có là máy chủ
    # đã tắt giữa chừng (review/runs.py: expire_stale_runs)
    heartbeat_at: datetime = _timestamp()


class Finding(SQLModel, table=True):
    """Một đề xuất cho luật sư (= review.models.Finding), kèm đoạn sửa riêng nếu có."""

    __tablename__ = "findings"
    __table_args__ = (
        UniqueConstraint("run_id", "position"),  # cũng là index cho khóa ngoại run_id
        CheckConstraint("position >= 0", name="position"),
        _one_of("outcome", OUTCOMES),
        _one_of("method", CHECK_METHODS),
        _one_of("severity", SEVERITIES),
        _one_of("risk_kind", RISK_KINDS),
        _one_of("proposal_kind", PROPOSAL_KINDS),
        # thay: có câu cũ và câu mới; chen: chỉ có điều khoản chèn; không đề xuất: để trống hết
        CheckConstraint(
            "(proposal_kind IS NULL AND proposal_before IS NULL AND proposal_after IS NULL"
            " AND proposal_note IS NULL)"
            " OR (proposal_kind = 'thay' AND proposal_before IS NOT NULL"
            " AND proposal_after IS NOT NULL)"
            " OR (proposal_kind = 'chen' AND proposal_before IS NULL"
            " AND proposal_after IS NOT NULL)",
            name="proposal",
        ),
    )

    id: int | None = _id()
    run_id: int = _fk("review_runs.id", ondelete="CASCADE", index=False)
    position: int  # thứ tự hiển thị trong lần rà soát
    item: str = Field(sa_type=Text)  # mã item checklist, vd "MB-06"
    article: str | None = Field(default=None, sa_type=Text)  # None: thiếu điều khoản / cả HĐ
    outcome: str = Field(sa_type=Text)
    method: str = Field(sa_type=Text)
    severity: str | None = Field(default=None, sa_type=Text)
    # Sprint 5.3: loại rủi ro của item lúc rà soát; None: item không có trong checklist lúc đó
    risk_kind: str | None = Field(default=None, sa_type=Text)
    explanation: str = Field(sa_type=Text)
    quote: str | None = Field(default=None, sa_type=Text)  # nguyên văn đã kiểm tra
    legal_basis: list[str] = _empty_array()  # "LTM2005#D301"
    fix: str | None = Field(default=None, sa_type=Text)  # hướng sửa chung của checklist
    proposal_kind: str | None = Field(default=None, sa_type=Text)
    proposal_before: str | None = Field(default=None, sa_type=Text)
    proposal_after: str | None = Field(default=None, sa_type=Text)
    proposal_note: str | None = Field(default=None, sa_type=Text)
    # Sprint 5.2: đề xuất chép lại từ lần rà soát trước (Điều không đổi)
    carried_from_id: int | None = _fk("findings.id", ondelete="SET NULL", nullable=True)


class Decision(SQLModel, table=True):
    """Quyết định của luật sư với một đề xuất. CHỈ THÊM: đổi ý thì thêm dòng mới, dòng mới nhất
    (id lớn nhất) của mỗi đề xuất là quyết định hiện hành."""

    __tablename__ = "decisions"
    __table_args__ = (
        _one_of("action", DECISION_ACTIONS),
        CheckConstraint(f"action <> 'tu_choi' OR {_not_blank('reason')}", name="reason"),
        CheckConstraint(
            "(action = 'sua_chap_nhan') = (edited_text IS NOT NULL)", name="edited_text"
        ),
        CheckConstraint(
            f"edited_text IS NULL OR {_not_blank('edited_text')}", name="edited_text_not_blank"
        ),
        # quyết định mới nhất của một đề xuất; cũng là index cho khóa ngoại finding_id
        Index("ix_decisions_finding_id_id", "finding_id", "id"),
    )

    id: int | None = _id()
    finding_id: int = _fk("findings.id", ondelete="CASCADE", index=False)
    decided_by: int = _fk("users.id", ondelete="RESTRICT")
    action: str = Field(sa_type=Text)
    reason: str | None = Field(default=None, sa_type=Text)  # bắt buộc khi từ chối
    edited_text: str | None = Field(default=None, sa_type=Text)  # câu luật sư sửa lại
    created_at: datetime = _timestamp()
    # Việc 5.2: chép từ quyết định của đề xuất cũ (phần không đổi) — migration 0005. CASCADE, không
    # SET NULL: trigger chỉ-thêm chặn mọi UPDATE
    carried_from_id: int | None = _fk("decisions.id", ondelete="CASCADE", nullable=True)


class Approval(SQLModel, table=True):
    """Trình / duyệt / trả lại một phiên bản (Sprint 4). CHỈ THÊM; trạng thái hiện tại của hợp
    đồng nằm ở contracts.status, đổi cùng giao dịch với dòng này."""

    __tablename__ = "approvals"
    __table_args__ = (
        _one_of("action", APPROVAL_ACTIONS),
        CheckConstraint(f"action <> 'tra_lai' OR {_not_blank('comment')}", name="comment"),
        Index("ix_approvals_contract_id_id", "contract_id", "id"),
    )

    id: int | None = _id()
    contract_id: int = _fk("contracts.id", ondelete="CASCADE", index=False)
    version_id: int = _fk("contract_versions.id", ondelete="CASCADE")
    actor_id: int = _fk("users.id", ondelete="RESTRICT")
    action: str = Field(sa_type=Text)
    comment: str | None = Field(default=None, sa_type=Text)  # bắt buộc khi trả lại
    created_at: datetime = _timestamp()


class AuditLog(SQLModel, table=True):
    """Nhật ký: ai, lúc nào, làm gì. CHỈ THÊM, không bao giờ xóa.

    Không có khóa ngoại tới hợp đồng (entity_type/entity_id) để nhật ký còn lại sau khi hợp đồng bị
    xóa theo yêu cầu. Vì vậy KHÔNG ghi nội dung hợp đồng (trích dẫn, đoạn sửa) vào `details`.
    """

    __tablename__ = "audit_log"
    __table_args__ = (Index("ix_audit_log_entity", "entity_type", "entity_id"),)

    id: int | None = _id()
    occurred_at: datetime = _timestamp(index=True)
    actor_id: int | None = _fk("users.id", ondelete="RESTRICT", nullable=True)  # None: hệ thống
    action: str = Field(sa_type=Text)  # vd "dang_nhap", "upload", "quyet_dinh", "xoa_hop_dong"
    entity_type: str | None = Field(default=None, sa_type=Text)  # "contract", "finding"…
    entity_id: int | None = Field(default=None, sa_type=BigInteger)
    details: dict[str, Any] = _empty_object()


class PreferredClause(SQLModel, table=True):
    """Một điều khoản trong kho điều khoản ưa dùng (việc 6.1) — docs/preferred-clauses.md.

    Chuyên viên đề nghị từ một quyết định "Sửa rồi chấp nhận", sau khi đã thay thông tin riêng của
    hợp đồng bằng chỗ trống; chỉ dòng `da_duyet` (trưởng phòng đã duyệt) được bước đề xuất sửa
    dùng. Không chỉ-thêm: trạng thái đổi tại chỗ, mỗi lần đổi ghi một dòng nhật ký. Không có
    `created_at` riêng: lúc đề nghị là `proposed_at`.

    Câu chữ không bao giờ bị sửa tại chỗ (việc 6.5): trưởng phòng sửa một điều khoản đang dùng thì
    thêm dòng mới (đã duyệt, không có quyết định gốc, `replaces_id` trỏ về dòng cũ) và dòng cũ ngừng
    dùng; gộp hai điều khoản gần giống thì dòng bị gộp ngừng dùng, `merged_into_id` trỏ tới dòng
    được giữ.
    """

    __tablename__ = "preferred_clauses"
    __table_args__ = (
        _one_of("status", PREFERRED_STATUSES),
        _one_of("contract_type", CONTRACT_TYPES),
        _one_of("x_party", X_PARTIES),
        CheckConstraint(_not_blank("clause_type"), name="clause_type"),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 200", name="title"),
        CheckConstraint(f"{_not_blank('body')} AND length(body) <= {PREFERRED_CHARS}", name="body"),
        # chưa duyệt ⇔ chưa có người duyệt; từ chối phải có lý do
        CheckConstraint("(status = 'cho_duyet') = (reviewed_at IS NULL)", name="reviewed"),
        CheckConstraint("(reviewed_by IS NULL) = (reviewed_at IS NULL)", name="reviewed_by"),
        CheckConstraint(f"status <> 'tu_choi' OR {_not_blank('review_note')}", name="review_note"),
        # ngừng dùng ⇔ có người ngừng, lúc nào, vì sao
        CheckConstraint("(status = 'ngung_dung') = (retired_at IS NOT NULL)", name="retired"),
        CheckConstraint("(retired_by IS NULL) = (retired_at IS NULL)", name="retired_by"),
        CheckConstraint(f"retired_at IS NULL OR {_not_blank('retire_note')}", name="retire_note"),
        # bản sửa trỏ về dòng khác; gộp vào dòng khác ⇒ đã ngừng dùng
        CheckConstraint("replaces_id IS NULL OR replaces_id <> id", name="replaces"),
        CheckConstraint(
            "merged_into_id IS NULL OR (status = 'ngung_dung' AND merged_into_id <> id)",
            name="merged",
        ),
        # mỗi dòng có tối đa một bản sửa: bấm hai lần không ra hai bản
        UniqueConstraint("replaces_id"),
        # mỗi quyết định đề nghị một lần; cũng là index cho khóa ngoại decision_id
        UniqueConstraint("decision_id"),
        # mỗi lần rà soát đọc các điều khoản đã duyệt
        Index("ix_preferred_clauses_status_contract_type", "status", "contract_type"),
    )

    id: int | None = _id()
    contract_type: str = Field(sa_type=Text)
    clause_type: str = Field(sa_type=Text)  # loại điều khoản trong taxonomy.yaml
    x_party: str = Field(sa_type=Text)  # X là Bên nào trong câu chữ của điều khoản
    title: str = Field(sa_type=Text)
    body: str = Field(sa_type=Text)  # nguyên văn, thông tin riêng đã thay bằng chỗ trống
    note: str | None = Field(default=None, sa_type=Text)  # chuyên viên: vì sao nên dùng
    status: str = _text_default("cho_duyet")
    item: str | None = Field(default=None, sa_type=Text)  # item checklist của đề xuất gốc
    # Nguồn. Xóa hợp đồng theo yêu cầu: điều khoản đã duyệt ở lại kho, chỉ mất liên kết; điều
    # khoản chưa duyệt hoặc bị từ chối bị xóa cùng hợp đồng (db.purge_contract)
    contract_id: int | None = _fk("contracts.id", ondelete="SET NULL", nullable=True)
    decision_id: int | None = _fk("decisions.id", ondelete="SET NULL", index=False, nullable=True)
    proposed_by: int = _fk("users.id", ondelete="RESTRICT")
    proposed_at: datetime = _timestamp()
    reviewed_by: int | None = _fk("users.id", ondelete="RESTRICT", nullable=True)
    reviewed_at: datetime | None = _optional_timestamp()
    review_note: str | None = Field(default=None, sa_type=Text)  # bắt buộc khi từ chối
    retired_by: int | None = _fk("users.id", ondelete="RESTRICT", nullable=True)
    retired_at: datetime | None = _optional_timestamp()
    retire_note: str | None = Field(default=None, sa_type=Text)
    # việc 6.5: dòng này là bản sửa của dòng nào; dòng này đã gộp vào dòng nào
    replaces_id: int | None = _fk(
        "preferred_clauses.id", ondelete="RESTRICT", index=False, nullable=True
    )
    merged_into_id: int | None = _fk("preferred_clauses.id", ondelete="RESTRICT", nullable=True)


class ItemNote(SQLModel, table=True):
    """Một ghi chú áp dụng của một item checklist (việc 6.2) — docs/item-notes.md.

    Trưởng phòng viết từ các lý do luật sư Từ chối đề xuất của item đó; mỗi lần rà soát đưa ghi chú
    đang dùng vào câu hỏi của item cho LLM. Sửa ghi chú = thêm dòng mới (`replaces_id` trỏ về dòng
    cũ) và cho dòng cũ thôi dùng — lịch sử còn nguyên, nên so được tỷ lệ chấp nhận trước / sau khi
    có ghi chú (lần rà soát ghi mã ghi chú đã dùng trong `review_runs.diagnostics.item_notes`).
    Bỏ ghi chú (không thay bằng ghi chú mới) bắt buộc lý do — API kiểm.
    """

    __tablename__ = "item_notes"
    __table_args__ = (
        CheckConstraint(_not_blank("item"), name="item"),
        CheckConstraint(f"{_not_blank('body')} AND length(body) <= {ITEM_NOTE_CHARS}", name="body"),
        CheckConstraint("(retired_by IS NULL) = (retired_at IS NULL)", name="retired_by"),
        CheckConstraint("retire_note IS NULL OR retired_at IS NOT NULL", name="retire_note"),
        # mỗi item tối đa một ghi chú đang dùng (bấm lưu hai lần cùng lúc không thành hai ghi chú)
        Index(
            "uq_item_notes_active_item",
            "item",
            unique=True,
            postgresql_where=text("retired_at IS NULL"),
        ),
    )

    id: int | None = _id()
    item: str = Field(sa_type=Text)  # mã item trong checklist.yaml, vd "CH-13"
    body: str = Field(sa_type=Text)
    replaces_id: int | None = _fk("item_notes.id", ondelete="RESTRICT", nullable=True)
    created_by: int = _fk("users.id", ondelete="RESTRICT")
    created_at: datetime = _timestamp()
    retired_by: int | None = _fk("users.id", ondelete="RESTRICT", nullable=True)
    retired_at: datetime | None = _optional_timestamp()
    retire_note: str | None = Field(default=None, sa_type=Text)  # bỏ hẳn, không thay bản mới
