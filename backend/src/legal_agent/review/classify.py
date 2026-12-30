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
Tầng 4 — TỪNG KHOẢN của Điều (`clause_topics`, việc 5.6): mỗi khoản (kèm các điểm của nó) so với
    các khoản mẫu đã gắn nhãn; khoản giống nhất mang loại khác loại của Điều, đủ giống, và khoản
    không giống loại của chính Điều hơn → hỏi thêm checklist của loại đó ở Điều này. So với khoản
    mẫu chứ không với cả Điều mẫu, nên một khoản thanh toán nằm trong "Điều khoản chung" vẫn được
    nhận ra dù không có nhãn đầu đoạn. Ngưỡng chọn trên phần tune của bộ "trộn khoản"
    (`review eval-mixed`, docs/review.md).
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from legal_agent.contract_reader.structure import build_article
from legal_agent.knowledge.models import Taxonomy
from legal_agent.review.models import ClassifyMethod, ClauseTopic

# Phần thông tin các bên (chu_the) nằm ở đầu hợp đồng, không phải một Điều; "Bên A" trong tên
# Điều ("Trách nhiệm của Bên A") không có nghĩa là Điều nói về chủ thể
# Không phải chủ đề của một Điều: thông tin các bên, phần "Căn cứ" (việc 5.4), rủi ro ngoài
# checklist (việc 5.5)
_NOT_FOR_ARTICLES = {"chu_the", "can_cu", "ngoai_checklist"}
_PUNCTUATION_RE = re.compile(r"[^\w%]+")

# --- Tầng 3: chủ đề theo từng đoạn ---
CONFIDENT_SIMILARITY = 0.75  # đoạn giống một Điều mẫu tới mức này: 0 lần gán thừa trên bộ thử
MENTION_SIMILARITY = 0.55  # thấp nhất mà bộ thử chỉ mất 1/48 rủi ro "thiếu" cài sẵn
SHORT_LABEL_WORDS = 8  # nhãn đầu đoạn dài hơn thế này: chỉ nhận cụm từ đủ dài
LONG_PHRASE_WORDS = 4
_MARKER_RE = re.compile(r"^\s*(?:[-–+•*]|\d+(?:\.\d+)*[.)]?|[a-zđ][.)])\s*")
_BLANK_RUN_RE = re.compile(r"[.…_]{4,}")  # ô để trống trong mẫu: "Mức lương…………"
_PARENTHESES_RE = re.compile(r"\([^()]*\)")

# --- Tầng 4: chủ đề theo từng khoản (việc 5.6) ---
# Hạ ngưỡng tới khi bước hạ tiếp theo thêm nhiều câu hỏi thừa hơn số lần hỏi đúng chỗ: 0,60 → 0,55
# chỉ thêm 4 lần hỏi đúng mà thêm 11 chủ đề thừa trên phần tune (docs/review.md)
CLAUSE_SIMILARITY = 0.60
CLAUSE_MIN_WORDS = 4  # khoản ngắn hơn ("Không áp dụng.") không đủ để xếp loại
EXAMPLE_MIN_WORDS = 6  # khoản mẫu ngắn hơn không dùng làm ví dụ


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
    """Một Điều đã gắn nhãn — dùng cho tầng 2 (và một khoản mẫu cho tầng 4)."""

    source: str  # id hợp đồng chứa Điều này
    contract_type: str
    text: str  # tên + nội dung
    clause_types: tuple[str, ...]
    lines: tuple[str, ...] = ()  # các đoạn của Điều — để tách khoản mẫu cho tầng 4


@dataclass(frozen=True)
class ClauseUnit:
    """Một khoản của Điều, kèm các điểm của nó — đơn vị xếp loại ở tầng 4."""

    label: str | None  # số khoản ("2" cho cả "2." lẫn "9.2."); None: đoạn không đánh số
    marker: str | None  # đánh số như in trên hợp đồng: "9.2.", "2."
    text: str  # bỏ số khoản ở đầu; các điểm giữ "a) …", mỗi điểm một dòng


