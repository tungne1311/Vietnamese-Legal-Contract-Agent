"""Chia kho văn bản luật thành chunk để nhúng vector (embedding) và lưu Qdrant.

Nguyên tắc — giữ nguyên nghĩa pháp lý, không cắt ngang một quy định:
1. Mỗi Điều là một chunk.
2. Điều dài hơn ngưỡng → tách theo NHÓM KHOẢN liền nhau, không cắt giữa khoản.
3. Khoản dài hơn ngưỡng → tách theo NHÓM ĐIỂM, lặp lại câu dẫn của khoản.
4. Vẫn quá dài (hiếm) → tách theo đoạn, rồi theo câu.
5. Câu dẫn ngắn của Điều (vd "Trong Luật này, các từ ngữ dưới đây được hiểu như sau:")
   được lặp lại ở mọi phần tách, để từng phần vẫn hiểu được khi đứng một mình.
6. Mỗi chunk có "địa chỉ" (heading): văn bản › Chương › Mục › Điều — ghép trước nội dung
   khi nhúng vector, để mô hình biết đoạn văn thuộc luật nào, chương nào.
7. Bỏ Điều đã bị bãi bỏ; phụ lục thành chunk riêng loại "phu_luc".

Ngưỡng `max_chars` áp cho phần nội dung (body); heading cộng thêm khoảng 100–250 ký tự.
"""

import re
import statistics
from collections import Counter
from dataclasses import dataclass, field

from legal_agent.legal_corpus.citations import CitationError, LegalRef
from legal_agent.legal_corpus.models import Article, Clause, LegalChunk, LegalDocument

DEFAULT_MAX_CHARS = 2000
# Câu dẫn ngắn hơn ngần này được lặp lại ở mọi phần tách; dài hơn thì chỉ ở phần đầu
CONTEXT_REPEAT_MAX = 300

_APPENDIX_RE = re.compile(r"(?:^|\s)(Phụ lục|PHỤ LỤC)\b")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.;:!?])\s+")


@dataclass(frozen=True)
class _Piece:
    """Một phần của Điều sau khi tách."""

    body: str
    clauses: tuple[str, ...] = ()
    points: tuple[str, ...] = ()
    part_no: int | None = None  # số thứ tự khi phải tách theo đoạn/câu


@dataclass
class ChunkingResult:
    chunks: list[LegalChunk] = field(default_factory=list)
    skipped_repealed: list[str] = field(default_factory=list)  # id các Điều đã bãi bỏ
    split_articles: list[str] = field(default_factory=list)  # id các Điều phải tách


# --- API chính ---------------------------------------------------------------------


def chunk_document(
    document: LegalDocument,
    *,
    applies_to: list[str] | None = None,
    max_chars: int = DEFAULT_MAX_CHARS,
) -> ChunkingResult:
    result = ChunkingResult()
    for article in document.articles:
        article_id = f"{document.code}#D{article.number}"
        if is_repealed(article):
            result.skipped_repealed.append(article_id)
            continue
        pieces = split_article(article, max_chars)
        if len(pieces) > 1:
            result.split_articles.append(article_id)
        result.chunks.extend(_article_chunk(document, article, p, applies_to) for p in pieces)
    result.chunks.extend(_appendix_chunks(document, applies_to, max_chars))

    duplicates = [i for i, n in Counter(c.id for c in result.chunks).items() if n > 1]
    if duplicates:
        raise ValueError(f"{document.code}: trùng id chunk {duplicates[:5]}")
    return result


def is_repealed(article: Article) -> bool:
    """Điều chỉ còn tiêu đề "(được bãi bỏ)", không còn nội dung."""
    return "bãi bỏ" in article.title.lower() and not article.intro and not article.clauses


def split_article(article: Article, max_chars: int = DEFAULT_MAX_CHARS) -> list[_Piece]:
    whole = article_body(article)
    if len(whole) <= max_chars:
        return [_Piece(body=whole)]
    if not article.clauses:
        return [
            _Piece(body=text, part_no=i) for i, text in enumerate(split_text(whole, max_chars), 1)
        ]

    pieces: list[_Piece] = []
    intro = article.intro
    shared = intro if len(intro) <= CONTEXT_REPEAT_MAX else ""
    if intro and not shared:  # câu dẫn dài: thành phần riêng ("khoản 0" = phần mở đầu)
        parts = split_text(intro, max_chars)
        pieces += [
            _Piece(body=t, clauses=("0",), part_no=i if len(parts) > 1 else None)
            for i, t in enumerate(parts, 1)
        ]

    group: list[Clause] = []

    def flush() -> None:
        if group:
            body = _join(shared, *(c.full_text() for c in group))
            pieces.append(_Piece(body=body, clauses=tuple(c.label for c in group)))
            group.clear()

    for clause in article.clauses:
        text = clause.full_text()
        if len(_join(shared, text)) > max_chars:  # một khoản đã quá dài → tách theo điểm
            flush()
            pieces += _split_clause(clause, shared, max_chars)
            continue
        if group and len(_join(shared, *(c.full_text() for c in group), text)) > max_chars:
            flush()
        group.append(clause)
    flush()
    return [part for piece in pieces for part in _enforce_limit(piece, max_chars)]


