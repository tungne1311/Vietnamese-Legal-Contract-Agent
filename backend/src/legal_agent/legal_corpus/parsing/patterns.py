"""Ngữ pháp trình bày của văn bản quy phạm pháp luật Việt Nam.

Tiêu đề Phần / Chương / Mục / Tiểu mục / Điều, khoản "1.", điểm "a)" và chú thích của
văn bản hợp nhất. Dùng chung cho bước làm sạch bố cục (layout.py) và tách cấu trúc
(structure.py).
"""

import re

PART_ORDINALS = {
    "nhất": 1,
    "hai": 2,
    "ba": 3,
    "tư": 4,
    "năm": 5,
    "sáu": 6,
    "bảy": 7,
    "tám": 8,
    "chín": 9,
    "mười": 10,
}
# Thứ tự điểm trong một khoản (bảng chữ cái tiếng Việt, không có f, j, w, z)
POINT_ORDER = "abcdđeghiklmnopqrstuvxy"

PART_RE = re.compile(rf"^(?i:phần\s+thứ)\s+(?i:({'|'.join(PART_ORDINALS)}))\b\s*[.:]?\s*(.*)$")
# Số La Mã có thể dính số chú thích phía sau (vd "Chương II10") → bỏ phần số đó
CHAPTER_RE = re.compile(r"^(?i:chương)\s+([IVXLCDM]+|\d+)\d{0,3}\b\s*[.:]?\s*(.*)$")
SECTION_RE = re.compile(r"^(?i:mục)\s+(\d+)\b\s*[.:]?\s*(.*)$")
SUBSECTION_RE = re.compile(r"^(?i:tiểu\s+mục)\s+(\d+)\b\s*[.:]?\s*(.*)$")
ARTICLE_RE = re.compile(r"^(?i:điều)\s+(\d+)([a-zđ]?)\s*[.:]\s*(.*)$")
# Số khoản có thể dính số chú thích, vd "4.236 Trong trường hợp..." = khoản 4 + chú thích 236
CLAUSE_RE = re.compile(r"^(?P<num>\d{1,3})\.(?P<note>\d{1,3})?\s+(?P<text>\S.*)$")
POINT_RE = re.compile(r"^([a-zđ])\)\s+(\S.*)$")

_FOOTNOTE_SUBJECT = (
    r"(?:Điều|Khoản|Điểm|Mục|Chương|Phần|Cụm từ|Từ|Tên|Nội dung|Luật|Bộ luật|Nghị định)"
)
_FOOTNOTE_VERB = r"(?:sửa đổi|bổ sung|bãi bỏ|thay thế|hiệu lực|theo quy định)"
# Chú thích của văn bản hợp nhất, vd "10 Điều này được bãi bỏ theo quy định tại..."
FOOTNOTE_START_RE = re.compile(rf"^\d{{1,3}}\s?{_FOOTNOTE_SUBJECT}\b.*{_FOOTNOTE_VERB}")
# Nội dung chú thích khi số chú thích đứng riêng một dòng
FOOTNOTE_BODY_RE = re.compile(rf"^{_FOOTNOTE_SUBJECT}\b.*{_FOOTNOTE_VERB}")
FOOTNOTE_NUMBER_RE = re.compile(r"^\d{1,3}$")

_HEADING_PATTERNS = (PART_RE, CHAPTER_RE, SECTION_RE, SUBSECTION_RE, ARTICLE_RE)


def is_heading(line: str) -> bool:
    return any(p.match(line) for p in _HEADING_PATTERNS)


def is_title_line(line: str) -> bool:
    """Dòng viết hoa toàn bộ, vd 'NHỮNG QUY ĐỊNH CHUNG'."""
    return (
        any(ch.isalpha() for ch in line)
        and line == line.upper()
        and len(line) <= 300
        and not line[0].isdigit()
    )


def match_clause(line: str) -> re.Match[str] | None:
    """Khớp đầu khoản "N. ...".

    Nếu có số chú thích dính kèm thì nội dung phải viết hoa chữ đầu, để không nhầm số
    tiền kiểu "1.500 đồng" thành khoản 1.
    """
    m = CLAUSE_RE.match(line)
    if m and (m["note"] is None or m["text"][0].isupper()):
        return m
    return None


def starts_new_block(line: str) -> bool:
    """Dòng mở đầu một khối mới (khoản, điểm, gạch đầu dòng, trích dẫn)."""
    return bool(
        match_clause(line) or POINT_RE.match(line) or line.startswith(("-", "+", "•", "“", '"'))
    )
