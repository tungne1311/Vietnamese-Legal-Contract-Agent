"""Sinh file .docx từ hợp đồng YAML — bản "giống thật" để thử phần đọc hợp đồng upload."""

from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from legal_agent.contracts.models import ContractArticle, ContractDoc, HeadingStyle

FONT = "Times New Roman"
FONT_SIZE = Pt(13)


def heading(article: ContractArticle, style: HeadingStyle) -> str:
    if style == "dieu_colon_upper":
        return f"ĐIỀU {article.number}: {article.title.upper()}"
    return f"Điều {article.number}. {article.title}"


def render_docx(doc: ContractDoc, path: Path) -> None:
    document = Document()
    _setup(document)

    _line(document, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", bold=True, center=True)
    _line(document, "Độc lập - Tự do - Hạnh phúc", bold=True, center=True)
    _line(document, "———————", center=True)
    _line(document, doc.title, bold=True, center=True, size=Pt(15), space_before=Pt(12))
    if doc.number:
        _line(document, doc.number, italic=True, center=True)
    for basis in doc.preamble:
        _line(document, basis, italic=True)
    if doc.intro:
        _line(document, doc.intro, space_before=Pt(6))

    for party in sorted(doc.parties, key=lambda p: p.role):
        _line(document, party.label, bold=True, space_before=Pt(6))
        _line(document, party.name, bold=True)
        for key, value in party.details:
            _line(document, f"{key}: {value}")
    if doc.lead_in:
        _line(document, doc.lead_in, space_before=Pt(6))

    for article in doc.articles:
        _line(document, heading(article, doc.heading_style), bold=True, space_before=Pt(8))
        for paragraph in article.paragraphs:
            _line(document, paragraph, justify=True)

    _signatures(document, doc)

    for appendix in doc.appendices:
        document.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        _line(document, appendix.title, bold=True, center=True)
        for paragraph in appendix.paragraphs:
            _line(document, paragraph, justify=True)
        if appendix.table:
            _table(document, appendix.table.header, appendix.table.rows)
        for note in appendix.notes:
            _line(document, note, justify=True)

    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


def _setup(document: DocxDocument) -> None:
    style = document.styles["Normal"]
    style.font.name = FONT
    style.font.size = FONT_SIZE
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)  # để Word không đổi font chữ có dấu
    style.paragraph_format.space_after = Pt(3)
    for section in document.sections:
        section.top_margin = section.bottom_margin = Cm(2)
        section.left_margin, section.right_margin = Cm(3), Cm(2)


def _line(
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


def _signatures(document: DocxDocument, doc: ContractDoc) -> None:
    parties = sorted(doc.parties, key=lambda p: p.role)
    table = document.add_table(rows=4, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for col, party in enumerate(parties):
        cells = [table.cell(row, col) for row in range(4)]
        texts = [
            party.signature_title or f"ĐẠI DIỆN BÊN {party.role}",
            "(Ký, ghi rõ họ tên, đóng dấu)"
            if doc.contract_type != "lao_dong"
            else "(Ký, ghi rõ họ tên)",
            "\n\n",
            party.signer or "",
        ]
        for row, (cell, text) in enumerate(zip(cells, texts, strict=True)):
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run = paragraph.add_run(text)
            run.bold = row in (0, 3)
            run.italic = row == 1


def _table(document: DocxDocument, header: list[str], rows: list[list[str]]) -> None:
    table = document.add_table(rows=1, cols=len(header))
    table.style = "Table Grid"
    for cell, text in zip(table.rows[0].cells, header, strict=True):
        cell.paragraphs[0].add_run(text).bold = True
    for row in rows:
        for cell, text in zip(table.add_row().cells, row, strict=True):
            cell.text = text