def clause_units(lines: Sequence[str]) -> list[ClauseUnit]:
    """Các khoản của một Điều, tách y như bộ đọc hợp đồng (contract_reader)."""
    units = []
    for clause in build_article("", "", lines).clauses:
        parts = [clause.text.strip()] if clause.text.strip() else []
        parts += [f"{p.label}) {p.text}" for p in clause.points]
        if text := "\n".join(parts).strip():
            units.append(ClauseUnit(clause.label, clause.marker, text))
    return units


def split_clause_examples(
    taxonomy: Taxonomy, examples: Sequence[LabelledExample]
) -> list[LabelledExample]:
    """Khoản mẫu cho tầng 4, tách từ các Điều đã gắn nhãn (Điều nào có `lines`).

    Khoản mang loại của Điều. Điều nhiều loại ("Phạt vi phạm và bồi thường thiệt hại"): khoản chỉ
    giữ loại có cụm từ trong khoản; không cụm nào thì bỏ khoản đó (không biết nó thuộc loại nào).
    """
    titles = ClauseClassifier(taxonomy)
    found: list[LabelledExample] = []
    for example in examples:
        types = [t for t in example.clause_types if t not in _NOT_FOR_ARTICLES]
        for unit in clause_units(example.lines):
            if len(unit.text.split()) < EXAMPLE_MIN_WORDS:
                continue
            kept = tuple(types)
            if len(types) > 1:
                named = titles.phrases_in(unit.text, example.contract_type)
                named |= set(titles.from_title(unit.text, example.contract_type))
                kept = tuple(t for t in types if t in named)
            if kept:
                found.append(
                    LabelledExample(example.source, example.contract_type, unit.text, kept)
                )
    return found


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
        *,
        # khoản mẫu cho tầng 4; None: tách từ `examples` có `lines` (split_clause_examples)
        clause_examples: Sequence[LabelledExample] | None = None,
        clause_vectors: np.ndarray | None = None,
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
        # tầng 4: khoản mẫu
        if clause_examples is None:
            clause_examples = (
                split_clause_examples(taxonomy, self._examples) if embedder is not None else []
            )
        self._clauses = list(clause_examples)
        if embedder is not None and self._clauses and clause_vectors is None:
            clause_vectors = embedder.embed([e.text for e in self._clauses])
        self._clause_vectors = clause_vectors
        self._clause_sources = np.array([e.source for e in self._clauses])
        self._clauses_of = {
            code: np.array([code in e.clause_types for e in self._clauses], dtype=bool)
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

    def clause_topics(
        self,
        lines: Sequence[str],
        types: Sequence[str],
        contract_type: str | None,
        *,
        exclude_source: str = "",
    ) -> list[ClauseTopic]:
        """Tầng 4 — khoản nói về loại điều khoản khác với loại của Điều (`types`).

        Mỗi khoản lấy loại của khoản mẫu giống nhất, khi: giống từ CLAUSE_SIMILARITY trở lên, và
        không khoản mẫu nào thuộc loại của chính Điều giống bằng hoặc hơn (khoản vẫn thuộc chủ đề
        của Điều thì không hỏi thêm). Không có embedding hay khoản mẫu thì trả rỗng.
        """
        if self._embedder is None or self._clause_vectors is None or not self._clauses:
            return []
        units = [u for u in clause_units(lines) if len(u.text.split()) >= CLAUSE_MIN_WORDS]
        if not units:
            return []
        usable = self._clause_sources != exclude_source
        own = [self._clauses_of[t] for t in types if t in self._clauses_of]
        found = []
        for unit, vector in zip(units, self._embedder.embed([u.text for u in units]), strict=True):
            scores = np.where(usable, self._clause_vectors @ vector, -1.0)
            best = int(np.argmax(scores))
            if scores[best] < CLAUSE_SIMILARITY:
                continue
            if any(mask.any() and scores[mask].max() >= scores[best] for mask in own):
                continue
            new = [
                c
                for c in self._clauses[best].clause_types
                if c not in types and self._fits(c, contract_type)
            ]
            if new:
                found.append(ClauseTopic(marker=unit.marker, types=new))
        return found

    def phrases_in(self, text: str, contract_type: str | None) -> set[str]:
        """Loại có cụm từ (từ 2 âm tiết) xuất hiện trong đoạn."""
        return self._phrases_in(normalize(text), contract_type)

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