def _enforce_limit(piece: _Piece, max_chars: int) -> list[_Piece]:
    """Lưới an toàn: phần nào vẫn vượt ngưỡng (vd một điểm rất dài) thì tách theo đoạn/câu."""
    if len(piece.body) <= max_chars or piece.part_no is not None:
        return [piece]
    texts = split_text(piece.body, max_chars)
    return [
        _Piece(body=t, clauses=piece.clauses, points=piece.points, part_no=i)
        for i, t in enumerate(texts, 1)
    ]


def split_text(text: str, max_chars: int) -> list[str]:
    """Tách văn bản theo đoạn; đoạn quá dài thì theo câu; câu quá dài thì theo từ."""
    units: list[str] = []
    for line in text.split("\n"):
        if len(line) <= max_chars:
            units.append(line)
            continue
        for sentence in _SENTENCE_SPLIT_RE.split(line):
            units += _pack(sentence.split(" "), " ", max_chars)
    return _pack(units, "\n", max_chars)


def _pack(units: list[str], sep: str, max_chars: int) -> list[str]:
    """Ghép các đơn vị liền nhau thành phần dài tối đa max_chars (đơn vị quá dài thì cắt cứng)."""
    parts: list[str] = []
    current = ""
    for unit in units:
        for piece in [unit[i : i + max_chars] for i in range(0, len(unit), max_chars)] or [""]:
            candidate = f"{current}{sep}{piece}" if current else piece
            if current and len(candidate) > max_chars:
                parts.append(current)
                candidate = piece
            current = candidate
    if current:
        parts.append(current)
    return parts


def article_body(article: Article) -> str:
    """Nội dung Điều (không kèm dòng tiêu đề "Điều N. ...")."""
    return _join(article.intro, *(c.full_text() for c in article.clauses))


def chunk_covers(chunk: LegalChunk, ref: LegalRef) -> bool:
    """Chunk có chứa nội dung được tham chiếu không (dùng để kiểm tra/đánh giá truy hồi)."""
    if chunk.kind != "dieu" or chunk.code != ref.code or chunk.article != ref.article:
        return False
    if ref.clause is None or not chunk.clauses:
        return True
    if ref.clause not in chunk.clauses:
        return False
    return ref.point is None or not chunk.points or ref.point in chunk.points


def uncovered_references(chunks: list[LegalChunk], references: dict[str, list[str]]) -> list[str]:
    """Các tham chiếu (vd căn cứ trong checklist) không có chunk nào chứa."""
    by_article: dict[tuple[str, str | None], list[LegalChunk]] = {}
    for chunk in chunks:
        by_article.setdefault((chunk.code, chunk.article), []).append(chunk)

    missing: list[str] = []
    for owner, refs in references.items():
        for text in refs:
            try:
                ref = LegalRef.parse(text)
            except CitationError:
                continue  # cú pháp sai / "#?" do validate_knowledge báo
            candidates = by_article.get((ref.code, ref.article), [])
            if not any(chunk_covers(c, ref) for c in candidates):
                missing.append(f"{owner}: {text}")
    return missing


def describe(chunks: list[LegalChunk]) -> dict[str, int]:
    """Thống kê độ dài nội dung (body) để in báo cáo."""
    lengths = [len(c.body) for c in chunks] or [0]
    return {
        "chunks": len(chunks),
        "median_chars": int(statistics.median(lengths)),
        "max_chars": max(lengths),
        "max_text_chars": max((len(c.text) for c in chunks), default=0),
    }


# --- Tách khoản theo điểm ------------------------------------------------------------


