"""Kho điều khoản mẫu của X trong Qdrant (việc 2.6) — docs/templates.md.

Mỗi Điều của 3 hợp đồng mẫu (data/contracts/templates/) là một điểm trong collection
`template_clauses`:
- vector "dense" — embedding của "tên Điều\\nnội dung" (cùng cách nhúng với bộ xếp loại Điều)
- payload — mẫu nào, loại hợp đồng, X là Bên nào, số Điều, tên, loại điều khoản, nguyên văn

Bước đề xuất sửa (review/agent.py) hỏi: loại hợp đồng + loại điều khoản → Điều mẫu nào? Qdrant chỉ
LỌC theo hai trường đó. Khi nhiều Điều cùng khớp — vd hợp đồng lao động có "quyền và nghĩa vụ" của
người lao động (Điều 9) và của người sử dụng lao động (Điều 10) — máy chủ xếp hạng theo ý nghĩa
bằng vector Qdrant trả về, và bước đề xuất sửa đưa cả hai Điều (sát hơn đứng trước) cho LLM: điểm
tương đồng của hai Điều thường quá sát (đo: 0,252 và 0,285) để chỉ giữ một. Nội dung hợp đồng đang
rà soát (kể cả vector của nó) không bao giờ được gửi tới Qdrant.
"""

import logging
import uuid
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any, Protocol

import numpy as np
from qdrant_client import QdrantClient, models

from legal_agent.retrieval.embedding import Embedder

logger = logging.getLogger(__name__)

DENSE = "dense"
_FILTER_FIELDS = ("contract_type", "clause_types", "template_id")
# Một loại điều khoản trong một mẫu chỉ có vài Điều; lấy dư cho chắc
_MAX_CANDIDATES = 20


@dataclass(frozen=True)
class TemplateClause:
    template_id: str  # "MAU-DV"
    contract_type: str
    x_party: str  # X là Bên "A" hay "B" trong mẫu
    article: str  # số Điều trong mẫu
    title: str
    clause_types: tuple[str, ...]
    body: str
    order: int  # thứ tự Điều trong mẫu — chọn Điều đầu tiên khi không xếp hạng được

    @property
    def text(self) -> str:
        """Nguyên văn đưa vào câu hỏi cho LLM."""
        return f"Điều {self.article}. {self.title}\n{self.body}"

    @property
    def embedding_text(self) -> str:
        """Văn bản để nhúng — giống bộ xếp loại Điều, nên dùng lại được vector đã lưu đệm."""
        return f"{self.title}\n{self.body}"


class TemplateClauses(Protocol):
    def find(
        self, contract_type: str, clause_type: str, query: str, limit: int = 2
    ) -> list[TemplateClause]:
        """Các Điều mẫu cho loại hợp đồng + loại điều khoản, sát với `query` (đoạn có rủi ro)
        nhất đứng trước; tối đa `limit`. Rỗng: mẫu không có loại điều khoản này."""
        ...


def template_clauses_from_docs(docs: Sequence[Any]) -> list[TemplateClause]:
    """Các Điều của hợp đồng mẫu (ContractDoc kind=template)."""
    return [
        TemplateClause(
            template_id=doc.id,
            contract_type=doc.contract_type,
            x_party=doc.x_party,
            article=article.number,
            title=article.title,
            clause_types=tuple(article.clause_types),
            body=article.text,
            order=order,
        )
        for doc in docs
        if doc.kind == "template"
        for order, article in enumerate(doc.articles)
    ]


def _rank(
    candidates: list[tuple[TemplateClause, Any]],
    query: str,
    embedder: Embedder | None,
    limit: int,
) -> list[TemplateClause]:
    """Sát với query nhất đứng trước; không xếp hạng được (một Điều, không có mô hình) → theo thứ
    tự Điều trong mẫu."""
    by_order = sorted(candidates, key=lambda c: (c[0].template_id, c[0].order))
    vectors = [vector for _, vector in by_order]
    if (
        len(by_order) <= 1
        or embedder is None
        or not query.strip()
        or any(vector is None for vector in vectors)
    ):
        return [clause for clause, _ in by_order][:limit]
    q = np.asarray(embedder.embed([query])[0], dtype=np.float32)
    matrix = np.stack([np.asarray(vector, dtype=np.float32) for vector in vectors])
    norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(q)
    norms[norms == 0] = 1
    scores = matrix @ q / norms
    ranked = sorted(range(len(by_order)), key=lambda n: -scores[n])  # sort ổn định: bằng điểm
    return [by_order[n][0] for n in ranked][:limit]  # → Điều đứng trước


