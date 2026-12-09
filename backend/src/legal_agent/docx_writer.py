"""Ghi file .docx: hợp đồng đã đọc (ParsedContract) → Word, cho bản đã duyệt (việc 4.3).

Các hàm định dạng (font, lề, đoạn, bảng) dùng chung với hợp đồng thử (contracts/render.py). Bố cục
theo đúng thứ tự mà bộ đọc (contract_reader) tách ra, để đọc lại file này cho ra cùng cấu trúc
(tests/test_docx_writer.py). Không có tracked-changes của Word (ngoài phạm vi theo PRD): đây là bản
sạch đã áp dụng các thay đổi; so sánh xem trên web.
"""

import io
import re

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from legal_agent.contract_reader.models import ParsedArticle, ParsedContract, ParsedParty

FONT = "Times New Roman"
FONT_SIZE = Pt(13)
# Đầu khối ký tên của mỗi bên ("ĐẠI DIỆN BÊN A", "NGƯỜI LAO ĐỘNG")
_SIGNER_RE = re.compile(r"^(ĐẠI DIỆN|NGƯỜI SỬ DỤNG LAO ĐỘNG|NGƯỜI LAO ĐỘNG|BÊN [AB]\b)")
# Bộ đọc chỉ coi một bảng là khối ký tên khi có ô như thế này (structure._Parser.table)
_SIGNATURE_CELL_RE = re.compile(r"^(ĐẠI DIỆN\b|\(Ký\b|NGƯỜI SỬ DỤNG LAO ĐỘNG)")


# --- Định dạng dùng chung ------------------------------------------------------------------


def setup_document(document: DocxDocument) -> None:
    style = document.styles["Normal"]
    style.font.name = FONT
    style.font.size = FONT_SIZE
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)  # để Word không đổi font chữ có dấu
    style.paragraph_format.space_after = Pt(3)
    for section in document.sections:
        section.top_margin = section.bottom_margin = Cm(2)
        section.left_margin, section.right_margin = Cm(3), Cm(2)


def add_line(
    document: DocxDocument,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    center: bool = False,
    justify: bool = False,
    size: Pt | None = None,
    space_before: Pt | None = None,
) -> None:
    paragraph = document.add_paragraph()
    run = paragraph.add_run(text)
    run.bold, run.italic = bold, italic
    if size:
        run.font.size = size
    if center:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    elif justify:
        paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    if space_before is not None:
        paragraph.paragraph_format.space_before = space_before


def add_table(document: DocxDocument, rows: list[list[str]], *, bold_first_row: bool) -> None:
    width = max((len(row) for row in rows), default=0)
    if not width:
        return
    table = document.add_table(rows=0, cols=width)
    table.style = "Table Grid"
    for index, row in enumerate(rows):
        cells = table.add_row().cells
        for cell, text in zip(cells, row, strict=False):
            cell.paragraphs[0].add_run(text).bold = bold_first_row and index == 0


def page_break(document: DocxDocument) -> None:
    document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# --- Hợp đồng đã đọc → .docx ---------------------------------------------------------------


def article_heading(article: ParsedArticle) -> str:
    # Không có tên Điều: viết HOA để bộ đọc vẫn nhận ra tiêu đề ("ĐIỀU 5")
    return f"Điều {article.number}. {article.title}" if article.title else f"ĐIỀU {article.number}"


def contract_docx(contract: ParsedContract) -> bytes:
    document = Document()
    setup_document(document)
    properties = document.core_properties
    properties.author = properties.last_modified_by = ""  # mặc định ghi "python-docx"
    properties.title = contract.title or ""
    properties.comments = ""

    add_line(document, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", bold=True, center=True)
    add_line(document, "Độc lập - Tự do - Hạnh phúc", bold=True, center=True)
    add_line(document, "———————", center=True)
    if contract.title:
        add_line(document, contract.title, bold=True, center=True, size=Pt(15), space_before=Pt(12))
    if contract.number:
        add_line(document, contract.number, italic=True, center=True)
    for basis in contract.preamble:
        add_line(document, basis, italic=True)
    if contract.intro:
        add_line(document, contract.intro, space_before=Pt(6))
    for party in contract.parties:
        _party(document, party)
    if contract.lead_in:
        add_line(document, contract.lead_in, space_before=Pt(6))

    for article in contract.articles:
        add_line(document, article_heading(article), bold=True, space_before=Pt(8))
        for line in article.lines:
            add_line(document, line, justify=True)
        for table in article.tables:
            add_table(document, table, bold_first_row=False)

    _signature(document, contract.signature)

    for appendix in contract.appendices:
        page_break(document)
        add_line(document, appendix.title, bold=True, center=True)
        for line in appendix.lines:
            add_line(document, line, justify=True)
        for table in appendix.tables:
            add_table(document, table, bold_first_row=True)

    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _party(document: DocxDocument, party: ParsedParty) -> None:
    if party.name and ":" not in party.label:
        add_line(document, f"{party.label}: {party.name}", bold=True, space_before=Pt(6))
    else:  # nhãn đã có dấu ":" (tên ở dòng sau) hoặc chưa đọc được tên
        add_line(document, party.label, bold=True, space_before=Pt(6))
        if party.name:
            add_line(document, party.name, bold=True)
    for key, value in party.details:
        add_line(document, f"{key}: {value}" if key else value)


def _signature(document: DocxDocument, lines: list[str]) -> None:
    """Khối ký tên. Bộ đọc trải bảng ký tên thành các dòng theo từng hàng, từng ô; dựng lại bảng
    hai cột khi nhận ra cách trải đó, không thì để từng dòng ở giữa trang."""
    if not lines:
        return
    heads = [i for i, line in enumerate(lines) if line.isupper() and _SIGNER_RE.match(line)]
    rows: list[list[str]] | None = None
    if heads[:2] == [0, 1] and len(lines) % 2 == 0:  # hàng nào cũng hai ô, mỗi ô một dòng
        rows = [lines[i : i + 2] for i in range(0, len(lines), 2)]
    elif len(heads) == 2 and heads[0] == 0:  # một hàng, mỗi ô nhiều dòng
        rows = [["\n".join(lines[: heads[1]]), "\n".join(lines[heads[1] :])]]
    if rows and not any(
        _SIGNATURE_CELL_RE.match(" ".join(cell.split())) for row in rows for cell in row
    ):
        rows = None  # bộ đọc sẽ không coi bảng này là khối ký tên
    if rows is None:
        for line in lines:
            add_line(document, line, bold=bool(_SIGNER_RE.match(line)), center=True)
        return
    add_line(document, "", space_before=Pt(12))
    table = document.add_table(rows=0, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for row in rows:
        for cell, text in zip(table.add_row().cells, row, strict=False):
            for index, line in enumerate(text.split("\n")):
                paragraph = cell.paragraphs[0] if index == 0 else cell.add_paragraph()
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run = paragraph.add_run(line)
                run.bold = bool(_SIGNER_RE.match(line)) and line.isupper()
                run.italic = line.startswith("(")
