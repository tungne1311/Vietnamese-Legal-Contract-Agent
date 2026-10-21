from datetime import date

from legal_agent.legal_corpus.text import normalize_line, parse_vn_date, slugify


def test_slugify_matches_vbpl_slugs():
    assert slugify("Bộ luật Dân sự") == "bo-luat-dan-su"
    assert slugify("145/2020/NĐ-CP") == "145-2020-nd-cp"
    assert slugify("10/2020/TT-BLĐTBXH") == "10-2020-tt-bldtbxh"


def test_normalize_line_fixes_eth_lookalike_and_whitespace():
    # "Ð" (U+00D0) thường bị gõ nhầm thay cho "Đ" (U+0110)
    assert normalize_line("  Ðiều   68. Căn cứ ") == "Điều 68. Căn cứ"


def test_parse_vn_date():
    assert parse_vn_date("Ban hành: 14/12/2020") == date(2020, 12, 14)
    assert parse_vn_date("01-02-2021") == date(2021, 2, 1)
    assert parse_vn_date("01/01/1900") is None  # ngày giữ chỗ của Công báo
    assert parse_vn_date("không có ngày") is None
