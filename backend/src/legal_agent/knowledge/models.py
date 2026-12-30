"""Model cho các file tri thức trong data/knowledge/.

Model chỉ kiểm tra HÌNH DẠNG của từng file (trường bắt buộc, kiểu dữ liệu, không có
trường lạ). Kiểm tra CHÉO giữa các file nằm ở validation.py.
"""

from datetime import date
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- taxonomy.yaml --------------------------------------------------------------


class ContractType(_Strict):
    name: str
    default_x_role: str
    main_laws: list[str]


class ClauseType(_Strict):
    code: str
    name: str
    description: str
    aliases: list[str]
    # Cụm từ ngắn hay gặp trong TÊN Điều → nhận diện loại điều khoản (review/classify.py)
    keywords: list[str] = []
    contract_types: list[str]
    mandatory_for: list[str]


class RuleGroup(_Strict):
    """Một cách chia nhóm để chọn ngưỡng (`value_by` của rule): tên hiển thị của nó và các nhóm."""

    label: str  # "điều kiện làm việc"
    values: dict[str, str]  # mã nhóm → tên, vd binh_thuong → "điều kiện bình thường"


class Taxonomy(_Strict):
    version: str
    status: str
    contract_types: dict[str, ContractType]
    x_roles: dict[str, str]
    conditions: dict[str, str]
    severity_levels: dict[str, str]
    risk_kinds: dict[str, str]
    check_methods: dict[str, str]
    units: dict[str, str]
    rule_groups: dict[str, RuleGroup] = {}
    clause_types: list[ClauseType]


class ReviewInfo(_Strict):
    """Thông tin lần rà soát gần nhất của một file tri thức."""

    date: date
    reviewer: str
    method: str
    pending: str | None = None


# --- checklist.yaml -------------------------------------------------------------


class GroupIfFound(_Strict):
    """Phần đang xét có con số cho đại lượng `extract` thì giá trị của điều kiện này thuộc nhóm
    `group`, LLM chọn nhóm nào cũng vậy."""

    extract: str
    group: str


class RuleCondition(_Strict):
    extract: str
    unit: str  # mã trong taxonomy.units, vd ngay vs ngay_lam_viec
    op: Literal[">", ">=", "<", "<=", "=="]
    value: float | None = None
    value_by: str | None = None
    values: dict[str, float | None] | None = None
    # Chưa biết nhóm mà con số cho cùng kết luận ở mọi nhóm thì kết luận luôn. Tắt khi các nhóm
    # đo từ mốc khác nhau, không so chung được
    decide_without_group: bool = True
    # Ngưỡng chỉ là CẬN của mức luật thật: vượt ngưỡng thì chắc chắn rủi ro, chưa vượt thì chưa
    # chắc đạt → "cần xem xét", lý do là câu này. Vd hàng có bảo hành, khiếu nại tính từ ngày giao:
    # luật cho tới (thời hạn bảo hành + 03 tháng), nên ≤ 03 tháng chắc chắn ngắn hơn luật.
    review_if_within: str | None = None
    # Nhóm suy ra từ đại lượng khác: hợp đồng đã có mốc riêng "kể từ ngày hết bảo hành" (cho hàng
    # có bảo hành) thì mức "kể từ ngày giao hàng" là của hàng KHÔNG bảo hành (MB-04)
    group_if_found: GroupIfFound | None = None

    @model_validator(mode="after")
    def _needs_threshold(self) -> Self:
        if self.value is None and self.values is None:
            raise ValueError("rule cần 'value' hoặc 'values'")
        return self


class Approval(_Strict):
    """Phê duyệt chính sách nội bộ (item không có căn cứ luật để đối chiếu)."""

    by: str
    date: date
    rationale: str


class ChecklistItem(_Strict):
    id: str
    clause_type: str
    contract_types: list[str]
    condition: str | None = None
    x_role: str = "any"
    risk_kind: str
    check_method: str
    severity: str
    question: str
    rule: RuleCondition | list[RuleCondition] | None = None
    scope: Literal["clause", "whole_contract"] = "clause"
    legal_basis: list[str]
    fix: str
    note: str | None = None
    verified: bool  # căn cứ luật đã được đối chiếu với nguyên văn
    approval: Approval | None = None  # chính sách nội bộ đã được phê duyệt

    @property
    def is_policy(self) -> bool:
        """Item chính sách/thông lệ: không có điều luật nào để đối chiếu. Item `can_cu` (việc 5.4)
        không ghi legal_basis vì căn cứ của từng đề xuất là câu bãi bỏ văn bản cũ trong
        cited_laws.yaml (`ended_by`), được đối chiếu bằng `legal-agent knowledge validate`; item
        `ngoai_checklist` (việc 5.5) cũng vậy: căn cứ là điều luật Agent tìm được cho từng vấn
        đề, code kiểm có nguyên văn trong kho trước khi lưu."""
        return not self.legal_basis and self.check_method not in ("can_cu", "ngoai_checklist")

    @property
    def is_settled(self) -> bool:
        """Đã chốt: căn cứ luật đã đối chiếu, hoặc chính sách đã được phê duyệt."""
        return self.approval is not None if self.is_policy else self.verified

    @property
    def rules(self) -> list[RuleCondition]:
        if self.rule is None:
            return []
        return self.rule if isinstance(self.rule, list) else [self.rule]


