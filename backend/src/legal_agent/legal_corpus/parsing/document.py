"""Từ các file toàn văn của MỘT văn bản (có thể đăng nhiều kỳ Công báo) → văn bản có cấu trúc."""

from dataclasses import dataclass, field
from pathlib import Path

from legal_agent.legal_corpus.models import Article
from legal_agent.legal_corpus.parsing.layout import CleanText, clean_docx, clean_pdf
from legal_agent.legal_corpus.parsing.patterns import is_heading
from legal_agent.legal_corpus.parsing.readers import read_docx, read_pdf
from legal_agent.legal_corpus.parsing.structure import parse_structure

MAX_WARNINGS = 20


@dataclass
class ParsedLegalText:
    preamble: str
    articles: list[Article]
    closing: str
    amended_by: list[str] = field(default_factory=list)
    footnotes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def extract_text(path: Path) -> CleanText:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return clean_docx(read_docx(path))
    if suffix == ".pdf":
        return clean_pdf(read_pdf(path))
    raise ValueError(f"Chưa hỗ trợ định dạng {suffix}: {path.name}")


def parse_legal_files(paths: list[Path]) -> ParsedLegalText:
    """Ghép các kỳ Công báo theo thứ tự rồi tách cấu trúc.

    Kỳ thứ hai trở đi lặp lại tên văn bản và tên Chương đang dở ở đầu → bỏ tới tiêu đề
    cấu trúc đầu tiên; tiêu đề Chương/Mục lặp lại sau đó do structure.py bỏ qua.
    """
    paragraphs: list[str] = []
    footnotes: list[str] = []
    for i, path in enumerate(paths):
        text = extract_text(path)
        part = text.paragraphs
        if i > 0:
            part = part[_first_heading_index(part) :]
        paragraphs.extend(part)
        footnotes.extend(text.footnotes)

    parsed = parse_structure(paragraphs)
    return ParsedLegalText(
        preamble="\n".join(parsed.preamble),
        articles=parsed.articles,
        closing="\n".join(parsed.closing),
        amended_by=parsed.amended_by,
        footnotes=footnotes + parsed.footnotes,
        warnings=_quality_warnings(parsed.articles, parsed.warnings),
    )


def numbering_gaps(articles: list[Article]) -> list[int]:
    """Các số Điều bị thiếu trong dãy 1..max — dấu hiệu tách sót, hoặc Điều đã bị bãi bỏ."""
    numbers = {int("".join(ch for ch in a.number if ch.isdigit())) for a in articles}
    return [n for n in range(1, max(numbers, default=0) + 1) if n not in numbers]


def _first_heading_index(paragraphs: list[str]) -> int:
    return next((i for i, line in enumerate(paragraphs) if is_heading(line)), len(paragraphs))


def _quality_warnings(articles: list[Article], parser_warnings: list[str]) -> list[str]:
    warnings = parser_warnings[:MAX_WARNINGS]
    if len(parser_warnings) > MAX_WARNINGS:
        warnings.append(f"... và {len(parser_warnings) - MAX_WARNINGS} cảnh báo khác")
    if not articles:
        warnings.append("Không tách được Điều nào")
    gaps = numbering_gaps(articles)
    if gaps:
        warnings.append(
            f"Thiếu {len(gaps)} số Điều trong dãy (có thể đã bị bãi bỏ — cần kiểm tra), "
            f"vd: {gaps[:10]}"
        )
    return warnings
