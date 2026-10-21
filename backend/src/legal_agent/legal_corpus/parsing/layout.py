"""Gỡ các yếu tố trình bày của PDF Công báo, trả về đoạn văn sạch + chú thích.

- Đầu trang "CÔNG BÁO/Số .../Ngày ...", số trang, dòng "(Tiếp theo/Xem tiếp Công báo số ...)".
- Trang thông tin xuất bản ở cuối mỗi kỳ ("VĂN PHÒNG CHÍNH PHỦ XUẤT BẢN").
- Chú thích cuối trang của văn bản hợp nhất. Nhận diện chủ yếu bằng CỠ CHỮ: vùng chú thích
  là chuỗi dòng chữ nhỏ hơn nội dung chính nằm liên tiếp ở cuối trang (kể cả phần tràn từ
  trang trước, vốn không bắt đầu bằng số thứ tự). Nhận diện theo mẫu câu chỉ dùng dự phòng.
- Dòng bị ngắt do khổ giấy được nối lại thành đoạn.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from legal_agent.legal_corpus.parsing.patterns import (
    FOOTNOTE_BODY_RE,
    FOOTNOTE_NUMBER_RE,
    FOOTNOTE_START_RE,
    is_heading,
    is_title_line,
    starts_new_block,
)
from legal_agent.legal_corpus.parsing.readers import PdfLine

# Dòng có cỡ chữ nhỏ hơn ngần này lần cỡ chữ chính coi là chữ chú thích (Công báo: 12/14 ≈ 0.86)
FOOTNOTE_SIZE_RATIO = 0.92
# Dự phòng theo mẫu câu: chỉ tìm chú thích ở phần dưới trang (bỏ qua 1/4 trang đầu)
FOOTNOTE_REGION_START = 0.25

_NOISE_PATTERNS = [
    re.compile(r"^\d*\s*CÔNG BÁO\s*/\s*Số\s*[\d\s+]+/\s*Ngày\s*[\d\-./]+\s*\d*$", re.IGNORECASE),
    re.compile(r"^\((?:Tiếp theo|Xem tiếp) Công báo số .*\)$", re.IGNORECASE),
    re.compile(r"^PHẦN VĂN BẢN QUY PHẠM PHÁP LUẬT$", re.IGNORECASE),
    re.compile(r"^\d{1,4}$"),  # số trang
]
_IMPRINT_RE = re.compile(r"^VĂN PHÒNG CHÍNH PHỦ XUẤT BẢN$")
_SENTENCE_END = (".", ";", ":", "!", "?", "”", '"', ")")


@dataclass
class CleanText:
    paragraphs: list[str]
    footnotes: list[str] = field(default_factory=list)


def clean_pdf(pages: list[list[PdfLine]]) -> CleanText:
    body_size = dominant_size(pages)
    body: list[str] = []
    notes: list[str] = []
    for page in pages:
        page_body, page_notes = split_footnotes_by_size(page, body_size)
        if not page_notes:  # PDF không phân biệt cỡ chữ → thử theo mẫu câu
            page_body, page_notes = split_footnotes(page_body)
        body.extend(page_body)
        notes.extend(page_notes)
    # bỏ đầu trang trước khi nối dòng, để câu bị ngắt giữa 2 trang được nối liền mạch
    body = strip_gazette_noise(cut_at_imprint(body))
    return CleanText(paragraphs=reflow(body), footnotes=group_footnotes(notes))


def clean_docx(lines: list[str]) -> CleanText:
    """DOCX đã là đoạn hoàn chỉnh, không có chú thích lẫn vào — chỉ bỏ dòng thừa."""
    return CleanText(paragraphs=strip_gazette_noise(lines))


def strip_gazette_noise(lines: list[str]) -> list[str]:
    """Bỏ dòng rỗng, đầu trang Công báo, số trang, dòng nối kỳ Công báo."""
    return [line for line in lines if line and not any(p.match(line) for p in _NOISE_PATTERNS)]


def cut_at_imprint(lines: list[str]) -> list[str]:
    """Bỏ trang thông tin xuất bản ở cuối kỳ Công báo (từ dòng tiêu đề của nó tới hết)."""
    end = next((i for i, line in enumerate(lines) if _IMPRINT_RE.match(line)), len(lines))
    return lines[:end]


def dominant_size(pages: list[list[PdfLine]]) -> float | None:
    """Cỡ chữ của nội dung chính = cỡ chữ chiếm nhiều ký tự nhất trong cả file."""
    weights: Counter[float] = Counter()
    for page in pages:
        for line in page:
            if line.size is not None:
                weights[line.size] += len(line.text)
    return weights.most_common(1)[0][0] if weights else None


def split_footnotes_by_size(
    page: list[PdfLine], body_size: float | None
) -> tuple[list[str], list[str]]:
    """Tách chuỗi dòng chữ nhỏ liên tiếp ở cuối trang: (nội dung, chú thích).

    Chỉ tách khi phía trên còn nội dung cỡ chữ chuẩn — trang toàn chữ nhỏ (vd bảng phụ lục)
    không phải chú thích.
    """
    texts = [line.text for line in page]
    if body_size is None:
        return texts, []
    threshold = body_size * FOOTNOTE_SIZE_RATIO
    start = len(page)
    for i in range(len(page) - 1, -1, -1):
        size = page[i].size
        if size is None:  # dòng trống/chỉ có số: không quyết định vùng
            continue
        if size >= threshold:
            break
        start = i
    has_body_above = any(line.size is not None and line.size >= threshold for line in page[:start])
    if start == len(page) or not has_body_above:
        return texts, []
    return texts[:start], texts[start:]


def split_footnotes(page_lines: list[str]) -> tuple[list[str], list[str]]:
    """Dự phòng: tách chú thích ở cuối trang theo mẫu câu "N Điều này được bãi bỏ..."."""
    for i in range(int(len(page_lines) * FOOTNOTE_REGION_START), len(page_lines)):
        line = page_lines[i]
        next_line = page_lines[i + 1] if i + 1 < len(page_lines) else ""
        if FOOTNOTE_START_RE.match(line) or (
            FOOTNOTE_NUMBER_RE.match(line) and FOOTNOTE_BODY_RE.match(next_line)
        ):
            return page_lines[:i], page_lines[i:]
    return page_lines, []


def group_footnotes(lines: list[str]) -> list[str]:
    """Gộp các dòng chú thích thành từng chú thích, mỗi chú thích bắt đầu bằng số thứ tự.

    Dòng không có số ở đầu vùng chú thích là phần tràn từ trang trước → nối vào chú thích trước.
    """
    notes: list[str] = []
    pending_number = ""
    for line in lines:
        if not line:
            continue
        if FOOTNOTE_NUMBER_RE.match(line):
            pending_number = line
        elif pending_number or FOOTNOTE_START_RE.match(line) or not notes:
            notes.append(f"{pending_number} {line}".strip())
            pending_number = ""
        else:
            notes[-1] = f"{notes[-1]} {line}"
    return notes


def reflow(lines: list[str]) -> list[str]:
    """Nối các dòng bị ngắt do khổ giấy PDF thành đoạn hoàn chỉnh."""
    paragraphs: list[str] = []
    for line in lines:
        if paragraphs and _continues(paragraphs[-1], line):
            paragraphs[-1] = f"{paragraphs[-1]} {line}"
        else:
            paragraphs.append(line)
    return paragraphs


def _continues(prev: str, line: str) -> bool:
    if not prev or not line:
        return False
    if is_heading(prev):
        # tiêu đề Điều dài bị xuống dòng: phần sau bắt đầu bằng chữ thường
        return line[0].islower() and not is_heading(line)
    if is_heading(line) or starts_new_block(line) or is_title_line(prev) or is_title_line(line):
        return False
    return not prev.endswith(_SENTENCE_END)
