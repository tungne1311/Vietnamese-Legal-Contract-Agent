"""vbpl.vn (CSDL quốc gia về văn bản pháp luật, Bộ Tư pháp): tìm văn bản và tình trạng hiệu lực.

Chỉ dùng phần được robots.txt cho phép:
- sitemap (https://vbpl.vn/sitemap.xml) để tìm URL văn bản theo số hiệu;
- trang chi tiết /van-ban/chi-tiet/... — có sẵn khối JSON-LD schema.org/Legislation
  chứa số hiệu, ngày ban hành và tình trạng hiệu lực.
Toàn văn trên vbpl.vn chỉ tải qua /api/ (bị robots.txt cấm) nên KHÔNG lấy ở đây.
"""

import io
import json
import logging
import re
import time
import xml.etree.ElementTree as ET
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Literal

from bs4 import BeautifulSoup

from legal_agent.legal_corpus.fetch import PoliteClient
from legal_agent.legal_corpus.models import VbplRecord
from legal_agent.legal_corpus.text import slugify

logger = logging.getLogger(__name__)

SITEMAP_INDEX_URL = "https://vbpl.vn/sitemap.xml"
DETAIL_PATH = "/van-ban/chi-tiet/"
ENGLISH_ID_PREFIX = "vbpqta_"  # bản dịch tiếng Anh dùng chung số hiệu → bỏ qua

LEGAL_FORCE_VI = {
    "InForce": "Còn hiệu lực",
    "PartiallyInForce": "Hết hiệu lực một phần",
    "NotInForce": "Hết hiệu lực toàn bộ",
}

Match = Literal["primary", "consolidated", "amendment"]


@dataclass
class VbplMatches:
    primary: list[str] = field(default_factory=list)
    consolidated: list[str] = field(default_factory=list)
    amendments: list[str] = field(default_factory=list)

    def add(self, kind: Match, url: str) -> None:
        target = {
            "primary": self.primary,
            "consolidated": self.consolidated,
            "amendment": self.amendments,
        }[kind]
        target.append(url)


class DocumentMatcher:
    """Phân loại URL trong sitemap so với một văn bản (dựa trên slug của vbpl.vn).

    - primary:      chính văn bản đó, vd 'bo-luat-dan-su-so-91-2015-qh13'
    - consolidated: văn bản hợp nhất của nó, vd 'van-ban-hop-nhat-...-hop-nhat-luat-...'
    - amendment:    văn bản cùng cấp sửa đổi, bổ sung nó (gợi ý, cần người kiểm tra)
    """

    def __init__(self, number: str, doc_type: str, title: str) -> None:
        self.token = slugify(number)
        self.type_slug = slugify(doc_type)
        self.title_slug = slugify(title)
        self.year = _number_year(number)
        self._token_re = re.compile(rf"(?:^|-){re.escape(self.token)}(?:-|$)")
        self._consolidated_re = re.compile(
            rf"hop-nhat-{re.escape(self.title_slug)}(?:-so-{re.escape(self.token)})?$"
        )
        # Bộ luật được sửa đổi bằng một Luật → chấp nhận cả 'luat-' lẫn 'bo-luat-'
        amend_type = self.type_slug.removeprefix("bo-")
        self._amend_prefixes = (f"{amend_type}-", f"bo-{amend_type}-")

    def classify(self, url: str) -> Match | None:
        slug = _document_slug(url)
        if slug is None:
            return None
        has_token = bool(self._token_re.search(slug))
        if slug.startswith("van-ban-hop-nhat"):
            if has_token or self._consolidated_re.search(slug):
                return "consolidated"
            return None
        if has_token and (
            slug.startswith(f"{self.title_slug}-")
            or slug.startswith(f"{self.type_slug}-so-{self.token}")
        ):
            return "primary"
        if "sua-doi" in slug and slug.startswith(self._amend_prefixes):
            if has_token:
                return "amendment"
            # Chỉ khớp theo tên luật: phải ban hành từ năm của văn bản trở đi, nếu không có thể
            # là văn bản sửa đổi luật CŨ cùng tên (vd Bộ luật Lao động 1994)
            year = _slug_year(slug)
            if f"cua-{self.title_slug}" in slug and year and self.year and year >= self.year:
                return "amendment"
        return None


