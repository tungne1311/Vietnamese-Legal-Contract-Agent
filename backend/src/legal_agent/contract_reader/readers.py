"""Đọc file hợp đồng thành dòng chữ + bảng, rồi tách cấu trúc.

.docx        đọc trên máy (đoạn văn và bảng, đúng thứ tự)
.pdf có chữ  đọc trên máy (pypdfium2), nối lại các dòng bị ngắt do khổ giấy
.pdf scan, ảnh   cần OCR (Google Document AI — xem ocr.py): nội dung được GỬI RA NGOÀI
.doc         định dạng Word cũ: yêu cầu lưu lại thành .docx
"""

import re
import statistics
import unicodedata
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Protocol

import docx
import pypdfium2 as pdfium
from docx.document import Document as DocxDocument
from docx.table import Table
from docx.text.paragraph import Paragraph

from legal_agent.contract_reader.models import (
    Block,
    Line,
    OcrText,
    ParsedContract,
    ReaderNote,
    TableBlock,
)
from legal_agent.contract_reader.structure import (
    is_article_heading,
    parse_contract,
    starts_block,
)
from legal_agent.legal_corpus.text import normalize_line

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".tif", ".tiff"}
# PDF có trung bình ít hơn ngần này ký tự/trang coi như bản scan (cần OCR)
MIN_CHARS_PER_PAGE = 200
# Lớp chữ có dưới 5% chữ cái mang dấu tiếng Việt → coi là nhận dạng hỏng, phải OCR lại.
# Chỉ xét khi đủ chữ để thống kê (tránh trang chỉ có số, bảng).
MIN_VIETNAMESE_MARK_RATIO = 0.05
MIN_LETTERS_FOR_LANGUAGE_CHECK = 500
_SENTENCE_END = (".", ";", ":", "!", "?")
# Dòng thông tin ở phần các bên: tên mục ngắn rồi dấu hai chấm ("Văn phòng giao dịch: …")
_HEADER_DETAIL_RE = re.compile(r"^[^:]{2,40}:\s")
# Chữ Hy Lạp / Kirin trông giống hệt chữ Latin — OCR hay đọc nhầm chữ in hoa ("MINH" → "ΜΙΝΗ")
_LOOKALIKE_FROM = "ΑΒΕΖΗΙΚΜΝΟΡΤΥΧοАВЕКМНОРСТХаеорсху"
_LOOKALIKES = str.maketrans(_LOOKALIKE_FROM, "ABEZHIKMNOPTYXoABEKMHOPCTXaeopcxy")
_LOOKALIKE_CHARS = set(_LOOKALIKE_FROM)
_LOOKALIKE_WORD_RE = re.compile(r"\S+")
# Gộp dòng PDF — tỷ lệ so với độ dài một dòng kín khổ (`_full_width`):
# (đo trên 35 hợp đồng thử xuất PDF bằng Word: chia đoạn đúng 99,7% — docs/contract-reader.md)
WRAPPED_LINE = 0.75  # dòng dài cỡ này mà không có dấu câu ở cuối → bị ngắt giữa đoạn
FULL_LINE = 0.9  # dòng gần kín khổ → bị ngắt kể cả khi câu kết thúc đúng cuối dòng
LONG_LINE = 0.5  # chỉ dòng dài từ nửa dòng dài nhất trở lên mới dùng để ước độ dài dòng kín khổ


class ContractReadError(Exception):
    """Không đọc được file hợp đồng."""


class ScannedDocumentError(ContractReadError):
    """File là bản scan/ảnh nhưng chưa cấu hình OCR."""


class OcrEngine(Protocol):
    def read(self, path: Path) -> OcrText:
        """Các dòng chữ nhận dạng được, theo thứ tự đọc (sẽ được gộp thành đoạn bằng reflow)."""
        ...


# Cảnh báo bản scan mờ (việc 7.3). Document AI chấm độ tin cậy 0–1 cho từng dòng; dòng dưới
# UNSURE_LINE là "không chắc". Hiệu chỉnh trên 35 hợp đồng thử, mỗi hợp đồng một bản scan rõ và một
# bản scan mờ (chữ nhòe, nhiễu, JPEG nén mạnh): bản rõ có tối đa 16% dòng không chắc (trung vị 4%),
# bản mờ tối thiểu 52% (trung vị 58%) → ngưỡng 30% tách hết, mỗi phía còn dư xa. Bản mờ cứ khoảng
# 200 ký tự sai 1, hay rơi vào dấu tiếng Việt, tên riêng, mã số ("CỔ PHẦN" → "CÓ PHẦN", "HĐLĐ" →
# "HDLD"). Lấy dòng dưới 0,9 thì hai loại chồng lên nhau (bản rõ tới 13%, bản mờ từ 9%).
UNSURE_LINE = 0.93
BLURRY_SHARE = 0.3
BLURRY_WARNING = "Bản scan có vẻ mờ"


