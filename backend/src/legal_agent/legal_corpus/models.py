"""Model dữ liệu đầu ra của pipeline xây kho văn bản luật."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class VbplRecord(BaseModel):
    """Thông tin văn bản trên vbpl.vn (từ JSON-LD schema.org/Legislation)."""

    url: str
    name: str
    number: str
    doc_type: str
    issued: date | None = None
    legal_force: str | None = None  # InForce | PartiallyInForce | NotInForce
    legal_force_vi: str | None = None


class Point(BaseModel):
    label: str  # a, b, c, đ...
    text: str


class Clause(BaseModel):
    label: str  # 1, 2, 3...
    text: str
    points: list[Point] = Field(default_factory=list)

    def full_text(self) -> str:
        return "\n".join(
            [f"{self.label}. {self.text}", *(f"{p.label}) {p.text}" for p in self.points)]
        )


class Article(BaseModel):
    number: str  # "301", "4a"
    title: str
    part: str | None = None
    chapter: str | None = None
    chapter_title: str | None = None
    section: str | None = None
    section_title: str | None = None
    subsection: str | None = None  # "Tiểu mục" — chỉ có ở một số bộ luật lớn (vd BLDS)
    subsection_title: str | None = None
    intro: str = ""  # phần nội dung trước khoản 1
    clauses: list[Clause] = Field(default_factory=list)

    @property
    def heading(self) -> str:
        return f"Điều {self.number}. {self.title}".strip()

    def full_text(self) -> str:
        lines = [self.heading]
        if self.intro:
            lines.append(self.intro)
        lines.extend(clause.full_text() for clause in self.clauses)
        return "\n".join(lines)


class LegalDocument(BaseModel):
    """Một văn bản luật đã tách cấu trúc — đầu vào cho bước chunking/Qdrant."""

    code: str  # mã trong legal_sources.yaml, vd LTM2005
    number: str
    title: str
    doc_type: str
    version: str | None = None
    source_url: str | None = None
    source_files: list[str] = Field(default_factory=list)
    issued: date | None = None
    effective: date | None = None
    legal_force: str | None = None
    vbpl_url: str | None = None
    retrieved_at: datetime
    preamble: str = ""
    amended_by: list[str] = Field(default_factory=list)
    articles: list[Article] = Field(default_factory=list)
    closing: str = ""
    footnotes: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class CrawlResult(BaseModel):
    """Một dòng trong báo cáo crawl."""

    code: str
    number: str
    crawled_at: datetime | None = None
    vbpl_url: str | None = None
    legal_force: str | None = None
    consolidated_candidates: list[str] = Field(default_factory=list)
    amendment_candidates: list[str] = Field(default_factory=list)
    text_version: str | None = None
    article_count: int = 0
    output_file: str | None = None
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class LegalChunk(BaseModel):
    """Một "phiếu tra cứu" của kho luật — đơn vị để nhúng vector (embedding) và lưu Qdrant.

    `text` = `heading` (địa chỉ: văn bản › Chương › Mục › Điều) + `body` (nguyên văn).
    Nhúng vector bằng `text`; trích dẫn nguyên văn bằng `body`.
    """

    id: str  # "LTM2005#D301", "LDN2020#D4.1-8", "ND145_2020#D8.2.a-c", "ND_LTTV#PL~1"
    kind: Literal["dieu", "phu_luc"]
    code: str  # mã văn bản trong legal_sources.yaml
    doc_number: str
    doc_title: str
    doc_type: str
    version: str | None = None
    legal_force: str | None = None
    applies_to: list[str] = Field(default_factory=list)  # loại hợp đồng dùng văn bản này
    part: str | None = None
    chapter: str | None = None
    chapter_title: str | None = None
    section: str | None = None
    section_title: str | None = None
    subsection: str | None = None
    subsection_title: str | None = None
    article: str | None = None  # số Điều
    article_title: str | None = None
    clauses: list[str] = Field(default_factory=list)  # rỗng = cả Điều
    points: list[str] = Field(default_factory=list)  # rỗng = mọi điểm của các khoản trên
    citation: str  # cách gọi cho người đọc, vd "khoản 1–8 Điều 4 Luật Doanh nghiệp 59/2020/QH14"
    heading: str
    body: str
    text: str