def _number_year(number: str) -> int | None:
    """'45/2019/QH14' → 2019."""
    match = re.search(r"/(\d{4})/", number)
    return int(match.group(1)) if match else None


def _slug_year(slug: str) -> int | None:
    """Năm trong số hiệu của slug, vd '...-so-76-2025-qh15' → 2025."""
    match = re.search(r"-so-\d+[a-z]?-(\d{4})-", f"{slug}-")
    return int(match.group(1)) if match else None


def _document_slug(url: str) -> str | None:
    """'https://vbpl.vn/van-ban/chi-tiet/<slug>--<id>' → '<slug>'.

    Trả về None nếu không phải trang văn bản tiếng Việt.
    """
    _, sep, tail = url.partition(DETAIL_PATH)
    if not sep or "/" in tail:
        return None
    slug, _, doc_id = tail.rpartition("--")
    if not slug or doc_id.startswith(ENGLISH_ID_PREFIX):
        return None
    return slug


def central_sitemap_urls(index_xml: str) -> list[str]:
    """Lấy các sitemap văn bản TRUNG ƯƠNG trong sitemap index.

    vbpl.vn ghi chú '<!-- Trung ương -->' và '<!-- Địa phương -->' để chia nhóm; văn bản
    địa phương không cần cho dự án nên bỏ. Nếu không thấy ghi chú thì lấy tất cả.
    """
    central, _, _ = index_xml.partition("<!-- Địa phương -->")
    _, marker, after = central.partition("<!-- Trung ương -->")
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", after if marker else central)


def iter_sitemap_urls(sitemap_xml: bytes) -> Iterator[str]:
    for _, elem in ET.iterparse(io.BytesIO(sitemap_xml), events=("end",)):
        if elem.tag.endswith("}loc") and elem.text:
            yield elem.text.strip()
        elem.clear()


def parse_legislation_jsonld(html: str, url: str) -> VbplRecord | None:
    """Đọc khối JSON-LD @type=Legislation trên trang chi tiết của vbpl.vn."""
    soup = BeautifulSoup(html, "html.parser")
    for script in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(script.string or "")
        except json.JSONDecodeError:
            continue
        if isinstance(data, dict) and data.get("@type") == "Legislation":
            force = data.get("legislationLegalForce")
            return VbplRecord(
                url=url,
                name=data.get("name", ""),
                number=data.get("legislationIdentifier", ""),
                doc_type=data.get("legislationType", ""),
                issued=_parse_iso_date(data.get("legislationDate")),
                legal_force=force,
                legal_force_vi=LEGAL_FORCE_VI.get(force or "", force),
            )
    return None


def _parse_iso_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


class VbplClient:
    def __init__(self, http: PoliteClient, cache_dir: Path, sitemap_max_age_days: int) -> None:
        self._http = http
        self._cache_dir = cache_dir
        self._max_age_seconds = sitemap_max_age_days * 86_400

    def find_documents(self, matchers: dict[str, DocumentMatcher]) -> dict[str, VbplMatches]:
        """Quét các sitemap trung ương một lượt, phân loại URL cho tất cả văn bản cùng lúc."""
        results = {code: VbplMatches() for code in matchers}
        index_xml = self._cached(SITEMAP_INDEX_URL, "index.xml").decode("utf-8")
        sitemap_urls = central_sitemap_urls(index_xml)
        for i, sitemap_url in enumerate(sitemap_urls, start=1):
            logger.info("Quét sitemap vbpl.vn %d/%d", i, len(sitemap_urls))
            content = self._cached(sitemap_url, sitemap_url.rsplit("/", 1)[-1])
            for url in iter_sitemap_urls(content):
                for code, matcher in matchers.items():
                    kind = matcher.classify(url)
                    if kind:
                        results[code].add(kind, url)
        return results

    def fetch_record(self, url: str, save_to: Path | None = None) -> VbplRecord | None:
        html = self._http.get(url).text
        if save_to is not None:
            save_to.parent.mkdir(parents=True, exist_ok=True)
            save_to.write_text(html, encoding="utf-8")
        return parse_legislation_jsonld(html, url)

    def _cached(self, url: str, filename: str) -> bytes:
        path = self._cache_dir / filename
        if path.exists() and time.time() - path.stat().st_mtime < self._max_age_seconds:
            return path.read_bytes()
        content = self._http.get(url).content
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return content
