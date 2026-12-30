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


class ClauseTopic(BaseModel):
    """Một khoản nói về loại điều khoản khác với loại của Điều chứa nó (tầng 4, việc 5.6)."""

    marker: str | None  # số khoản như in trên hợp đồng ("9.2."); None: đoạn không đánh số
    types: list[str]


class ArticleTypes(BaseModel):
    article: str  # số Điều; phụ lục: "PL1", "PL2"…
    title: str
    clause_types: list[str]  # chủ đề chính của Điều
    method: ClassifyMethod  # nhận ra nhờ tên Điều, nhờ nội dung, hay không nhận ra
    # Chủ đề phụ tìm thấy ở từng đoạn (hợp đồng thật hay gộp nhiều chủ đề vào một Điều):
    also: list[str] = Field(default_factory=list)  # đủ chắc để hỏi checklist của loại đó
    mentioned: list[str] = Field(default_factory=list)  # chỉ đủ để không báo "thiếu điều khoản"
    # Khoản nói về loại khác (tầng 4, việc 5.6) — chỉ thêm câu hỏi, không dùng cho rủi ro "thiếu"
    clauses: list[ClauseTopic] = Field(default_factory=list)

    @property
    def asked_types(self) -> list[str]:
        """Loại điều khoản dùng để chọn câu hỏi checklist cho Điều này."""
        by_clause = [t for c in self.clauses for t in c.types]
        return list(dict.fromkeys([*self.clause_types, *self.also, *by_clause]))


# can_cu: văn bản hết hiệu lực ở phần "Căn cứ" — code tra cited_laws.yaml (việc 5.4)
# ngoai_checklist: rủi ro checklist chưa hỏi, Agent tự nêu rồi tra luật (việc 5.5)
CheckMethod = Literal["missing", "rule", "llm", "can_cu", "ngoai_checklist"]


class Proposal(BaseModel):
    """Đoạn sửa viết riêng cho hợp đồng này — luôn chờ luật sư Chấp nhận / Sửa / Từ chối."""

    kind: Literal["thay", "chen"]  # thay câu đang có / chèn điều khoản còn thiếu
    before: str | None = None  # thay: nguyên văn trong hợp đồng (đã kiểm tra); chen: None
    after: str  # câu thay thế / điều khoản chèn thêm
    note: str = ""  # vì sao sửa như vậy


ILLEGAL = "trai_luat"  # risk_kind của 25 item "trái luật" trong checklist


class Finding(BaseModel):
    """Một đề xuất cho luật sư: rủi ro (finding) hoặc chỗ cần xem xét (needs_review)."""

    item: str  # mã item checklist
    # None: thiếu điều khoản / thông tin các bên / cả hợp đồng; "CC": phần "Căn cứ" (việc 5.4)
    article: str | None = None
    outcome: Literal["finding", "needs_review"] = "finding"
    explanation: str
    method: CheckMethod = "missing"
    severity: str | None = None  # lấy từ checklist, không để LLM tự đặt
    # loại rủi ro của item (taxonomy.yaml risk_kinds); trai_luat: cảnh báo trái luật (việc 5.3)
    risk_kind: str | None = None
    # Nguyên văn trong hợp đồng — ĐÃ KIỂM TRA có trong Điều đó. None với rủi ro kiểu "thiếu".
    quote: str | None = None
    legal_basis: list[str] = Field(default_factory=list)  # "LTM2005#D301"; nguyên văn lấy từ kho
    fix: str | None = None  # hướng sửa chung của checklist — luôn qua luật sư Accept/Reject
    # đoạn sửa viết riêng cho hợp đồng này (bước propose); None thì chỉ có `fix`
    proposal: Proposal | None = None
    # Việc 5.2: chép từ lần rà soát bản trước (phần không đổi) — mã đề xuất cũ; None: tìm lần này
    carried_from: int | None = None


def is_illegal(finding: Finding) -> bool:
    """Cảnh báo trái luật (việc 5.3): rủi ro đã kết luận của item loại `trai_luat`. "Cần xem xét"
    của item đó chưa phải kết luận — chỉ là "có thể trái luật"."""
    return finding.risk_kind == ILLEGAL and finding.outcome == "finding"


PREAMBLE = "CC"  # nhãn "Điều" của phần "Căn cứ" trong đề xuất và khi áp dụng đoạn sửa (việc 5.4)

# Tình trạng một văn bản được viện dẫn ở phần "Căn cứ" (việc 5.4, review/legal_bases.py):
#   con_hieu_luc / het_hieu_luc_mot_phan / het_hieu_luc — tìm thấy trong danh mục
#   sai_so_hieu — số hiệu là của văn bản khác tên
#   chua_co — văn bản nhà nước không có trong danh mục; khong_ro — không ghi số hiệu, năm
BasisStatus = Literal[
    "con_hieu_luc", "het_hieu_luc_mot_phan", "het_hieu_luc", "sai_so_hieu", "chua_co", "khong_ro"
]


class LegalBasis(BaseModel):
    """Một văn bản pháp luật được viện dẫn ở phần "Căn cứ" — kể cả khi không có rủi ro, để luật sư
    biết phần này đã được kiểm những gì."""

    text: str  # như hợp đồng ghi, vd "Bộ luật Dân sự số 33/2005/QH11"
    status: BasisStatus
    code: str | None = None  # mã trong cited_laws.yaml
    label: str | None = None  # tên chuẩn của văn bản tìm được
    replaced_by: str | None = None  # văn bản đang áp dụng thay nó (khi hết hiệu lực)


class ReviewResult(BaseModel):
    profile: ContractProfile
    articles: list[ArticleTypes]
    present_types: list[str]  # loại điều khoản có mặt trong hợp đồng
    findings: list[Finding]
    # văn bản viện dẫn ở phần "Căn cứ" và tình trạng hiệu lực (việc 5.4)
    legal_bases: list[LegalBasis] = Field(default_factory=list)
