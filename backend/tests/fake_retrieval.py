"""Đồ giả cho test tìm kiếm: chạy không cần mô hình 2 GB, không cần Docker."""

import numpy as np

from legal_agent.legal_corpus.models import LegalChunk
from legal_agent.retrieval.keywords import token_index, tokenize


class FakeEmbedder:
    """Nhúng "giả": mỗi từ khóa cộng vào một trong 64 chiều → câu chung nhiều từ thì gần nhau."""

    fingerprint = "fake/v1"
    dimension = 64

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed(self, texts):
        self.calls.append(list(texts))
        vectors = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            for token in tokenize(text):
                vectors[row, token_index(token) % self.dimension] += 1
            vectors[row] /= np.linalg.norm(vectors[row]) or 1
        return vectors


def make_chunk(
    chunk_id: str,
    body: str,
    *,
    applies_to: list[str],
    clauses: list[str] | None = None,
) -> LegalChunk:
    code, _, address = chunk_id.partition("#D")
    article = address.split(".")[0]
    heading = f"Luật {code} › Điều {article}"
    return LegalChunk(
        id=chunk_id,
        kind="dieu",
        code=code,
        doc_number=f"{code}/2026",
        doc_title=f"Luật {code}",
        doc_type="Luật",
        applies_to=applies_to,
        article=article,
        clauses=clauses or [],
        citation=f"Điều {article} Luật {code}",
        heading=heading,
        body=body,
        text=f"{heading}\n{body}",
    )


CHUNKS = [
    make_chunk(
        "LTM#D301",
        "Mức phạt đối với vi phạm nghĩa vụ hợp đồng không quá 8% giá trị phần nghĩa vụ "
        "hợp đồng bị vi phạm.",
        applies_to=["mua_ban"],
    ),
    make_chunk(
        "LTM#D302",
        "Bồi thường thiệt hại là việc bên vi phạm bồi thường những tổn thất do hành vi vi phạm "
        "hợp đồng gây ra cho bên bị vi phạm.",
        applies_to=["mua_ban"],
    ),
    make_chunk(
        "BLLD#D21.1-2",
        "1. Hợp đồng lao động phải có thời giờ làm việc, thời giờ nghỉ ngơi.\n"
        "2. Không được ghi điều khoản cấm người lao động kết hôn.",
        applies_to=["lao_dong"],
        clauses=["1", "2"],
    ),
]
