"""Nhận diện loại điều khoản (taxonomy) cho từng Điều của hợp đồng.

Tầng 1 — TÊN Điều: khớp tên, `aliases`, `keywords` của từng loại trong taxonomy.yaml.
    Khớp cụm DÀI nhất trước ("trách nhiệm do vi phạm hợp đồng" thắng "trách nhiệm"); một tên
    có thể ra nhiều loại ("Phạt vi phạm và bồi thường thiệt hại"); một cụm thuộc nhiều loại thì
    lấy loại đứng trước trong taxonomy mà loại hợp đồng được phép có ("hiệu lực" trong HĐLĐ →
    dieu_khoan_cuoi).
Tầng 2 — NỘI DUNG, khi tên Điều không nói lên gì ("Cam kết khác", "Chế độ làm việc"): tìm Điều
    có nhãn giống nhất (embedding) trong các hợp đồng đã gắn nhãn, lấy loại của Điều đó.
Tầng 3 — TỪNG ĐOẠN của Điều (`paragraph_topics`): hợp đồng thật hay gộp nhiều chủ đề vào một Điều
    (BHXH, nâng lương nằm trong "Tiền lương"; thanh toán nằm trong "Điều khoản thi hành"). Hai
    mức tin cậy:
    - chắc chắn: đoạn mở đầu bằng nhãn ("Chế độ nâng lương (…): …"), hoặc rất giống một Điều mẫu;
    - có nhắc tới: đoạn chứa cụm từ của loại VÀ giống các Điều mẫu của chính loại đó.
    Ngưỡng chọn trên bộ hợp đồng thử (docs/review.md).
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
# Không phải chủ đề của một Điều: thông tin các bên, phần "Căn cứ" (việc 5.4)
_NOT_FOR_ARTICLES = {"chu_the", "can_cu"}
_PUNCTUATION_RE = re.compile(r"[^\w%]+")

# --- Tầng 3: chủ đề theo từng đoạn ---
CONFIDENT_SIMILARITY = 0.75  # đoạn giống một Điều mẫu tới mức này: 0 lần gán thừa trên bộ thử
MENTION_SIMILARITY = 0.55  # thấp nhất mà bộ thử chỉ mất 1/48 rủi ro "thiếu" cài sẵn
SHORT_LABEL_WORDS = 8  # nhãn đầu đoạn dài hơn thế này: chỉ nhận cụm từ đủ dài
LONG_PHRASE_WORDS = 4
_MARKER_RE = re.compile(r"^\s*(?:[-–+•*]|\d+(?:\.\d+)*[.)]?|[a-zđ][.)])\s*")
_BLANK_RUN_RE = re.compile(r"[.…_]{4,}")  # ô để trống trong mẫu: "Mức lương…………"
_PARENTHESES_RE = re.compile(r"\([^()]*\)")


def paragraph_label(line: str) -> str | None:
    """Nhãn mở đầu một đoạn: phần trước dấu ":" hoặc trước ô trống ("Hỗ trợ học nghề ………").

    Bỏ số thứ tự và phần chú thích trong ngoặc. Dòng định nghĩa (“Biên bản nghiệm thu”: là…)
    không phải nhãn.
    """
    core = _MARKER_RE.sub("", line, count=1)
    if core[:1] in "“\"'‘":
        return None
    blank = _BLANK_RUN_RE.search(core)
    colon = core.find(":")
    cut = min((i for i in (colon, blank.start() if blank else -1) if i >= 0), default=-1)
    if cut < 0:
        return None
    return _PARENTHESES_RE.sub(" ", core[:cut]).strip() or None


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
        self._order = order
        self._sources = np.array([e.source for e in self._examples])
        self._examples_of = {
            code: np.array([code in e.clause_types for e in self._examples], dtype=bool)
            for code in order
        }

    def classify(
        self, title: str, text: str, contract_type: str | None, *, exclude_source: str = ""
    ) -> tuple[list[str], ClassifyMethod]:
        """exclude_source: bỏ các Điều mẫu của chính hợp đồng này (để chấm điểm công bằng)."""
        if types := self.from_title(title, contract_type):
            return types, "title"
        if types := self.from_content(f"{title}\n{text}", contract_type, exclude_source):
            return types, "content"
        return [], "none"

    def from_title(self, title: str, contract_type: str | None, *, min_words: int = 1) -> list[str]:
        """min_words: chỉ khớp cụm có ít nhất chừng này âm tiết (dùng cho nhãn dài)."""
        tokens = normalize(title)
        taken = [False] * len(tokens)
        found: list[tuple[int, str]] = []
        for phrase, codes in self._phrases:
            n = len(phrase)
            if n < min_words:
                break  # đã xếp cụm dài trước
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

    def paragraph_topics(
        self, lines: Sequence[str], contract_type: str | None, *, exclude_source: str = ""
    ) -> tuple[list[str], list[str]]:
        """(chắc chắn, có nhắc tới) — loại điều khoản tìm thấy trong các đoạn của một Điều.

        Không có embedding thì chỉ còn tín hiệu nhãn đầu đoạn.
        """
        confident: set[str] = set()
        mentioned: set[str] = set()
        for line in lines:
            if label := paragraph_label(line):
                short = len(label.split()) <= SHORT_LABEL_WORDS
                min_words = 1 if short else LONG_PHRASE_WORDS
                confident.update(self.from_title(label, contract_type, min_words=min_words))
        if self._embedder is not None and self._vectors is not None and self._examples and lines:
            usable = self._sources != exclude_source
            for line, vector in zip(lines, self._embedder.embed(list(lines)), strict=True):
                scores = np.where(usable, self._vectors @ vector, -1.0)
                best = int(np.argmax(scores))
                if scores[best] >= CONFIDENT_SIMILARITY:
                    confident.update(
                        c for c in self._examples[best].clause_types if self._fits(c, contract_type)
                    )
                for code in self._phrases_in(normalize(line), contract_type):
                    of_code = self._examples_of[code]
                    if of_code.any() and scores[of_code].max() >= MENTION_SIMILARITY:
                        mentioned.add(code)
        return (
            [c for c in self._order if c in confident],
            [c for c in self._order if c in mentioned and c not in confident],
        )

    def _phrases_in(self, tokens: list[str], contract_type: str | None) -> set[str]:
        """Loại có cụm từ (từ 2 âm tiết) xuất hiện trong đoạn."""
        found: set[str] = set()
        for phrase, codes in self._phrases:
            n = len(phrase)
            if n < 2:
                break
            if any(tuple(tokens[i : i + n]) == phrase for i in range(len(tokens) - n + 1)):
                found.update(c for c in codes if self._fits(c, contract_type))
        return found

    def _fits(self, code: str, contract_type: str | None) -> bool:
        return contract_type is None or contract_type in self._allowed.get(code, ())
