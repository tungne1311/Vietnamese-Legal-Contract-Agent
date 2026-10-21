"""Đọc file .pdf / .docx thành các dòng chữ. Không xử lý nội dung pháp lý ở đây."""

import ctypes
import statistics
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import docx
import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from docx.document import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from legal_agent.legal_corpus.text import normalize_line

# PDF có trung bình ít hơn ngần này ký tự/trang coi như bản scan (cần OCR)
MIN_CHARS_PER_PAGE = 200


class ScannedPdfError(Exception):
    """PDF không có lớp chữ (bản scan) — cần OCR."""


@dataclass(frozen=True)
class PdfLine:
    text: str
    size: float | None  # cỡ chữ hiệu dụng; None nếu dòng không có chữ cái


def read_pdf(path: Path) -> list[list[PdfLine]]:
    """Các trang PDF, mỗi trang là danh sách dòng kèm cỡ chữ.

    Dùng pypdfium2: pypdf làm vỡ âm tiết tiếng Việt ("quy ền"), pdfplumber chậm hơn ~30 lần.
    """
    pdf = pdfium.PdfDocument(path)
    try:
        pages = [_page_lines(pdf[i].get_textpage()) for i in range(len(pdf))]
    finally:
        pdf.close()
    total_chars = sum(len(line.text) for page in pages for line in page)
    if total_chars < MIN_CHARS_PER_PAGE * max(len(pages), 1):
        raise ScannedPdfError(f"{path.name}: PDF không có lớp chữ (bản scan), cần OCR")
    return pages


def read_docx(path: Path) -> list[str]:
    """Các đoạn văn và hàng của bảng, đúng thứ tự trong file.

    python-docx không đọc phần chú thích (footnotes.xml) nên không lẫn chú thích vào nội dung.
    """
    document = docx.Document(str(path))
    lines: list[str] = []
    for block in _iter_blocks(document):
        if isinstance(block, Paragraph):
            lines.append(normalize_line(block.text))
        else:
            for row in block.rows:
                cells = [normalize_line(cell.text) for cell in row.cells]
                lines.append(" | ".join(dict.fromkeys(c for c in cells if c)))  # bỏ ô gộp lặp
    return lines


def _page_lines(textpage: pdfium.PdfTextPage) -> list[PdfLine]:
    """Tách trang thành dòng, kèm cỡ chữ hiệu dụng (trung vị theo các chữ cái trong dòng).

    Cỡ chữ lấy từ hệ số co giãn của ma trận văn bản: PDF của Công báo đặt font size = 1 và
    phóng to bằng ma trận, nên FPDFText_GetFontSize luôn trả 1.
    """
    text = textpage.get_text_range()
    if len(text) != textpage.count_chars():  # không ánh xạ được ký tự → bỏ thông tin cỡ chữ
        return [PdfLine(normalize_line(t), None) for t in text.splitlines()]

    lines: list[PdfLine] = []
    chars: list[str] = []
    sizes: list[float] = []
    matrix = pdfium_c.FS_MATRIX()
    for i, ch in enumerate(text + "\n"):
        if ch in "\r\n":
            if chars:
                size = round(statistics.median(sizes), 1) if sizes else None
                lines.append(PdfLine(normalize_line("".join(chars)), size))
                chars, sizes = [], []
            continue
        chars.append(ch)
        if ch.isalpha() and pdfium_c.FPDFText_GetMatrix(textpage.raw, i, ctypes.byref(matrix)):
            sizes.append(abs(matrix.d))
    return lines


def _iter_blocks(document: DocxDocument) -> Iterator[Paragraph | Table]:
    """Duyệt đoạn văn và bảng theo đúng thứ tự xuất hiện trong file."""
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, document)
        elif child.tag.endswith("}tbl"):
            yield Table(child, document)
