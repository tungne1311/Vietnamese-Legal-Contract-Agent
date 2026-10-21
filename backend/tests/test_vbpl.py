from datetime import date

import pytest

from legal_agent.legal_corpus.sources.vbpl import (
    DocumentMatcher,
    central_sitemap_urls,
    iter_sitemap_urls,
    parse_legislation_jsonld,
)

BASE = "https://vbpl.vn/van-ban/chi-tiet/"


@pytest.mark.parametrize(
    ("matcher_args", "slug", "expected"),
    [
        # chính văn bản
        (
            ("91/2015/QH13", "Bộ luật", "Bộ luật Dân sự"),
            "bo-luat-dan-su-so-91-2015-qh13--95942",
            "primary",
        ),
        (
            ("145/2020/NĐ-CP", "Nghị định", "Nghị định quy định chi tiết BLLĐ"),
            "nghi-dinh-so-145-2020-nd-cp-quy-dinh-chi-tiet-va-huong-dan--152668",
            "primary",
        ),
        (
            ("50/2005/QH11", "Luật", "Luật Sở hữu trí tuệ"),
            "luat-so-huu-tri-tue-so-50-2005-qh11--16748",
            "primary",
        ),
        # Nghị quyết trùng số với Bộ luật → không phải
        (
            ("91/2015/QH13", "Bộ luật", "Bộ luật Dân sự"),
            "nghi-quyet-so-91-2015-qh13-ve-chuong-trinh-hoat-dong-giam-sat--70827",
            None,
        ),
        # bản dịch tiếng Anh → bỏ qua
        (("36/2005/QH11", "Luật", "Luật Thương mại"), "luat-36-2005-qh11--vbpqta_5509", None),
        # văn bản hợp nhất
        (
            ("41/2024/QH15", "Luật", "Luật Bảo hiểm xã hội"),
            "van-ban-hop-nhat-so-19-vbhn-vpqh-2026-hop-nhat-luat-bao-hiem-xa-hoi-so-41-2024-qh15--ff9c",
            "consolidated",
        ),
        # luật sửa đổi (không nhắc số hiệu, chỉ nhắc tên luật)
        (
            ("59/2020/QH14", "Luật", "Luật Doanh nghiệp"),
            "luat-sua-doi-bo-sung-mot-so-dieu-cua-luat-doanh-nghiep-so-76-2025-qh15--1",
            "amendment",
        ),
        # luật năm 2006 sửa Bộ luật Lao động CŨ cùng tên → không phải sửa đổi BLLĐ 2019
        (
            ("45/2019/QH14", "Bộ luật", "Bộ luật Lao động"),
            "luat-sua-doi-bo-sung-mot-so-dieu-cua-bo-luat-lao-dong-so-74-2006-qh11--14837",
            None,
        ),
        # nghị quyết chỉ dẫn chiếu tới luật → không phải
        (
            ("41/2024/QH15", "Luật", "Luật Bảo hiểm xã hội"),
            "nghi-quyet-so-78-2025-ubtvqh15-ve-viec-ghi-nhan-truoc-ngay-luat-bao-hiem-xa-hoi-so-41-2024-qh15-co-hieu-luc--179965",
            None,
        ),
    ],
)
def test_document_matcher_classifies_sitemap_urls(matcher_args, slug, expected):
    assert DocumentMatcher(*matcher_args).classify(BASE + slug) == expected


def test_only_central_sitemaps_are_scanned():
    index = """<sitemapindex>
      <!-- Trang tĩnh --><sitemap><loc>https://vbpl.vn/sitemap/0.xml</loc></sitemap>
      <!-- Trung ương --><sitemap><loc>https://vbpl.vn/sitemap/1.xml</loc></sitemap>
      <sitemap><loc>https://vbpl.vn/sitemap/2.xml</loc></sitemap>
      <!-- Địa phương --><sitemap><loc>https://vbpl.vn/sitemap/13.xml</loc></sitemap>
    </sitemapindex>"""
    assert central_sitemap_urls(index) == [
        "https://vbpl.vn/sitemap/1.xml",
        "https://vbpl.vn/sitemap/2.xml",
    ]


def test_iter_sitemap_urls():
    xml = (
        b'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        b"<url><loc>https://vbpl.vn/a</loc></url><url><loc> https://vbpl.vn/b </loc></url></urlset>"
    )
    assert list(iter_sitemap_urls(xml)) == ["https://vbpl.vn/a", "https://vbpl.vn/b"]


def test_parse_legislation_jsonld(fixture_text):
    url = BASE + "luat-thuong-mai-so-36-2005-qh11--26117"
    record = parse_legislation_jsonld(fixture_text("vbpl_detail.html"), url)
    assert record is not None
    assert record.number == "36/2005/QH11"
    assert record.doc_type == "Luật"
    assert record.issued == date(2005, 6, 14)
    assert record.legal_force == "PartiallyInForce"
    assert record.legal_force_vi == "Hết hiệu lực một phần"


def test_parse_legislation_jsonld_returns_none_without_legislation_block():
    assert parse_legislation_jsonld("<html><body>Đang tải</body></html>", BASE + "x--1") is None
