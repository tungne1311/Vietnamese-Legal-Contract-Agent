"""Tìm theo từ khóa (BM25) — bổ sung cho tìm theo ý nghĩa (embedding).

Embedding hiểu "giao hàng trễ" ≈ "chậm thực hiện nghĩa vụ giao hàng", nhưng dễ trượt những thứ
cần khớp CHÍNH XÁC: "8%", "Điều 301", "59/2020/QH14". BM25 bắt đúng các từ đó.

Cách làm (theo hướng dẫn BM25 của Qdrant):
- Văn bản → từ khóa: âm tiết viết thường + cặp âm tiết liền nhau ("hợp đồng" → "hợp", "đồng",
  "hợp đồng"). Tiếng Việt không có dấu cách giữa các TỪ, cặp âm tiết thay cho bước tách từ.
- Mỗi từ khóa → một chỉ số (hash ổn định) trong vector thưa (sparse vector).
- Phía văn bản lưu phần "tần suất" của BM25; phần "độ hiếm" (IDF) do Qdrant tự tính trên cả
  kho khi tìm (`Modifier.IDF`), nên thêm/bớt văn bản không phải tính lại.
"""

import hashlib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

# Giữ nguyên cụm như "59/2020/qh14", "8%", "1,5", "d301"; dấu câu cuối từ thì bỏ
_TOKEN_RE = re.compile(r"[\w%]+(?:[.,/-][\w%]+)*")
# Không ghép cặp âm tiết qua ranh giới câu / mệnh đề
_SEGMENT_RE = re.compile(r"[.;:!?]+(?=\s|$)|[\n()\[\]\"“”]")


@dataclass(frozen=True)
class SparseVector:
    indices: list[int]
    values: list[float]


def tokenize(text: str) -> list[str]:
    """Âm tiết + cặp âm tiết liền nhau, viết thường, chuẩn hóa Unicode (NFC)."""
    text = unicodedata.normalize("NFC", text).lower()
    tokens: list[str] = []
    for segment in _SEGMENT_RE.split(text):
        words = _TOKEN_RE.findall(segment)
        tokens += words
        tokens += [f"{a} {b}" for a, b in zip(words, words[1:], strict=False)]
    return tokens


def token_index(token: str) -> int:
    """Chỉ số ổn định giữa các lần chạy (hàm hash() của Python đổi mỗi lần chạy)."""
    return int.from_bytes(hashlib.blake2b(token.encode(), digest_size=4).digest(), "little")


class KeywordEncoder:
    """Biến văn bản thành vector thưa BM25.

    `avg_doc_tokens` là độ dài trung bình của văn bản trong kho — chỉ cần cho phía văn bản
    (chuẩn hóa độ dài); phía câu hỏi không dùng.
    """

    def __init__(self, avg_doc_tokens: float = 1.0, *, k1: float = 1.2, b: float = 0.75) -> None:
        self.avg_doc_tokens = avg_doc_tokens
        self.k1 = k1
        self.b = b

    @classmethod
    def fit(cls, texts: list[str], **kwargs: float) -> "KeywordEncoder":
        lengths = [len(tokenize(t)) for t in texts]
        return cls(sum(lengths) / len(lengths) if lengths else 1.0, **kwargs)

    def encode_document(self, text: str) -> SparseVector:
        tokens = tokenize(text)
        norm = self.k1 * (1 - self.b + self.b * len(tokens) / self.avg_doc_tokens)
        weights = {token: tf * (self.k1 + 1) / (tf + norm) for token, tf in Counter(tokens).items()}
        return _to_sparse(weights)

    def encode_query(self, text: str) -> SparseVector:
        return _to_sparse(dict.fromkeys(tokenize(text), 1.0))


def _to_sparse(weights: dict[str, float]) -> SparseVector:
    # Hai từ khóa trùng chỉ số (rất hiếm) thì cộng dồn — Qdrant không nhận chỉ số lặp
    merged: dict[int, float] = {}
    for token, weight in weights.items():
        index = token_index(token)
        merged[index] = merged.get(index, 0.0) + weight
    indices = sorted(merged)
    return SparseVector(indices=indices, values=[merged[i] for i in indices])