class FileTemplateClauses:
    """Điều khoản mẫu đọc thẳng từ file YAML — khi không dùng Qdrant (test,
    LCA_TEMPLATE_SOURCE=files). Chọn giống TemplateIndex."""

    def __init__(
        self,
        clauses: Sequence[TemplateClause],
        embedder: Embedder | None = None,
        vectors: np.ndarray | None = None,
    ) -> None:
        self._clauses = list(clauses)
        self._embedder = embedder
        self._vectors = vectors

    def find(
        self, contract_type: str, clause_type: str, query: str, limit: int = 2
    ) -> list[TemplateClause]:
        candidates = [
            (clause, self._vectors[n] if self._vectors is not None else None)
            for n, clause in enumerate(self._clauses)
            if clause.contract_type == contract_type and clause_type in clause.clause_types
        ]
        return _rank(candidates, query, self._embedder, limit)


def point_id(clause: TemplateClause) -> str:
    """Qdrant chỉ nhận id là số hoặc UUID → UUID cố định suy ra từ mẫu + số Điều."""
    key = f"template-clause:{clause.template_id}:{clause.article}"
    return str(uuid.uuid5(uuid.NAMESPACE_URL, key))


class TemplateIndex:
    """Collection `template_clauses` trong Qdrant: nạp (CLI) và tra cứu (bước đề xuất sửa)."""

    def __init__(
        self, client: QdrantClient, collection: str, embedder: Embedder | None = None
    ) -> None:
        self.client = client
        self.collection = collection
        self._embedder = embedder  # None: nhiều Điều cùng khớp thì lấy Điều đầu tiên

    def exists(self) -> bool:
        return self.client.collection_exists(self.collection)

    def count(self) -> int:
        return self.client.count(self.collection).count if self.exists() else 0

    def recreate(self, dimension: int) -> None:
        """Xóa và tạo lại — kho mẫu nhỏ (vài chục Điều) nên nạp lại toàn bộ."""
        if self.exists():
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            self.collection,
            vectors_config={
                DENSE: models.VectorParams(size=dimension, distance=models.Distance.COSINE)
            },
        )
        for field in _FILTER_FIELDS:
            self.client.create_payload_index(
                self.collection, field, models.PayloadSchemaType.KEYWORD
            )

    def upsert(self, clauses: Sequence[TemplateClause], vectors: np.ndarray) -> None:
        points = [
            models.PointStruct(
                id=point_id(clause),
                vector={DENSE: list(map(float, vector))},
                payload=asdict(clause) | {"clause_types": list(clause.clause_types)},
            )
            for clause, vector in zip(clauses, vectors, strict=True)
        ]
        self.client.upsert(self.collection, points=points, wait=True)

    def find(
        self, contract_type: str, clause_type: str, query: str, limit: int = 2
    ) -> list[TemplateClause]:
        try:
            points, _ = self.client.scroll(
                self.collection,
                scroll_filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="contract_type", match=models.MatchValue(value=contract_type)
                        ),
                        # trường mảng: khớp nếu MỘT phần tử bằng giá trị này
                        models.FieldCondition(
                            key="clause_types", match=models.MatchValue(value=clause_type)
                        ),
                    ]
                ),
                limit=_MAX_CANDIDATES,
                with_payload=True,
                with_vectors=[DENSE],
            )
        except Exception as exc:  # Qdrant tạm lỗi: đề xuất sửa vẫn chạy, chỉ thiếu điều khoản mẫu
            logger.warning("Không lấy được điều khoản mẫu từ Qdrant: %s", type(exc).__name__)
            return []
        candidates = []
        for point in points:
            payload = dict(point.payload or {})
            payload["clause_types"] = tuple(payload.get("clause_types", ()))
            vector = point.vector.get(DENSE) if isinstance(point.vector, dict) else None
            candidates.append((TemplateClause(**payload), vector))
        return _rank(candidates, query, self._embedder, limit)
