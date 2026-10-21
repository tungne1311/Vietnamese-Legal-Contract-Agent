from datetime import date

from legal_agent.legal_corpus.sources.congbao import CongbaoFile, parse_page, select_files

URL = "https://congbao.chinhphu.vn/van-ban/nghi-dinh-so-145-2020-nd-cp-32732/33806.htm"


def test_parse_page_reads_title_dates_and_unique_files(fixture_text):
    page = parse_page(fixture_text("congbao_page.html"), URL)
    assert page.title == "Nghị định số 145/2020/NĐ-CP quy định chi tiết"
    assert page.issued == date(2020, 12, 14)
    assert page.effective == date(2021, 2, 1)
    assert [f.name for f in page.files] == [
        "2020_1203 + 1204_145-2020-NĐ-CP.doc",
        "2020_1203 + 1204_145-2020-NĐ-CP.pdf",
        "2020_1205 + 1206_145-2020-NĐ-CP.pdf",
        "2020_1205 + 1206_145-2020-NĐ-CP.docx",
    ]


def test_select_files_prefers_docx_then_pdf_and_keeps_issue_order(fixture_text):
    page = parse_page(fixture_text("congbao_page.html"), URL)
    assert [f.name for f in select_files(page.files)] == [
        "2020_1203 + 1204_145-2020-NĐ-CP.pdf",  # .doc nhị phân bị bỏ qua
        "2020_1205 + 1206_145-2020-NĐ-CP.docx",
    ]


def test_placeholder_effective_date_is_ignored():
    html = (
        '<div class="box-section--main"><span class="text">'
        "Ban hành: 27/08/2025 - Hiệu lực: 01/01/1900</span></div>"
    )
    page = parse_page(html, URL)
    assert page.issued == date(2025, 8, 27)
    assert page.effective is None


def test_safe_name_has_no_path_separators():
    f = CongbaoFile(name="2026_131_18/VBHN-VPQH.docx", url="https://x")
    assert f.safe_name == "2026_131_18_VBHN-VPQH.docx"
