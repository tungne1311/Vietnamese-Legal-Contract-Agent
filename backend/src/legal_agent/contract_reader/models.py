"""Kết quả đọc một hợp đồng upload: các bên → Điều → khoản → điểm, phụ lục."""

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# --- Đầu vào của bộ tách cấu trúc: dòng chữ và bảng, theo đúng thứ tự trong file ---------


@dataclass(frozen=True)
class Line:
    text: str


@dataclass(frozen=True)
class TableBlock:
    rows: list[list[str]] = field(default_factory=list)


@dataclass(frozen=True)
class ReaderNote:
    """Ghi chú của bộ đọc file, không phải chữ hợp đồng (vd. bản scan mờ) → thành cảnh báo."""

    text: str


Block = Line | TableBlock | ReaderNote


@dataclass
class OcrText:
    """Kết quả OCR: các dòng chữ theo thứ tự đọc và độ tin cậy (0–1) của từng dòng."""

    lines: list[str]
    confidences: list[float] | None = None  # cùng thứ tự với lines; None = không có điểm


# --- Kết quả --------------------------------------------------------------------------


class _Parsed(BaseModel):
    # Trường có mặc định luôn có mặt khi API trả về → OpenAPI ghi là bắt buộc (kiểu TypeScript
    # sinh cho giao diện không phải đoán trường nào có thể thiếu — docs/api-client.md)
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class ParsedPoint(_Parsed):
    label: str  # "a", "b", "đ"
    text: str


class ParsedClause(_Parsed):
    """Một khoản. Đoạn không đánh số (vd câu dẫn trước các điểm) là khoản có label None."""

    label: str | None  # số khoản: "2" cho cả "2." lẫn "9.2."
    marker: str | None = None  # đánh số như in trên hợp đồng: "9.2.", "2.", "(2)"
    text: str
    points: list[ParsedPoint] = Field(default_factory=list)


class ParsedArticle(_Parsed):
    number: str
    title: str
    lines: list[str]  # nguyên văn mọi đoạn của Điều (không gồm dòng tiêu đề), đúng thứ tự
    clauses: list[ParsedClause] = Field(default_factory=list)
    tables: list[list[list[str]]] = Field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


class ParsedParty(_Parsed):
    role: Literal["A", "B"]
    label: str
    name: str
    details: list[tuple[str, str]] = Field(default_factory=list)
    is_x: bool = False  # bên này là X (theo mã số thuế hoặc tên)


class ParsedAppendix(_Parsed):
    title: str
    lines: list[str] = Field(default_factory=list)
    tables: list[list[list[str]]] = Field(default_factory=list)


class ParsedContract(_Parsed):
    source: str  # tên file
    source_format: Literal["docx", "pdf", "ocr"]
    title: str | None = None
    number: str | None = None
    preamble: list[str] = Field(default_factory=list)
    intro: str | None = None
    parties: list[ParsedParty] = Field(default_factory=list)
    lead_in: str | None = None
    articles: list[ParsedArticle] = Field(default_factory=list)
    appendices: list[ParsedAppendix] = Field(default_factory=list)
    # Khối ký tên cuối hợp đồng ("ĐẠI DIỆN BÊN A", chức danh, họ tên) — nơi hợp đồng thật hay
    # ghi chức danh người ký. Con dấu và chữ ký tay không đọc được.
    signature: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

    @property
    def x_party(self) -> str | None:
        """X là Bên A hay Bên B (None nếu không nhận ra)."""
        roles = [p.role for p in self.parties if p.is_x]
        return roles[0] if len(roles) == 1 else None

    def article(self, number: str) -> ParsedArticle | None:
        return next((a for a in self.articles if a.number == number), None)

    def with_x_party(self, role: Literal["A", "B"]) -> "ParsedContract":
        """Bản sao coi bên `role` là X — cho hợp đồng không nhận ra X (vd hợp đồng thật)."""
        parties = [p.model_copy(update={"is_x": p.role == role}) for p in self.parties]
        return self.model_copy(update={"parties": parties})
