"""Pipeline xây kho văn bản luật — chỉ điều phối, logic nằm ở fetch/, sources/, parsing/.

Với mỗi văn bản trong legal_sources.yaml:
1. vbpl.vn  → tình trạng hiệu lực + gợi ý văn bản hợp nhất/sửa đổi      (sources/vbpl.py)
2. Công báo → tải toàn văn mọi kỳ Công báo, hoặc dùng file khai báo tay  (sources/congbao.py)
3. Tách cấu trúc → data/processed/legal/<MÃ>.json                        (parsing/)
4. Gộp kết quả vào data/processed/legal/_report.json (chạy --only không làm mất dòng khác).

Bản tải về nằm trong data/raw/legal/ và được dùng lại ở lần sau (trừ khi refresh).
"""

import json
import logging
from datetime import UTC, date, datetime
from pathlib import Path

import httpx

from legal_agent.config import Settings
from legal_agent.knowledge.models import LegalSource, TextSource
from legal_agent.legal_corpus.fetch import PoliteClient, RobotsDisallowedError
from legal_agent.legal_corpus.models import CrawlResult, LegalDocument, VbplRecord
from legal_agent.legal_corpus.parsing import parse_legal_files
from legal_agent.legal_corpus.sources import (
    CongbaoClient,
    DocumentMatcher,
    VbplClient,
    VbplMatches,
)

logger = logging.getLogger(__name__)

REPORT_FILE = "_report.json"


class CorpusPipeline:
    def __init__(self, settings: Settings, http: PoliteClient) -> None:
        self._data_dir = settings.data_dir
        self._raw_dir = settings.raw_dir / "legal"
        self._out_dir = settings.processed_dir / "legal"
        self._vbpl = VbplClient(
            http, self._raw_dir / "vbpl_sitemaps", settings.sitemap_max_age_days
        )
        self._congbao = CongbaoClient(http, self._raw_dir)

    def run(
        self,
        sources: dict[str, LegalSource],
        *,
        refresh: bool = False,
        check_status: bool = True,
    ) -> list[CrawlResult]:
        matches = self._find_on_vbpl(sources) if check_status else None
        results = [
            self._process(code, source, matches.get(code) if matches else None, refresh=refresh)
            for code, source in sources.items()
        ]
        self._update_report(results)
        return results

    def _process(
        self, code: str, source: LegalSource, matches: VbplMatches | None, *, refresh: bool
    ) -> CrawlResult:
        logger.info("== %s (%s)", code, source.number)
        result = CrawlResult(code=code, number=source.number, crawled_at=datetime.now(UTC))
        try:
            record = self._check_status(code, source, matches, result) if matches else None
            if source.text_source is None:
                result.warnings.append("Chưa khai báo nguồn toàn văn (text_source)")
                return result

            document = self._build_document(code, source, source.text_source, record, refresh)
            result.output_file = self._write_document(document)
            result.text_version = document.version
            result.article_count = len(document.articles)
            result.warnings.extend(document.warnings)
        except Exception as exc:  # ranh giới của lô: một văn bản lỗi không làm dừng cả lô
            logger.exception("%s: lỗi", code)
            result.error = f"{type(exc).__name__}: {exc}"
        return result

    # --- vbpl.vn: tình trạng hiệu lực ----------------------------------------------

    def _find_on_vbpl(self, sources: dict[str, LegalSource]) -> dict[str, VbplMatches] | None:
        matchers = {
            code: DocumentMatcher(s.number, s.doc_type, s.title) for code, s in sources.items()
        }
        try:
            return self._vbpl.find_documents(matchers)
        except (httpx.HTTPError, RobotsDisallowedError) as exc:
            logger.error("Không quét được sitemap vbpl.vn: %s — bỏ qua bước kiểm tra hiệu lực", exc)
            return None

    def _check_status(
        self, code: str, source: LegalSource, matches: VbplMatches, result: CrawlResult
    ) -> VbplRecord | None:
        result.consolidated_candidates = matches.consolidated
        result.amendment_candidates = matches.amendments
        if not matches.primary:
            result.warnings.append("Không tìm thấy văn bản trên vbpl.vn")
            return None
        if len(matches.primary) > 1:
            result.warnings.append(f"{len(matches.primary)} URL khớp trên vbpl.vn, dùng URL đầu")

        record = self._vbpl.fetch_record(
            matches.primary[0], save_to=self._raw_dir / code / "vbpl.html"
        )
        if record is None:
            result.warnings.append("Trang vbpl.vn không có thông tin hiệu lực (JSON-LD)")
            return None
        result.vbpl_url = record.url
        result.legal_force = record.legal_force_vi
        if record.number and record.number != source.number:
            result.warnings.append(f"Số hiệu trên vbpl.vn là '{record.number}', khác với khai báo")
        return record

    # --- toàn văn ---------------------------------------------------------------------

    def _build_document(
        self,
        code: str,
        source: LegalSource,
        text_source: TextSource,
        record: VbplRecord | None,
        refresh: bool,
    ) -> LegalDocument:
        paths, issued, effective = self._resolve_files(code, text_source, refresh)
        parsed = parse_legal_files(paths)
        return LegalDocument(
            code=code,
            number=source.number,
            title=source.title,
            doc_type=source.doc_type,
            version=text_source.version,
            source_url=text_source.congbao,
            source_files=[p.name for p in paths],
            issued=record.issued if record and record.issued else issued,
            effective=effective or source.effective_from,
            legal_force=record.legal_force_vi if record else None,
            vbpl_url=record.url if record else None,
            retrieved_at=datetime.now(UTC),
            preamble=parsed.preamble,
            amended_by=parsed.amended_by,
            articles=parsed.articles,
            closing=parsed.closing,
            footnotes=parsed.footnotes,
            warnings=parsed.warnings,
        )

    def _resolve_files(
        self, code: str, text_source: TextSource, refresh: bool
    ) -> tuple[list[Path], date | None, date | None]:
        """Các file toàn văn cần đọc + ngày ban hành/hiệu lực (nếu nguồn có)."""
        if text_source.congbao:
            fetched = self._congbao.fetch_document(text_source.congbao, code, refresh=refresh)
            return fetched.paths, fetched.page.issued, fetched.page.effective
        if text_source.file:
            return [self._data_dir / text_source.file], None, None
        raise ValueError("text_source không có nguồn")  # TextSource đã chặn trường hợp này

    # --- ghi kết quả --------------------------------------------------------------------

    def _write_document(self, document: LegalDocument) -> str:
        path = self._out_dir / f"{document.code}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(document.model_dump_json(indent=2), encoding="utf-8")
        return path.relative_to(self._data_dir).as_posix()

    def _update_report(self, results: list[CrawlResult]) -> None:
        """Gộp kết quả lần chạy này vào báo cáo cũ (theo mã văn bản)."""
        path = self._out_dir / REPORT_FILE
        entries: dict[str, dict] = {}
        if path.exists():
            try:
                entries = {e["code"]: e for e in json.loads(path.read_text("utf-8"))["results"]}
            except (json.JSONDecodeError, KeyError, TypeError):
                logger.warning("Báo cáo cũ không đọc được, tạo báo cáo mới")
        for result in results:
            entries[result.code] = result.model_dump(mode="json")

        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"updated_at": datetime.now(UTC).isoformat(), "results": list(entries.values())}
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
