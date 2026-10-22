"""Model cho hợp đồng mẫu và hợp đồng thử trong data/contracts/.

Mỗi hợp đồng là một file YAML: nội dung (các bên, các Điều, phụ lục) + nhãn đáp án.
Model chỉ kiểm tra HÌNH DẠNG; kiểm tra chéo với taxonomy/checklist nằm ở validation.py.
Xem quy ước chi tiết: docs/contracts.md.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# mau_x         hợp đồng mẫu chuẩn của X
# sua_mau_x     đối tác nhận mẫu của X rồi sửa một số điều khoản (bản redline)
# doi_tac_soan  hợp đồng do đối tác soạn theo mẫu của họ (cấu trúc, câu chữ khác hẳn)
# noi_bo_soan   do một đơn vị của X tự soạn (vd chi nhánh soạn HĐLĐ theo mẫu cũ)
Scenario = Literal["mau_x", "sua_mau_x", "doi_tac_soan", "noi_bo_soan"]
# "dieu_dot":  "Điều 5. Phạt vi phạm"      "dieu_colon_upper": "ĐIỀU 5: PHẠT VI PHẠM"
HeadingStyle = Literal["dieu_dot", "dieu_colon_upper"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Party(_Strict):
    role: Literal["A", "B"]
    label: str  # dòng tiêu đề, vd "BÊN MUA (sau đây gọi là “Bên A”)"
    name: str
    details: list[tuple[str, str]] = Field(default_factory=list)  # [("Mã số doanh nghiệp", "…")]
    signature_title: str | None = None  # khối chữ ký; mặc định "ĐẠI DIỆN BÊN A/B"
    signer: str | None = None  # họ tên người ký, in dưới khối chữ ký


class ContractArticle(_Strict):
    number: str  # số Điều như in trên hợp đồng: "1", "2", "7a"
    title: str
    clause_types: list[str]  # mã loại điều khoản (taxonomy.yaml) mà Điều này chứa
    paragraphs: list[str]  # mỗi phần tử một đoạn, giữ nguyên số khoản/điểm ("1.", "a)", "5.2.")

    @property
    def text(self) -> str:
        return "\n".join(self.paragraphs)


class Table(_Strict):
    header: list[str]
    rows: list[list[str]]


class Appendix(_Strict):
    title: str
    clause_types: list[str] = Field(default_factory=list)
    paragraphs: list[str] = Field(default_factory=list)  # trước bảng
    table: Table | None = None
    notes: list[str] = Field(default_factory=list)  # sau bảng

    @property
    def text(self) -> str:
        rows = [
            " | ".join(r) for r in ([self.table.header, *self.table.rows] if self.table else [])
        ]
        return "\n".join([*self.paragraphs, *rows, *self.notes])


class ExpectedFinding(_Strict):
    """Một rủi ro được cài vào hợp đồng thử — Agent phải phát hiện."""

    item: str  # mã item checklist, vd "CH-13"
    # Điều chứa rủi ro; None khi rủi ro là THIẾU điều khoản, nằm ở phần thông tin các bên,
    # hoặc phải đọc toàn hợp đồng (item scope whole_contract)
    article: str | None = None
    quote: str | None = None  # trích nguyên văn đoạn thể hiện rủi ro (phải có trong Điều đó)
    # needs_review: Agent nên báo "cần xem xét" (thiếu dữ kiện để kết luận chắc chắn)
    outcome: Literal["finding", "needs_review"] = "finding"
    note: str  # vì sao là rủi ro, kèm con số cụ thể nếu có
    # Item khác mô tả CÙNG vấn đề này — Agent báo bằng item đó cũng được tính là đúng
    accept_also: list[str] = Field(default_factory=list)


class NotExpected(_Strict):
    """Bẫy: chỗ Agent dễ báo nhầm nhưng KHÔNG phải rủi ro."""

    item: str
    article: str | None = None
    reason: str


class ContractDoc(_Strict):
    id: str  # = tên file; vd "MAU-MB" (mẫu), "HD-MB-03" (hợp đồng thử)
    kind: Literal["template", "test"]
    contract_type: str  # taxonomy.contract_types
    scenario: Scenario
    summary: str  # một câu mô tả tình huống
    condition: Literal["thuong_mai", "dan_su"] | None = None  # None với hợp đồng lao động
    x_party: Literal["A", "B"]  # X là Bên A hay Bên B
    x_role: str  # taxonomy.x_roles (không dùng "any")
    heading_style: HeadingStyle = "dieu_dot"

    title: str  # "HỢP ĐỒNG MUA BÁN HÀNG HÓA"
    number: str | None = None  # "Số: 15/2026/HĐMB/X-MA"
    preamble: list[str] = Field(default_factory=list)  # các dòng "Căn cứ …"
    intro: str | None = None  # "Hôm nay, ngày …, tại …, chúng tôi gồm:"
    parties: list[Party]
    lead_in: str | None = None  # "Hai Bên thống nhất ký kết … với các điều khoản sau:"
    articles: list[ContractArticle]
    appendices: list[Appendix] = Field(default_factory=list)

    expected: list[ExpectedFinding] = Field(default_factory=list)
    not_expected: list[NotExpected] = Field(default_factory=list)

    def article(self, number: str) -> ContractArticle | None:
        return next((a for a in self.articles if a.number == number), None)

    def party(self, role: str) -> Party:
        return next(p for p in self.parties if p.role == role)

    @property
    def clause_types(self) -> set[str]:
        """Loại điều khoản có mặt; phần thông tin các bên luôn là `chu_the`."""
        present = {"chu_the"}
        for part in [*self.articles, *self.appendices]:
            present.update(part.clause_types)
        return present
