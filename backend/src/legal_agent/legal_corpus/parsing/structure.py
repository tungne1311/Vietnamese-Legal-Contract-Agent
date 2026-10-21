"""Tách văn bản luật thành cấu trúc Phần → Chương → Mục → Tiểu mục → Điều → Khoản → Điểm.

Đầu vào là danh sách đoạn (đã nối dòng, đã bỏ chú thích cuối trang). Mỗi cấp được kiểm tra
số thứ tự để không nhận nhầm câu dẫn chiếu (vd "theo Điều 301 của Luật này") thành tiêu đề.
Tiêu đề lặp lại ở đầu kỳ Công báo tiếp theo (vd "Chương XV" lần hai) được bỏ qua.
"""

import re
from dataclasses import dataclass, field
from typing import Literal

from legal_agent.legal_corpus.models import Article, Clause, Point
from legal_agent.legal_corpus.parsing.patterns import (
    ARTICLE_RE,
    CHAPTER_RE,
    FOOTNOTE_START_RE,
    PART_ORDINALS,
    PART_RE,
    POINT_ORDER,
    POINT_RE,
    SECTION_RE,
    SUBSECTION_RE,
    is_heading,
    is_title_line,
    match_clause,
)

# Phần ký ban hành / xác thực ở cuối văn bản (chỉ xét sau khi đã có ít nhất một Điều)
CLOSING_RE = re.compile(
    r"^(?:(?:Bộ luật|Luật|Nghị quyết) này (?:đã )?được Quốc hội.*thông qua"
    r"|XÁC THỰC VĂN BẢN HỢP NHẤT|VĂN PHÒNG QUỐC HỘI$"
    r"|CHỦ TỊCH QUỐC HỘI$|TM\. CHÍNH PHỦ|TM\. QUỐC HỘI|KT\. BỘ TRƯỞNG|BỘ TRƯỞNG$|Nơi nhận\s*:)"
)
_AMENDED_BY_RE = re.compile(r"sửa đổi, bổ sung (?:bởi|theo)")
# Một dòng trong danh sách văn bản sửa đổi: có thể đánh số "1." hoặc không (khi chỉ có một văn bản)
_AMENDING_DOC_RE = re.compile(r"^(?:\d+\.\s+)?(?P<doc>.*\d+/\d{4}/.+?)[;.]?$")
# Danh sách văn bản sửa đổi kết thúc khi tới phần căn cứ ban hành
_PREAMBLE_BASIS = ("Căn cứ", "Quốc hội ban hành", "Chính phủ ban hành", "Theo đề nghị")
# Số chú thích dính cuối tiêu đề, vd "ĐIỀU KHOẢN THI HÀNH238"
_TRAILING_NOTE_RE = re.compile(r"(?<=[^\d\s])\d{1,3}$")
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}

_TitleTarget = Literal["chapter", "section", "subsection", "skip"]


@dataclass
class ParsedStructure:
    preamble: list[str] = field(default_factory=list)
    articles: list[Article] = field(default_factory=list)
    closing: list[str] = field(default_factory=list)
    footnotes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def amended_by(self) -> list[str]:
        """Danh sách văn bản sửa đổi, liệt kê ở đầu văn bản hợp nhất."""
        found: list[str] = []
        collecting = False
        for line in self.preamble:
            if _AMENDED_BY_RE.search(line):
                collecting = True
                continue
            if collecting:
                match = _AMENDING_DOC_RE.match(line)
                if not match or line.startswith(_PREAMBLE_BASIS):  # hết danh sách
                    break
                found.append(match["doc"])
        return found


def parse_structure(paragraphs: list[str]) -> ParsedStructure:
    return _Parser().run(paragraphs)


def _roman_to_int(text: str) -> int:
    if text.isdigit():
        return int(text)
    values = [_ROMAN[ch] for ch in text.upper()]
    return sum(-v if i + 1 < len(values) and v < values[i + 1] else v for i, v in enumerate(values))