class Checklist(_Strict):
    version: str
    review: ReviewInfo | None = None
    items: list[ChecklistItem]


# --- legal_sources.yaml ---------------------------------------------------------


class TextSource(_Strict):
    congbao: str | None = None
    file: str | None = None
    version: str | None = None

    @model_validator(mode="after")
    def _exactly_one_location(self) -> Self:
        if (self.congbao is None) == (self.file is None):
            raise ValueError("text_source cần đúng một trong hai: 'congbao' hoặc 'file'")
        return self


class LegalSource(_Strict):
    title: str
    doc_type: str
    number: str
    effective_from: date | None = None
    text_source: TextSource | None = None
    note: str | None = None
    verified: bool


class LegalSources(_Strict):
    review: ReviewInfo | None = None
    sources: dict[str, LegalSource]


# --- cited_laws.yaml + cited_laws_vbpl.json (việc 5.4) ----------------------------------

# Loại văn bản hay được gọi bằng tên + năm ("Bộ luật Dân sự năm 2015") — các loại khác gọi bằng số
NAMED_TYPES = ("Bộ luật", "Luật", "Pháp lệnh")
NO_NUMBER = (
    "Không số"  # số hiệu vbpl.vn ghi cho văn bản cũ không đánh số (vd Bộ luật Lao động 1994)
)
IN_FORCE = ("InForce", "PartiallyInForce")  # legislationLegalForce của vbpl.vn: còn áp dụng
NOT_IN_FORCE = "NotInForce"


class CitedLaw(_Strict):
    """Một văn bản hay được viện dẫn ở phần "Căn cứ" của hợp đồng.

    Tình trạng hiệu lực và ngày ban hành KHÔNG ghi ở đây: lấy từ vbpl.vn bằng
    `legal-agent corpus status` (cited_laws_vbpl.json)."""

    number: str  # số hiệu như vbpl.vn; "Không số" với văn bản cũ không đánh số
    doc_type: str  # Bộ luật | Luật | Pháp lệnh | Nghị định | Thông tư (= legislationType)
    name: str  # Bộ luật / Luật / Pháp lệnh: tên ("Bộ luật Dân sự"); văn bản khác: loại văn bản
    vbpl: str  # trang văn bản trên vbpl.vn
    issuer: str | None = None  # cơ quan ban hành (Nghị định, Thông tư) — để viết đoạn sửa
    about: str | None = None  # trích yếu (Nghị định, Thông tư), vd "quy định mức lương tối thiểu…"
    replaced_by: str | None = None  # mã văn bản đang áp dụng thay cho văn bản này
    ended_by: str | None = None  # Điều/khoản trong kho luật ghi văn bản này hết hiệu lực
    ended_on: date | None = None  # ngày hết hiệu lực theo `ended_by`
    other_numbers: list[str] = []  # số hiệu khác hay gặp (vd văn bản gốc ghi nhầm số)
    note: str | None = None


class CitedLaws(_Strict):
    review: ReviewInfo | None = None
    documents: dict[str, CitedLaw]  # mã → văn bản; mã trùng legal_sources.yaml nếu kho có toàn văn


class VbplStatus(_Strict):
    """Khối JSON-LD schema.org/Legislation trên trang văn bản của vbpl.vn."""

    url: str
    name: str
    number: str
    doc_type: str
    issued: date | None = None
    legal_force: str | None = None  # InForce | PartiallyInForce | NotInForce
    legal_force_vi: str | None = None
    # ngày lấy văn bản này; None: cùng ngày `VbplStatuses.checked` (tệp lấy một lượt)
    checked: date | None = None


class VbplStatuses(_Strict):
    checked: date  # ngày chạy `corpus status` gần nhất
    documents: dict[str, VbplStatus] = {}  # mã trong cited_laws.yaml → tình trạng


# --- style.yaml (việc 6.3) -----------------------------------------------------------

# Cách đánh số khoản: "9.1." (số Điều rồi số khoản) / "1." / "(1)"
NumberStyle = Literal["dieu_khoan", "khoan", "ngoac"]


class XTypeStyle(_Strict):
    """Quy ước của X cho một loại hợp đồng X tự soạn."""

    x: str  # cách X tự gọi mình trong thân hợp đồng, vd "Bên A"
    other: str  # cách gọi bên kia, vd "Bên B"
    x_label: str  # tên vai trò của X ở nhãn các bên, vd "Bên sử dụng dịch vụ"
    other_label: str
    currency: str  # đơn vị viết sau số tiền, vd "VNĐ" (lương trong hợp đồng lao động: "đồng")


class XStyle(_Strict):
    """Quy ước văn phong của X — bộ nhớ tổ chức: X tự soạn hợp đồng thì viết thế nào.
    `legal-agent knowledge validate` kiểm khớp với hợp đồng mẫu của X (review/style.py)."""

    version: str
    review: ReviewInfo | None = None
    numbering: NumberStyle  # đánh số khoản
    points: Literal["(a)", "a)"]  # đánh điểm trong khoản
    blank: str  # ô để trống chờ điền, vd "[●]"
    contract_types: dict[str, XTypeStyle]  # loại hợp đồng → cách gọi các bên, đơn vị tiền
