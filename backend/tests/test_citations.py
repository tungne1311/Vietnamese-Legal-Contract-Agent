"""Trích dẫn căn cứ pháp lý từ kho văn bản."""

from datetime import UTC, datetime

import pytest

from legal_agent.legal_corpus.citations import (
    CitationError,
    LegalCorpus,
    LegalRef,
    check_references,
    resolve,
)
from legal_agent.legal_corpus.models import Article, Clause, LegalDocument, Point

DOCUMENT = LegalDocument(
    code="BLLD2019",
    number="45/2019/QH14",
    title="Bộ luật Lao động",
    doc_type="Bộ luật",
    retrieved_at=datetime(2026, 10, 20, tzinfo=UTC),
    articles=[
        Article(number="26", title="Tiền lương thử việc", intro="Ít nhất phải bằng 85%."),
        Article(
            number="21",
            title="Nội dung hợp đồng lao động",
            clauses=[
                Clause(
                    label="1",
                    text="Hợp đồng lao động phải có những nội dung chủ yếu sau đây:",
                    points=[Point(label="c", text="Công việc và địa điểm làm việc;")],
                )
            ],
        ),
    ],
)


def test_parse_reference_forms():
    assert LegalRef.parse("BLLD2019#D21.1.đ") == LegalRef("BLLD2019", "21", "1", "đ")
    assert LegalRef.parse("LSHTT#D86a") == LegalRef("LSHTT", "86a")
    assert str(LegalRef.parse("BLLD2019#D21.1.c")) == "điểm c khoản 1 Điều 21 (BLLD2019)"
    with pytest.raises(CitationError):
        LegalRef.parse("BLLD2019 Điều 21")


def test_resolve_article_clause_and_point():
    assert resolve(LegalRef.parse("BLLD2019#D26"), DOCUMENT).startswith("Điều 26. Tiền lương")
    point = resolve(LegalRef.parse("BLLD2019#D21.1.c"), DOCUMENT)
    assert point.splitlines() == [
        "Điều 21. Nội dung hợp đồng lao động",
        "1. Hợp đồng lao động phải có những nội dung chủ yếu sau đây:",
        "c) Công việc và địa điểm làm việc;",
    ]


@pytest.mark.parametrize("ref", ["BLLD2019#D99", "BLLD2019#D21.2", "BLLD2019#D21.1.d"])
def test_missing_targets_raise(ref):
    with pytest.raises(CitationError):
        resolve(LegalRef.parse(ref), DOCUMENT)


def test_check_references_against_corpus_directory(tmp_path):
    (tmp_path / "BLLD2019.json").write_text(DOCUMENT.model_dump_json(), encoding="utf-8")
    errors, todos = check_references(
        {
            "LD-14": ["BLLD2019#D26"],
            "LD-99": ["BLLD2019#D999"],
            "CH-25": ["LBVDLCN2025#D37.2.a", "LBVDLCN2025#?"],
        },
        LegalCorpus(tmp_path),
    )
    assert errors == ["LD-99: BLLD2019 không có Điều 999"]
    assert todos == ["CH-25: chưa có toàn văn để kiểm tra 'LBVDLCN2025#D37.2.a'"]
