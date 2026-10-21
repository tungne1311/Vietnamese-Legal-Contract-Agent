"""Trích dẫn căn cứ pháp lý từ kho văn bản đã xây.

Cú pháp tham chiếu (dùng trong checklist.yaml):
    "LTM2005#D301"       Điều 301 Luật Thương mại
    "BLLD2019#D21.1"     khoản 1 Điều 21 Bộ luật Lao động
    "BLLD2019#D21.1.đ"   điểm đ khoản 1 Điều 21
    "LSHTT#D86a"         Điều 86a (Điều được bổ sung)
    "LBVDLCN2025#?"      chưa xác định điều cụ thể
"""

import re
from dataclasses import dataclass
from pathlib import Path

from legal_agent.legal_corpus.models import LegalDocument

_REF_RE = re.compile(
    r"^(?P<code>[A-Za-z0-9_]+)#D(?P<article>\d+[a-zđ]?)"
    r"(?:\.(?P<clause>\d+))?(?:\.(?P<point>[a-zđ]))?$"
)


class CitationError(Exception):
    """Tham chiếu sai cú pháp hoặc không có trong văn bản."""


@dataclass(frozen=True)
class LegalRef:
    code: str
    article: str
    clause: str | None = None
    point: str | None = None

    @classmethod
    def parse(cls, text: str) -> "LegalRef":
        match = _REF_RE.match(text)
        if not match:
            raise CitationError(f"Sai cú pháp tham chiếu: '{text}'")
        return cls(match["code"], match["article"], match["clause"], match["point"])

    def __str__(self) -> str:
        label = f"Điều {self.article}"
        if self.clause:
            label = f"khoản {self.clause} {label}"
        if self.point:
            label = f"điểm {self.point} {label}"
        return f"{label} ({self.code})"


def resolve(ref: LegalRef, document: LegalDocument) -> str:
    """Nội dung nguyên văn của Điều / khoản / điểm được tham chiếu."""
    article = next((a for a in document.articles if a.number == ref.article), None)
    if article is None:
        raise CitationError(f"{document.code} không có Điều {ref.article}")
    if ref.clause is None:
        return article.full_text()

    clause = next((c for c in article.clauses if c.label == ref.clause), None)
    if clause is None:
        raise CitationError(f"Điều {ref.article} {document.code} không có khoản {ref.clause}")
    if ref.point is None:
        return f"{article.heading}\n{clause.full_text()}"

    point = next((p for p in clause.points if p.label == ref.point), None)
    if point is None:
        raise CitationError(
            f"Khoản {ref.clause} Điều {ref.article} {document.code} không có điểm {ref.point}"
        )
    return f"{article.heading}\n{clause.label}. {clause.text}\n{point.label}) {point.text}"


class LegalCorpus:
    """Các văn bản đã tách cấu trúc trong data/processed/legal/<MÃ>.json (đọc khi cần)."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._cache: dict[str, LegalDocument | None] = {}

    def get(self, code: str) -> LegalDocument | None:
        if code not in self._cache:
            path = self._directory / f"{code}.json"
            self._cache[code] = (
                LegalDocument.model_validate_json(path.read_text(encoding="utf-8"))
                if path.exists()
                else None
            )
        return self._cache[code]

    def cite(self, ref_text: str) -> str:
        ref = LegalRef.parse(ref_text)
        document = self.get(ref.code)
        if document is None:
            raise CitationError(f"Chưa có toàn văn của {ref.code} (chạy legal-agent corpus crawl)")
        return resolve(ref, document)


def check_references(
    references: dict[str, list[str]], corpus: LegalCorpus
) -> tuple[list[str], list[str]]:
    """Kiểm tra mọi tham chiếu tồn tại trong kho văn bản.

    references: {mã item: [tham chiếu]}. Trả về (lỗi, việc cần làm).
    "#?" và văn bản chưa có toàn văn là việc cần làm, không phải lỗi.
    """
    errors: list[str] = []
    todos: list[str] = []
    for owner, refs in references.items():
        for text in refs:
            if text.endswith("#?"):
                continue  # validate_knowledge đã báo phần này
            try:
                ref = LegalRef.parse(text)
                document = corpus.get(ref.code)
                if document is None:
                    todos.append(f"{owner}: chưa có toàn văn để kiểm tra '{text}'")
                    continue
                resolve(ref, document)
            except CitationError as exc:
                errors.append(f"{owner}: {exc}")
    return errors, todos
