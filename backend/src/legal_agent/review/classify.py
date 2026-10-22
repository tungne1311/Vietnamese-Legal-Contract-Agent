"""Nhận diện loại điều khoản (taxonomy) cho từng Điều của hợp đồng.

Tầng 1 — TÊN Điều: khớp tên, `aliases`, `keywords` của từng loại trong taxonomy.yaml.
    Khớp cụm DÀI nhất trước ("trách nhiệm do vi phạm hợp đồng" thắng "trách nhiệm"); một tên
    có thể ra nhiều loại ("Phạt vi phạm và bồi thường thiệt hại"); một cụm thuộc nhiều loại thì
    lấy loại đứng trước trong taxonomy mà loại hợp đồng được phép có ("hiệu lực" trong HĐLĐ →
    dieu_khoan_cuoi).
Tầng 2 — NỘI DUNG, khi tên Điều không nói lên gì ("Cam kết khác", "Chế độ làm việc"): tìm Điều
    có nhãn giống nhất (embedding) trong các hợp đồng đã gắn nhãn, lấy loại của Điều đó.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from legal_agent.knowledge.models import Taxonomy
from legal_agent.review.models import ClassifyMethod

# Phần thông tin các bên (chu_the) nằm ở đầu hợp đồng, không phải một Điều; "Bên A" trong tên
# Điều ("Trách nhiệm của Bên A") không có nghĩa là Điều nói về chủ thể
_NOT_FOR_ARTICLES = {"chu_the"}
_PUNCTUATION_RE = re.compile(r"[^\w%]+")


@dataclass(frozen=True)
class LabelledExample:
    """Một Điều đã gắn nhãn — dùng cho tầng 2."""

    source: str  # id hợp đồng chứa Điều này
    contract_type: str
    text: str  # tên + nội dung
    clause_types: tuple[str, ...]


def normalize(text: str) -> list[str]:
    """Chữ thường, chuẩn Unicode NFC, bỏ dấu câu → danh sách âm tiết."""
    return _PUNCTUATION_RE.sub(" ", unicodedata.normalize("NFC", text).lower()).split()


class ClauseClassifier:
    def __init__(
        self,
        taxonomy: Taxonomy,
        examples: Sequence[LabelledExample] = (),
        embedder=None,  # retrieval.Embedder; None = chỉ dùng tầng 1
        example_vectors: np.ndarray | None = None,
    ) -> None:
        self._allowed = {c.code: set(c.contract_types) for c in taxonomy.clause_types}
        order = [c.code for c in taxonomy.clause_types if c.code not in _NOT_FOR_ARTICLES]
        phrases: dict[tuple[str, ...], list[str]] = {}
        for clause in taxonomy.clause_types:
            if clause.code in _NOT_FOR_ARTICLES:
                continue
            for phrase in [clause.name, *clause.aliases, *clause.keywords]:
                codes = phrases.setdefault(tuple(normalize(phrase)), [])
                if clause.code not in codes:
                    codes.append(clause.code)
        # cụm dài trước; cùng cụm → thứ tự trong taxonomy
        self._phrases = sorted(
            ((p, sorted(c, key=order.index)) for p, c in phrases.items() if p),
            key=lambda item: -len(item[0]),
        )
        self._examples = list(examples)
        self._embedder = embedder
        if embedder is not None and self._examples and example_vectors is None:
            example_vectors = embedder.embed([e.text for e in self._examples])
        self._vectors = example_vectors

    def classify(
        self, title: str, text: str, contract_type: str | None, *, exclude_source: str = ""
    ) -> tuple[list[str], ClassifyMethod]:
        """exclude_source: bỏ các Điều mẫu của chính hợp đồng này (để chấm điểm công bằng)."""
        if types := self.from_title(title, contract_type):
            return types, "title"
        if types := self.from_content(f"{title}\n{text}", contract_type, exclude_source):
            return types, "content"
        return [], "none"

    def from_title(self, title: str, contract_type: str | None) -> list[str]:
        tokens = normalize(title)
        taken = [False] * len(tokens)
        found: list[tuple[int, str]] = []
        for phrase, codes in self._phrases:
            n = len(phrase)
            for start in range(len(tokens) - n + 1):
                if tuple(tokens[start : start + n]) != phrase or any(taken[start : start + n]):
                    continue
                code = next((c for c in codes if self._fits(c, contract_type)), None)
                if code:
                    taken[start : start + n] = [True] * n
                    found.append((start, code))
        return list(dict.fromkeys(code for _, code in sorted(found)))

    def from_content(
        self, text: str, contract_type: str | None, exclude_source: str = ""
    ) -> list[str]:
        if self._embedder is None or self._vectors is None or not self._examples:
            return []
        query = self._embedder.embed([text])[0]
        scores = self._vectors @ query  # vector đã chuẩn hóa độ dài 1 → tích vô hướng = cosine
        for index in np.argsort(-scores):
            example = self._examples[index]
            if example.source == exclude_source:
                continue
            types = [c for c in example.clause_types if self._fits(c, contract_type)]
            if types:
                return types
        return []

    def _fits(self, code: str, contract_type: str | None) -> bool:
        return contract_type is None or contract_type in self._allowed.get(code, ())