def _strip_footnote_numbers(title: str) -> str:
    """Bỏ số chú thích dính vào tiêu đề.

    "19 (được bãi bỏ)" (từ "Điều 5.19 (được bãi bỏ)") → "(được bãi bỏ)"
    "ĐIỀU KHOẢN THI HÀNH238" → "ĐIỀU KHOẢN THI HÀNH"
    """
    match = re.match(r"^\d{1,3}\s*(.+)$", title)
    if match and (match.group(1)[0] == "(" or match.group(1)[0].isupper()):
        title = match.group(1)
    return _TRAILING_NOTE_RE.sub("", title)


def _match_expected(digits: str, expected: set[int]) -> int | None:
    """Số trong tiêu đề có thể dính số chú thích phía sau (vd "Mục 29" = Mục 2 + chú thích 9).

    Thử các tiền tố của dãy số, trả về số đầu tiên nằm trong tập giá trị hợp lệ.
    """
    for end in range(len(digits), 0, -1):
        if int(digits[:end]) in expected:
            return int(digits[:end])
    return None


class _Parser:
    def __init__(self) -> None:
        self.out = ParsedStructure()
        self.part: int | None = None
        self.part_label = ""
        self.chapter: int | None = None
        self.chapter_label = ""
        self.chapter_title = ""
        self.section: int | None = None
        self.section_title = ""
        self.subsection: int | None = None
        self.subsection_title = ""
        self.article: Article | None = None
        self.article_key: tuple[int, str] | None = None
        self.collecting_title: _TitleTarget | None = None
        self.seen_heading = False
        self.in_closing = False
        # Chú thích lọt qua bước làm sạch bố cục (thường là phần "điều khoản thi hành" ở cuối
        # văn bản hợp nhất, trích nguyên văn Điều của luật sửa đổi) → gom tới tiêu đề hợp lệ kế tiếp
        self.in_footnote = False

    def run(self, paragraphs: list[str]) -> ParsedStructure:
        for line in paragraphs:
            self._feed(line)
        self._flush_article()
        return self.out

    # --- dispatch ---------------------------------------------------------------

    def _feed(self, line: str) -> None:
        if self.in_closing:
            self.out.closing.append(line)
            return
        if (self.out.articles or self.article) and CLOSING_RE.match(line):
            self._flush_article()
            self.in_closing = True
            self.out.closing.append(line)
            return
        if self.seen_heading and FOOTNOTE_START_RE.match(line):
            self.out.footnotes.append(line)
            self.in_footnote = True
            self.collecting_title = None
            return
        if self.collecting_title and is_title_line(line) and not is_heading(line):
            self._append_title(line)
            return
        self.collecting_title = None

        handled = (
            self._on_part(PART_RE.match(line))
            or self._on_chapter(CHAPTER_RE.match(line))
            or self._on_section(SECTION_RE.match(line))
            or self._on_subsection(SUBSECTION_RE.match(line))
            or self._on_article(ARTICLE_RE.match(line))
        )
        if handled:
            self.in_footnote = False
        elif self.in_footnote:
            self.out.footnotes[-1] = f"{self.out.footnotes[-1]}\n{line}"
        else:
            self._on_text(line)

    # --- headings ---------------------------------------------------------------

    def _on_part(self, m: re.Match[str] | None) -> bool:
        if not m:
            return False
        number = PART_ORDINALS[m.group(1).lower()]
        if self.part is not None and number <= self.part:
            if number == self.part:  # tiêu đề lặp lại ở kỳ Công báo sau
                self.collecting_title = "skip"
                return True
            return False
        self._flush_article()
        self.part, self.part_label = number, f"Phần thứ {m.group(1).lower()}"
        self.seen_heading = True
        self.collecting_title = "skip"  # tên Phần không cần lưu
        return True

    def _on_chapter(self, m: re.Match[str] | None) -> bool:
        if not m:
            return False
        number = _roman_to_int(m.group(1))
        if self.chapter is not None and number <= self.chapter:
            if number == self.chapter:
                self.collecting_title = "skip"
                return True
            return False
        self._flush_article()
        self.chapter, self.chapter_label = number, m.group(1).upper()
        self.chapter_title = _strip_footnote_numbers(m.group(2).strip())
        self.section, self.section_title = None, ""
        self.subsection, self.subsection_title = None, ""
        self.seen_heading = True
        self.collecting_title = "chapter"
        return True

    def _on_section(self, m: re.Match[str] | None) -> bool:
        if not m:
            return False
        if self.section is not None and int(m.group(1)) == self.section:
            self.collecting_title = "skip"
            return True
        expected = {1} if self.section is None else {1, self.section + 1}
        number = _match_expected(m.group(1), expected)
        if number is None:
            return False
        self._flush_article()
        self.section, self.section_title = number, _strip_footnote_numbers(m.group(2).strip())
        self.subsection, self.subsection_title = None, ""
        self.seen_heading = True
        self.collecting_title = "section"
        return True

    def _on_subsection(self, m: re.Match[str] | None) -> bool:
        if not m:
            return False
        self._flush_article()
        self.subsection = int(m.group(1))
        self.subsection_title = _strip_footnote_numbers(m.group(2).strip())
        self.seen_heading = True
        self.collecting_title = "subsection"
        return True

    def _on_article(self, m: re.Match[str] | None) -> bool:
        if not m:
            return False
        key = (int(m.group(1)), m.group(2))
        if self.article_key and key <= self.article_key:
            if not self.in_footnote:  # trong chú thích, trích dẫn Điều của luật khác là bình thường
                self.out.warnings.append(
                    f"Bỏ qua tiêu đề Điều không theo thứ tự: {m.group(0)[:80]}"
                )
            return False
        self._flush_article()
        self.article_key = key
        self.seen_heading = True
        self.article = Article(
            number=f"{key[0]}{key[1]}",
            title=_strip_footnote_numbers(m.group(3).strip()),
            part=self.part_label or None,
            chapter=self.chapter_label or None,
            chapter_title=self.chapter_title or None,
            section=str(self.section) if self.section is not None else None,
            section_title=self.section_title or None,
            subsection=str(self.subsection) if self.subsection is not None else None,
            subsection_title=self.subsection_title or None,
        )
        return True

    def _append_title(self, line: str) -> None:
        line = _strip_footnote_numbers(line)
        if self.collecting_title == "chapter":
            self.chapter_title = f"{self.chapter_title} {line}".strip()
        elif self.collecting_title == "section":
            self.section_title = f"{self.section_title} {line}".strip()
        elif self.collecting_title == "subsection":
            self.subsection_title = f"{self.subsection_title} {line}".strip()
        # "skip": tên Phần hoặc tiêu đề lặp lại → bỏ

    # --- nội dung trong Điều --------------------------------------------------------

    def _on_text(self, line: str) -> None:
        article = self.article
        if article is None:
            if not self.seen_heading:
                self.out.preamble.append(line)
            else:
                self.out.warnings.append(f"Đoạn nằm ngoài Điều nào: {line[:80]}")
            return

        clause_match = match_clause(line)
        if clause_match and int(clause_match["num"]) == len(article.clauses) + 1:
            article.clauses.append(Clause(label=clause_match["num"], text=clause_match["text"]))
            return

        point_match = POINT_RE.match(line)
        if (
            point_match
            and article.clauses
            and self._is_next_point(article.clauses[-1], point_match.group(1))
        ):
            article.clauses[-1].points.append(
                Point(label=point_match.group(1), text=point_match.group(2))
            )
            return

        if article.clauses and article.clauses[-1].points:
            point = article.clauses[-1].points[-1]
            point.text = f"{point.text}\n{line}"
        elif article.clauses:
            clause = article.clauses[-1]
            clause.text = f"{clause.text}\n{line}"
        else:
            article.intro = f"{article.intro}\n{line}".strip()

    @staticmethod
    def _is_next_point(clause: Clause, label: str) -> bool:
        expected = POINT_ORDER.index(clause.points[-1].label) + 1 if clause.points else 0
        return expected < len(POINT_ORDER) and POINT_ORDER[expected] == label

    def _flush_article(self) -> None:
        if self.article is not None:
            self.out.articles.append(self.article)
            self.article = None
