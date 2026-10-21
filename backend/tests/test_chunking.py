"""Chia văn bản luật thành chunk."""

from datetime import UTC, datetime

from legal_agent.legal_corpus.chunking import (
    chunk_covers,
    chunk_document,
    split_text,
    uncovered_references,
)
from legal_agent.legal_corpus.citations import LegalRef
from legal_agent.legal_corpus.models import Article, Clause, LegalDocument, Point

INTRO = "Trong Luật này, các từ ngữ dưới đây được hiểu như sau:"


def _document() -> LegalDocument:
    definitions = [
        Clause(label=str(i), text=f"Thuật ngữ {i} là khái niệm số {i}.") for i in range(1, 7)
    ]
    return LegalDocument(
        code="LUAT",
        number="1/2026/QH15",
        title="Luật Mẫu",
        doc_type="Luật",
        version="Văn bản gốc",
        legal_force="Còn hiệu lực",
        retrieved_at=datetime(2026, 10, 21, tzinfo=UTC),
        articles=[
            Article(
                number="1",
                title="Phạm vi",
                chapter="I",
                chapter_title="QUY ĐỊNH CHUNG",
                intro="Luật này quy định về hợp đồng mẫu.",
            ),
            Article(
                number="2",
                title="Giải thích từ ngữ",
                chapter="I",
                chapter_title="QUY ĐỊNH CHUNG",
                intro=INTRO,
                clauses=definitions,
            ),
            Article(
                number="3",
                title="Bồi thường",
                chapter="II",
                section="1",
                section_title="TRÁCH NHIỆM",
                clauses=[
                    Clause(label="1", text="Bên vi phạm phải bồi thường."),
                    Clause(
                        label="2",
                        text="Thiệt hại gồm:",
                        points=[
                            Point(label=x, text=f"Khoản thiệt hại loại {x} theo quy định.")
                            for x in "abcde"
                        ],
                    ),
                ],
            ),
            Article(number="4", title="(được bãi bỏ)"),
        ],
        closing="CHỦ TỊCH QUỐC HỘI\nPhụ lục\nDANH MỤC ĐỊA BÀN\n1. Thành phố Hà Nội",
    )


def _chunks(max_chars: int = 160):
    return chunk_document(_document(), applies_to=["dich_vu"], max_chars=max_chars)


def test_short_article_is_one_chunk_with_address_and_verbatim_body():
    chunk = next(c for c in _chunks().chunks if c.id == "LUAT#D1")
    assert chunk.heading == "Luật Mẫu 1/2026/QH15 › Chương I. QUY ĐỊNH CHUNG › Điều 1. Phạm vi"
    assert chunk.body == "Luật này quy định về hợp đồng mẫu."
    assert chunk.text == f"{chunk.heading}\n{chunk.body}"
    assert chunk.citation == "Điều 1 Luật Mẫu 1/2026/QH15"
    assert chunk.applies_to == ["dich_vu"] and chunk.legal_force == "Còn hiệu lực"


def test_long_article_splits_by_whole_clauses_and_repeats_short_intro():
    parts = [c for c in _chunks().chunks if c.article == "2"]
    assert len(parts) > 1
    labels = [label for c in parts for label in c.clauses]
    assert labels == ["1", "2", "3", "4", "5", "6"]  # đủ, đúng thứ tự, không khoản nào bị cắt
    assert all(c.body.startswith(INTRO) for c in parts)
    assert parts[0].id == f"LUAT#D2.{parts[0].clauses[0]}-{parts[0].clauses[-1]}"
    assert parts[0].citation.startswith(f"khoản {parts[0].clauses[0]}–")


def test_long_clause_splits_by_points_and_repeats_clause_lead():
    parts = [c for c in _chunks(max_chars=110).chunks if c.article == "3" and c.points]
    assert len(parts) > 1
    assert [p for c in parts for p in c.points] == list("abcde")
    assert all("2. Thiệt hại gồm:" in c.body for c in parts)
    assert parts[0].id.startswith("LUAT#D3.2.a-")
    assert parts[0].citation.startswith("điểm a–")
    assert "Mục 1. TRÁCH NHIỆM" in parts[0].heading


def test_every_body_respects_the_limit():
    assert all(len(c.body) <= 110 for c in _chunks(max_chars=110).chunks)


def test_repealed_article_is_skipped_and_appendix_is_its_own_chunk():
    result = _chunks()
    assert result.skipped_repealed == ["LUAT#D4"]
    appendix = [c for c in result.chunks if c.kind == "phu_luc"]
    assert [c.id for c in appendix] == ["LUAT#PL~1"]
    assert appendix[0].body.startswith("Phụ lục\nDANH MỤC ĐỊA BÀN")


def test_chunk_ids_are_unique():
    ids = [c.id for c in _chunks(max_chars=110).chunks]
    assert len(ids) == len(set(ids))


def test_references_are_matched_to_the_chunk_that_contains_them():
    chunks = _chunks().chunks
    clause_5 = next(c for c in chunks if c.article == "2" and "5" in c.clauses)
    clause_1 = next(c for c in chunks if c.article == "2" and "1" in c.clauses)
    assert clause_5.id != clause_1.id  # ngưỡng 160 ký tự buộc khoản 1 và 5 nằm ở 2 chunk khác nhau
    assert chunk_covers(clause_5, LegalRef.parse("LUAT#D2.5"))
    assert not chunk_covers(clause_5, LegalRef.parse("LUAT#D2.1"))
    assert chunk_covers(clause_5, LegalRef.parse("LUAT#D2"))  # tham chiếu cả Điều
    missing = uncovered_references(
        chunks, {"X-1": ["LUAT#D2.5", "LUAT#D3.2.c", "LUAT#D4", "LUAT#D9"]}
    )
    assert missing == ["X-1: LUAT#D4", "X-1: LUAT#D9"]  # Điều 4 đã bãi bỏ, Điều 9 không tồn tại


def test_split_text_prefers_lines_then_sentences_then_words():
    text = "Câu một. Câu hai dài hơn một chút.\nĐoạn hai."
    # đoạn 1 quá dài → tách câu; câu 2 quá dài → tách theo từ (không cắt giữa chữ)
    assert split_text(text, 20) == ["Câu một.", "Câu hai dài hơn một", "chút.\nĐoạn hai."]


def test_split_text_hard_cuts_only_a_single_overlong_word():
    assert split_text("x" * 25, 10) == ["x" * 10, "x" * 10, "x" * 5]
