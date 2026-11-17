"""Kết quả rà soát: hồ sơ hợp đồng (Plan), loại điều khoản của từng Điều, các rủi ro tìm thấy."""

from typing import Literal

from pydantic import BaseModel, Field

ClassifyMethod = Literal["title", "content", "none"]


class ContractProfile(BaseModel):
    """Ba điều quyết định item checklist nào áp dụng — kèm lý do để người duyệt kiểm tra."""

    contract_type: str | None  # mua_ban_hang_hoa | dich_vu | lao_dong (taxonomy)
    x_role: str | None  # ben_mua | ben_ban | nsdld
    condition: Literal["thuong_mai", "dan_su"] | None  # None với hợp đồng lao động
    reasons: list[str] = Field(default_factory=list)


class ArticleTypes(BaseModel):
    article: str  # số Điều; phụ lục: "PL1", "PL2"…
    title: str
    clause_types: list[str]  # chủ đề chính của Điều
    method: ClassifyMethod  # nhận ra nhờ tên Điều, nhờ nội dung, hay không nhận ra
    # Chủ đề phụ tìm thấy ở từng đoạn (hợp đồng thật hay gộp nhiều chủ đề vào một Điều):
    also: list[str] = Field(default_factory=list)  # đủ chắc để hỏi checklist của loại đó
    mentioned: list[str] = Field(default_factory=list)  # chỉ đủ để không báo "thiếu điều khoản"

    @property
    def asked_types(self) -> list[str]:
        """Loại điều khoản dùng để chọn câu hỏi checklist cho Điều này."""
        return [*self.clause_types, *self.also]


CheckMethod = Literal["missing", "rule", "llm"]


class Finding(BaseModel):
    """Một đề xuất cho luật sư: rủi ro (finding) hoặc chỗ cần xem xét (needs_review)."""

    item: str  # mã item checklist
    article: str | None = None  # None: thiếu điều khoản / thông tin các bên / cả hợp đồng
    outcome: Literal["finding", "needs_review"] = "finding"
    explanation: str
    method: CheckMethod = "missing"
    severity: str | None = None  # lấy từ checklist, không để LLM tự đặt
    # Nguyên văn trong hợp đồng — ĐÃ KIỂM TRA có trong Điều đó. None với rủi ro kiểu "thiếu".
    quote: str | None = None
    legal_basis: list[str] = Field(default_factory=list)  # "LTM2005#D301"; nguyên văn lấy từ kho
    fix: str | None = None  # đoạn sửa đề xuất — luôn qua luật sư Accept/Reject


class ReviewResult(BaseModel):
    profile: ContractProfile
    articles: list[ArticleTypes]
    present_types: list[str]  # loại điều khoản có mặt trong hợp đồng
    findings: list[Finding]
