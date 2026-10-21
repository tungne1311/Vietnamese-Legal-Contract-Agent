"""congbao.chinhphu.vn (Công báo Chính phủ): lấy toàn văn văn bản.

Trang văn bản có tiêu đề, ngày ban hành/hiệu lực và link tải từng kỳ Công báo
(một văn bản dài có thể đăng nhiều kỳ) ở các định dạng .docx/.doc/.pdf.
robots.txt: 'Allow: /'. File tải từ CDN g7.cdnchinhphu.vn (không có robots.txt).
"""

import logging
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path, PurePosixPath
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from legal_agent.legal_corpus.fetch import PoliteClient
from legal_agent.legal_corpus.text import normalize_line, parse_vn_date

logger = logging.getLogger(__name__)

# .doc (Word 97) là định dạng nhị phân, không đọc được bằng thư viện thuần Python → bỏ qua
FORMAT_PREFERENCE = (".docx", ".pdf")


@dataclass(frozen=True)
class CongbaoFile:
    name: str
    url: str

    @property
    def stem(self) -> str:
        return self.name.rsplit(".", 1)[0]

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.name).suffix.lower()

    @property
    def safe_name(self) -> str:
        """Tên file lưu đĩa: '2026_131_18/VBHN-VPQH.docx' → '2026_131_18_VBHN-VPQH.docx'."""
        return re.sub(r"[^\w.\-+]+", "_", self.name).strip("_")


@dataclass(frozen=True)
class CongbaoPage:
    url: str
    title: str
    issued: date | None
    effective: date | None
    files: list[CongbaoFile]


@dataclass(frozen=True)
class CongbaoDocument:
    page: CongbaoPage
    paths: list[Path]  # file toàn văn đã tải, theo thứ tự các kỳ Công báo


def parse_page(html: str, url: str) -> CongbaoPage:
    soup = BeautifulSoup(html, "html.parser")
    title_tag = soup.select_one("h1.title")
    title = normalize_line(title_tag.get_text(" ")) if title_tag else ""

    issued = effective = None
    dates_tag = soup.select_one(".box-section--main .text")
    if dates_tag:
        dates_text = normalize_line(dates_tag.get_text(" "))
        issued_text, _, effective_text = dates_text.partition("Hiệu lực")
        issued = parse_vn_date(issued_text)
        effective = parse_vn_date(effective_text)

    files: dict[str, CongbaoFile] = {}
    for link in soup.select('a[data-atc="download"][data-file]'):
        name = normalize_line(link["data-file"])
        if name not in files and link.get("href"):
            files[name] = CongbaoFile(name=name, url=urljoin(url, link["href"]))

    return CongbaoPage(
        url=url, title=title, issued=issued, effective=effective, files=list(files.values())
    )


def select_files(files: list[CongbaoFile]) -> list[CongbaoFile]:
    """Mỗi kỳ Công báo chọn một file theo FORMAT_PREFERENCE, giữ đúng thứ tự trên trang."""
    by_issue: dict[str, list[CongbaoFile]] = {}
    for f in files:
        by_issue.setdefault(f.stem, []).append(f)

    selected = []
    for candidates in by_issue.values():
        for suffix in FORMAT_PREFERENCE:
            match = next((f for f in candidates if f.suffix == suffix), None)
            if match:
                selected.append(match)
                break
    return selected


class CongbaoClient:
    """Tải trang văn bản và file toàn văn, lưu cache trong <cache_dir>/<key>/."""

    def __init__(self, http: PoliteClient, cache_dir: Path) -> None:
        self._http = http
        self._cache_dir = cache_dir

    def fetch_document(self, url: str, key: str, *, refresh: bool = False) -> CongbaoDocument:
        doc_dir = self._cache_dir / key
        page_path = doc_dir / "congbao.html"
        if refresh or not page_path.exists():
            page_path.parent.mkdir(parents=True, exist_ok=True)
            page_path.write_text(self._http.get(url).text, encoding="utf-8")
        page = parse_page(page_path.read_text(encoding="utf-8"), url)

        files = select_files(page.files)
        if not files:
            raise ValueError(f"Trang Công báo không có file .docx/.pdf để tải: {url}")
        paths = [self._download(f, doc_dir / "files" / f.safe_name, refresh=refresh) for f in files]
        return CongbaoDocument(page=page, paths=paths)

    def _download(self, file: CongbaoFile, dest: Path, *, refresh: bool) -> Path:
        if dest.exists() and not refresh:
            return dest
        logger.info("Tải %s", dest.name)
        return self._http.download(file.url, dest)
