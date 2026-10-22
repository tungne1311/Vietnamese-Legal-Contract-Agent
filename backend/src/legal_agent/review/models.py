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
    clause_types: list[str]
    method: ClassifyMethod  # nhận ra nhờ tên Điều, nhờ nội dung, hay không nhận ra


class Finding(BaseModel):
    item: str  # mã item checklist
    article: str | None = None  # None: thiếu điều khoản / thông tin các bên
    outcome: Literal["finding", "needs_review"] = "finding"
    explanation: str


class ReviewResult(BaseModel):
    profile: ContractProfile
    articles: list[ArticleTypes]
    present_types: list[str]  # loại điều khoản có mặt trong hợp đồng
    findings: list[Finding]
