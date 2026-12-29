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
        """Item chính sách/thông lệ: không có điều luật nào để đối chiếu."""
        return not self.legal_basis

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
