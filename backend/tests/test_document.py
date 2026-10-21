"""Ghép nhiều kỳ Công báo thành một văn bản + kiểm tra chất lượng."""

import pytest
from docx_factory import ISSUE_1, ISSUE_2, write_docx

from legal_agent.legal_corpus.models import Article
from legal_agent.legal_corpus.parsing import parse_legal_files
from legal_agent.legal_corpus.parsing.document import numbering_gaps


def test_issues_are_stitched_without_repeated_headers(tmp_path):
    paths = [
        write_docx(tmp_path / "ky1.docx", ISSUE_1),
        write_docx(tmp_path / "ky2.docx", ISSUE_2),
    ]
    parsed = parse_legal_files(paths)

    assert [a.number for a in parsed.articles] == ["1", "2", "3"]
    art3 = parsed.articles[2]
    assert (art3.chapter, art3.chapter_title) == ("I", "NHỮNG QUY ĐỊNH CHUNG")
    assert [p.label for p in art3.clauses[0].points] == ["a", "b"]
    # phần đầu lặp lại của kỳ 2 không được lọt vào Điều 2
    assert "QUỐC HỘI" not in parsed.articles[1].full_text()
    assert parsed.preamble.startswith("LUẬT")
    assert parsed.closing.endswith("CHỦ TỊCH QUỐC HỘI")
    assert parsed.warnings == []


def test_quality_warnings_report_missing_articles(tmp_path):
    lines = ["Điều 1. A", "Nội dung.", "Điều 4. B", "Nội dung."]
    parsed = parse_legal_files([write_docx(tmp_path / "x.docx", lines)])
    assert any("Thiếu 2 số Điều" in w for w in parsed.warnings)


def test_numbering_gaps_ignores_letter_suffix():
    articles = [Article(number=n, title="") for n in ["1", "2", "2a", "4"]]
    assert numbering_gaps(articles) == [3]


def test_unsupported_format_is_rejected(tmp_path):
    path = tmp_path / "luat.doc"
    path.write_bytes(b"")
    with pytest.raises(ValueError, match="Chưa hỗ trợ"):
        parse_legal_files([path])