def ocr_quality_warning(text: OcrText) -> str | None:
    """Cảnh báo khi nhiều dòng OCR không chắc chắn; None nếu bản scan đủ rõ hoặc không có điểm."""
    if not text.confidences:
        return None
    share = sum(c < UNSURE_LINE for c in text.confidences) / len(text.confidences)
    if share < BLURRY_SHARE:
        return None
    return (
        f"{BLURRY_WARNING}: OCR không chắc chắn ở {share:.0%} số dòng — tên, số tiền, ngày tháng"
        " có thể bị đọc sai; hãy đối chiếu với bản gốc hoặc tải lên bản scan rõ hơn"
    )


def read_contract(
    path: Path,
    *,
    ocr: OcrEngine | None = None,
    x_tax_codes: Sequence[str] = (),
    x_name_pattern: str | None = None,
) -> ParsedContract:
    blocks, source_format = read_blocks(path, ocr=ocr)
    return parse_contract(
        blocks,
        source=path.name,
        source_format=source_format,
        x_tax_codes=x_tax_codes,
        x_name_pattern=x_name_pattern,
    )


def read_blocks(path: Path, *, ocr: OcrEngine | None = None) -> tuple[list[Block], str]:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx_blocks(path), "docx"
    if suffix == ".doc":
        raise ContractReadError(f"{path.name}: định dạng .doc cũ — mở bằng Word và lưu thành .docx")
    if suffix == ".pdf":
        try:
            return read_pdf_blocks(path), "pdf"
        except ScannedDocumentError:
            if ocr is None:
                raise
            return _ocr_blocks(ocr, path), "ocr"
    if suffix in IMAGE_SUFFIXES:
        if ocr is None:
            raise ScannedDocumentError(f"{path.name}: file ảnh cần OCR — chưa cấu hình Document AI")
        return _ocr_blocks(ocr, path), "ocr"
    raise ContractReadError(f"{path.name}: chưa hỗ trợ định dạng {suffix or '(không có đuôi)'}")


def clean_ocr_lines(lines: list[str]) -> list[str]:
    """Sửa lỗi ký tự hay gặp của OCR: chữ Hy Lạp/Kirin giống hệt chữ Latin ("MINH" → "ΜΙΝΗ"),
    "Ð" thay cho "Đ".

    Chỉ áp dụng khi cả văn bản chủ yếu là chữ Latin (hợp đồng tiếng Việt), và chỉ đổi những từ
    mà mọi chữ Hy Lạp/Kirin trong đó đều có chữ Latin giống hệt — "ΔE", "ΔΕΛΤΑ" được giữ nguyên.
    """
    scripts = [_script(ch) for line in lines for ch in line if ch.isalpha()]
    if scripts.count("LATIN") <= len(scripts) / 2:
        return [normalize_line(t) for t in lines]
    return [normalize_line(_LOOKALIKE_WORD_RE.sub(_fix_word, t)) for t in lines]


def _fix_word(match: re.Match[str]) -> str:
    word = match.group()
    foreign = {ch for ch in word if ch.isalpha() and _script(ch) in ("GREEK", "CYRILLIC")}
    return word.translate(_LOOKALIKES) if foreign and foreign <= _LOOKALIKE_CHARS else word


def _script(ch: str) -> str:
    return unicodedata.name(ch, "").split(" ")[0]


def _ocr_blocks(ocr: OcrEngine, path: Path) -> list[Block]:
    text = ocr.read(path)
    blocks: list[Block] = [Line(t) for t in reflow(clean_ocr_lines(text.lines))]
    if warning := ocr_quality_warning(text):
        blocks.insert(0, ReaderNote(warning))
    return blocks


def read_docx_blocks(path: Path) -> list[Block]:
    try:
        document = docx.Document(str(path))
    except Exception as exc:  # file hỏng / không phải docx thật
        raise ContractReadError(f"{path.name}: không mở được file .docx ({exc})") from exc
    blocks: list[Block] = []
    for item in _iter_blocks(document):
        if isinstance(item, Paragraph):
            blocks += [Line(normalize_line(t)) for t in item.text.split("\n")]
        else:
            rows = [[cell.text.strip() for cell in row.cells] for row in item.rows]
            blocks.append(TableBlock(rows=rows))
    return blocks