def _split_clause(clause: Clause, shared: str, max_chars: int) -> list[_Piece]:
    lead = f"{clause.label}. {clause.text}"
    if not clause.points or len(_join(shared, lead)) > max_chars:
        texts = split_text(_join(shared, clause.full_text()), max_chars)
        return [_Piece(body=t, clauses=(clause.label,), part_no=i) for i, t in enumerate(texts, 1)]

    prefix = _join(shared, lead) if len(lead) <= CONTEXT_REPEAT_MAX else ""
    pieces: list[_Piece] = []
    group: list[str] = []
    labels: list[str] = []

    def flush() -> None:
        if group:
            # phần đầu luôn có câu dẫn của khoản; các phần sau có khi câu dẫn đủ ngắn
            head = prefix or (_join(shared, lead) if not pieces else "")
            pieces.append(
                _Piece(
                    body=_join(head, *group),
                    clauses=(clause.label,),
                    points=tuple(labels),
                )
            )
            group.clear()
            labels.clear()

    for point in clause.points:
        text = f"{point.label}) {point.text}"
        head = prefix or (_join(shared, lead) if not pieces else "")
        if group and len(_join(head, *group, text)) > max_chars:
            flush()
        group.append(text)
        labels.append(point.label)
    flush()
    return pieces


# --- Dựng chunk ----------------------------------------------------------------------


def _article_chunk(
    document: LegalDocument, article: Article, piece: _Piece, applies_to: list[str] | None
) -> LegalChunk:
    heading = " › ".join(_breadcrumb(document, article))
    return LegalChunk(
        id=_chunk_id(document.code, article.number, piece),
        kind="dieu",
        code=document.code,
        doc_number=document.number,
        doc_title=document.title,
        doc_type=document.doc_type,
        version=document.version,
        legal_force=document.legal_force,
        applies_to=list(applies_to or []),
        part=article.part,
        chapter=article.chapter,
        chapter_title=article.chapter_title,
        section=article.section,
        section_title=article.section_title,
        subsection=article.subsection,
        subsection_title=article.subsection_title,
        article=article.number,
        article_title=article.title,
        clauses=list(piece.clauses),
        points=list(piece.points),
        citation=_citation(document, article.number, piece),
        heading=heading,
        body=piece.body,
        text=f"{heading}\n{piece.body}",
    )


def _appendix_chunks(
    document: LegalDocument, applies_to: list[str] | None, max_chars: int
) -> list[LegalChunk]:
    match = _APPENDIX_RE.search(document.closing)
    if not match:
        return []
    appendix = document.closing[match.start(1) :]
    heading = f"{document.title} {document.number} › Phụ lục"
    texts = split_text(appendix, max_chars)
    return [
        LegalChunk(
            id=f"{document.code}#PL~{i}",
            kind="phu_luc",
            code=document.code,
            doc_number=document.number,
            doc_title=document.title,
            doc_type=document.doc_type,
            version=document.version,
            legal_force=document.legal_force,
            applies_to=list(applies_to or []),
            citation=f"Phụ lục {document.title} {document.number} (phần {i}/{len(texts)})",
            heading=heading,
            body=text,
            text=f"{heading}\n{text}",
        )
        for i, text in enumerate(texts, 1)
    ]


def _breadcrumb(document: LegalDocument, article: Article) -> list[str]:
    crumbs = [f"{document.title} {document.number}"]
    if article.part:
        crumbs.append(article.part[0].upper() + article.part[1:])
    if article.chapter:
        crumbs.append(_titled(f"Chương {article.chapter}", article.chapter_title))
    if article.section:
        crumbs.append(_titled(f"Mục {article.section}", article.section_title))
    if article.subsection:
        crumbs.append(_titled(f"Tiểu mục {article.subsection}", article.subsection_title))
    crumbs.append(article.heading)
    return crumbs


def _chunk_id(code: str, article: str, piece: _Piece) -> str:
    chunk_id = f"{code}#D{article}"
    if piece.clauses:
        chunk_id += f".{_span(piece.clauses, '-')}"
    if piece.points:
        chunk_id += f".{_span(piece.points, '-')}"
    if piece.part_no is not None:
        chunk_id += f"~{piece.part_no}"
    return chunk_id


def _citation(document: LegalDocument, article: str, piece: _Piece) -> str:
    target = f"Điều {article}"
    if piece.clauses == ("0",):
        target = f"phần mở đầu {target}"
    elif piece.points:
        target = f"điểm {_span(piece.points)} khoản {piece.clauses[0]} {target}"
    elif piece.clauses:
        target = f"khoản {_span(piece.clauses)} {target}"
    suffix = f" (phần {piece.part_no})" if piece.part_no is not None else ""
    return f"{target} {document.title} {document.number}{suffix}"


def _span(labels: tuple[str, ...], dash: str = "–") -> str:
    return labels[0] if len(labels) == 1 else f"{labels[0]}{dash}{labels[-1]}"


def _titled(label: str, title: str | None) -> str:
    return f"{label}. {title}" if title else label


def _join(*parts: str) -> str:
    return "\n".join(p for p in parts if p)
