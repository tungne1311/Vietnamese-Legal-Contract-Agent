"""Chạy toàn bộ pipeline với website giả: vbpl.vn + Công báo + CDN."""

import json

import httpx
from docx_factory import ISSUE_1, ISSUE_2, docx_bytes

from legal_agent.config import Settings
from legal_agent.knowledge.models import LegalSource, TextSource
from legal_agent.legal_corpus import CorpusPipeline, LegalDocument, PoliteClient

DETAIL_URL = "https://vbpl.vn/van-ban/chi-tiet/luat-thuong-mai-so-36-2005-qh11--26117"
CONGBAO_URL = "https://congbao.chinhphu.vn/van-ban/van-ban-hop-nhat-so-113-vbhn-vpqh-46050.htm"

SITEMAP_INDEX = """<sitemapindex>
<!-- Trung ương --><sitemap><loc>https://vbpl.vn/sitemap/1.xml</loc></sitemap>
<!-- Địa phương --><sitemap><loc>https://vbpl.vn/sitemap/13.xml</loc></sitemap>
</sitemapindex>"""
SITEMAP_1 = f"""<?xml version="1.0"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
<url><loc>{DETAIL_URL}</loc></url>
<url><loc>https://vbpl.vn/van-ban/chi-tiet/luat-36-2005-qh11--vbpqta_5509</loc></url>
</urlset>"""
CONGBAO_PAGE = """<div class="box-section--main">
<span class="text">Ban hành: 27/08/2025 <span> - Hiệu lực: 01/01/1900</span></span>
<h1 class="title">Văn bản hợp nhất số 113/VBHN-VPQH hợp nhất Luật Thương mại.</h1></div>
<a href="https://cdn.example.vn/1.docx" data-atc="download" data-file="2025_1293_113.docx">1</a>
<a href="https://cdn.example.vn/2.docx" data-atc="download" data-file="2025_1295_113.docx">2</a>"""


def _website(fixture_text, requests: list[str]):
    pages = {
        "https://vbpl.vn/robots.txt": "User-Agent: *\nAllow: /\nDisallow: /api/\n",
        "https://vbpl.vn/sitemap.xml": SITEMAP_INDEX,
        "https://vbpl.vn/sitemap/1.xml": SITEMAP_1,
        DETAIL_URL: fixture_text("vbpl_detail.html"),
        "https://congbao.chinhphu.vn/robots.txt": "User-agent: *\nAllow: /",
        CONGBAO_URL: CONGBAO_PAGE,
    }
    files = {
        "https://cdn.example.vn/1.docx": docx_bytes(ISSUE_1),
        "https://cdn.example.vn/2.docx": docx_bytes(ISSUE_2),
    }

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requests.append(url)
        if url in pages:
            return httpx.Response(200, text=pages[url])
        if url in files:
            return httpx.Response(200, content=files[url])
        return httpx.Response(404)

    return httpx.MockTransport(handler)


def _sources() -> dict[str, LegalSource]:
    return {
        "LTM2005": LegalSource(
            title="Luật Thương mại",
            doc_type="Luật",
            number="36/2005/QH11",
            text_source=TextSource(congbao=CONGBAO_URL, version="VBHN 113/VBHN-VPQH"),
            verified=False,
        ),
        "TT10_2020": LegalSource(
            title="Thông tư hướng dẫn HĐLĐ",
            doc_type="Thông tư",
            number="10/2020/TT-BLĐTBXH",
            verified=False,
        ),
    }


def _run(tmp_path, fixture_text, sources, requests, **kwargs):
    settings = Settings(data_dir=tmp_path, request_delay_seconds=0)
    transport = _website(fixture_text, requests)
    with PoliteClient(settings.user_agent, delay_seconds=0, transport=transport) as http:
        return CorpusPipeline(settings, http).run(sources, **kwargs)


def test_pipeline_end_to_end(tmp_path, fixture_text):
    requests: list[str] = []
    results = {r.code: r for r in _run(tmp_path, fixture_text, _sources(), requests)}

    ltm = results["LTM2005"]
    assert ltm.error is None
    assert ltm.legal_force == "Hết hiệu lực một phần"
    assert ltm.vbpl_url == DETAIL_URL
    assert ltm.article_count == 3
    assert ltm.output_file == "processed/legal/LTM2005.json"

    document = LegalDocument.model_validate_json(
        (tmp_path / "processed/legal/LTM2005.json").read_text(encoding="utf-8")
    )
    assert [a.number for a in document.articles] == ["1", "2", "3"]
    assert document.version == "VBHN 113/VBHN-VPQH"
    assert document.effective is None  # ngày giữ chỗ 01/01/1900 bị bỏ qua
    assert document.source_files == ["2025_1293_113.docx", "2025_1295_113.docx"]

    tt10 = results["TT10_2020"]
    assert "Chưa khai báo nguồn toàn văn (text_source)" in tt10.warnings
    assert not any("/api/" in url or "13.xml" in url for url in requests)  # bị cấm / địa phương


def test_second_run_uses_cache_and_partial_run_keeps_report(tmp_path, fixture_text):
    first: list[str] = []
    _run(tmp_path, fixture_text, _sources(), first)

    second: list[str] = []
    only_ltm = {"LTM2005": _sources()["LTM2005"]}
    _run(tmp_path, fixture_text, only_ltm, second, check_status=False)
    assert not any("cdn.example.vn" in url or "congbao" in url for url in second)

    report = json.loads((tmp_path / "processed/legal/_report.json").read_text(encoding="utf-8"))
    assert {r["code"] for r in report["results"]} == {"LTM2005", "TT10_2020"}