def read_pdf_blocks(path: Path) -> list[Block]:
    pdf = pdfium.PdfDocument(path)
    try:
        lines = [
            normalize_line(t)
            for i in range(len(pdf))
            for t in pdf[i].get_textpage().get_text_range().splitlines()
        ]
        pages = len(pdf)
    finally:
        pdf.close()
    problem = text_layer_problem(lines, pages)
    if problem:
        raise ScannedDocumentError(f"{path.name}: {problem} — cần OCR, chưa cấu hình Document AI")
    return [Line(t) for t in reflow([t for t in lines if t])]


def text_layer_problem(lines: list[str], pages: int) -> str | None:
    """Lớp chữ của PDF có dùng được không; None = dùng được, ngược lại là lý do phải OCR.

    Ngoài PDF không có chữ (bản scan), còn gặp bản scan có lớp chữ do máy scan tự nhận dạng mà
    không có tiếng Việt ("HOP DONG KINIT Tf"): đủ ký tự nhưng gần như không có chữ có dấu. Văn
    bản tiếng Việt thật có khoảng 28–31% chữ cái mang dấu (đo trên hợp đồng thử và hợp đồng thật).
    """
    if sum(len(t) for t in lines) < MIN_CHARS_PER_PAGE * max(pages, 1):
        return "PDF không có lớp chữ (bản scan)"
    letters = [c for t in lines for c in t if c.isalpha()]
    if len(letters) >= MIN_LETTERS_FOR_LANGUAGE_CHECK:
        marked = sum(1 for c in letters if c in "đĐ" or unicodedata.decomposition(c))
        if marked / len(letters) < MIN_VIETNAMESE_MARK_RATIO:
            return "lớp chữ không phải tiếng Việt có dấu (máy scan nhận dạng hỏng)"
    return None


def reflow(lines: list[str]) -> list[str]:
    """Nối các dòng bị ngắt do khổ giấy thành đoạn.

    Một dòng KHÔNG mở đầu khối mới (Điều, khoản, điểm, phụ lục…) được nối vào đoạn trước khi:
    - bắt đầu bằng chữ thường ("…thời gian thực hiện Hợp đồng;" / "mọi thay đổi…"), hoặc
    - dòng trước gần đầy khổ (bị ngắt chứ không phải hết đoạn) và không kết thúc bằng dấu câu.
    Riêng phần đầu hợp đồng (trước Điều đầu tiên), dòng dạng "Tên mục: giá trị" luôn là dòng
    mới — "…Thành phố Hà Nội" / "Người đại diện: …" không được dính vào nhau.
    """
    if not lines:
        return []
    full = _full_width(lines)
    paragraphs: list[str] = []
    previous = ""  # dòng vật lý trước đó
    in_header = True
    for line in lines:
        in_header = in_header and not is_article_heading(line)
        wrapped = (
            line[:1].islower()
            or len(previous) >= FULL_LINE * full
            or (len(previous) >= WRAPPED_LINE * full and not previous.endswith(_SENTENCE_END))
        )
        header_detail = in_header and line[:1].isupper() and _HEADER_DETAIL_RE.match(line)
        if paragraphs and wrapped and not starts_block(line) and not header_detail:
            paragraphs[-1] = f"{paragraphs[-1]} {line}"
        else:
            paragraphs.append(line)
        previous = line
    return paragraphs


def _full_width(lines: list[str]) -> float:
    """Độ dài một dòng kín khổ: phân vị 90 độ dài các dòng dài (từ `LONG_LINE` dòng dài nhất).

    Không lấy phân vị trên mọi dòng: hợp đồng dài nhiều bảng (việc 7.3 — HD-MB-DAI có hơn 200 dòng
    bảng, mỗi ô thành một dòng ngắn) kéo con số xuống, tiêu đề Điều và tên phụ lục bị coi là dòng
    bị ngắt rồi nối luôn dòng sau vào. "Dòng dài nhất" lấy phân vị 99 để một dòng lạ không quyết.
    """
    lengths = [len(t) for t in lines]
    if len(lengths) < 2:
        return 0
    top = statistics.quantiles(lengths, n=100)[-1]
    longer = [n for n in lengths if n >= LONG_LINE * top]
    return statistics.quantiles(longer, n=10)[-1] if len(longer) > 1 else top


def _iter_blocks(document: DocxDocument) -> Iterator[Paragraph | Table]:
    """Duyệt đoạn văn và bảng theo đúng thứ tự xuất hiện trong file."""
    for child in document.element.body.iterchildren():
        if child.tag.endswith("}p"):
            yield Paragraph(child, document)
        elif child.tag.endswith("}tbl"):
            yield Table(child, document)
