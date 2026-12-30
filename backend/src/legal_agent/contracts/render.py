"""Sinh file .docx từ hợp đồng YAML — bản "giống thật" để thử phần đọc hợp đồng upload; cũng là
file Word của dự thảo soạn từ mẫu (việc 6.4, drafting/)."""

import io
from pathlib import Path

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from legal_agent.contracts.models import ContractArticle, ContractDoc, HeadingStyle
from legal_agent.docx_writer import add_line as _line
from legal_agent.docx_writer import add_table, page_break, setup_document


def heading(article: ContractArticle, style: HeadingStyle) -> str:
    if style == "dieu_colon_upper":
        return f"ĐIỀU {article.number}: {article.title.upper()}"
    return f"Điều {article.number}. {article.title}"


def render_docx(doc: ContractDoc, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _document(doc).save(path)


def docx_bytes(doc: ContractDoc) -> bytes:
    buffer = io.BytesIO()
    _document(doc).save(buffer)
    return buffer.getvalue()


def _document(doc: ContractDoc) -> DocxDocument:
    document = Document()
    setup_document(document)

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
        page_break(document)
        _line(document, appendix.title, bold=True, center=True)
        for paragraph in appendix.paragraphs:
            _line(document, paragraph, justify=True)
        if appendix.table:
            add_table(document, [appendix.table.header, *appendix.table.rows], bold_first_row=True)
        for note in appendix.notes:
            _line(document, note, justify=True)
    return document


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
