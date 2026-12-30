"""Kho vector Qdrant cho kho luật: tìm theo ý nghĩa, theo từ khóa, hoặc kết hợp (hybrid).

Mỗi chunk là một "điểm" (point) trong collection, gồm:
- vector "dense"    — embedding của `text` (tìm theo ý nghĩa)
- vector "keywords" — BM25 của `text` (tìm theo từ khóa; Qdrant tự tính IDF)
- payload           — toàn bộ LegalChunk (để trả về nguyên văn + lọc theo loại hợp đồng/văn bản)

Kết hợp hai cách tìm bằng RRF (Reciprocal Rank Fusion): mỗi cách cho một bảng xếp hạng, chunk
đứng cao ở cả hai bảng thì được đẩy lên đầu — không cần cân chỉnh trọng số giữa hai loại điểm.

`memory_index` dựng cùng collection đó trong bộ nhớ (Qdrant chạy trong tiến trình, không cần máy
chủ) từ chunks.jsonl + vector đã lưu đệm: 2.292 chunk mất khoảng 1,3 giây. Bước tìm rủi ro ngoài
checklist (việc 5.5) dùng cách này khi chạy trên Cloud Run — câu hỏi tra luật không rời máy chủ.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal, get_args

from qdrant_client import QdrantClient, models

from legal_agent.legal_corpus.models import LegalChunk
from legal_agent.retrieval.embedding import Embedder
from legal_agent.retrieval.keywords import KeywordEncoder, SparseVector

DENSE = "dense"
KEYWORDS = "keywords"
SearchMode = Literal["dense", "keywords", "hybrid"]
SEARCH_MODES: tuple[SearchMode, ...] = get_args(SearchMode)
# Mỗi cách tìm lấy ngần này ứng viên trước khi trộn bằng RRF
_PREFETCH_MIN = 50
_FILTER_FIELDS = ("code", "kind", "applies_to")


class QdrantUnavailableError(Exception):
    """Không kết nối được Qdrant (chưa bật Docker, sai URL/API key...)."""


@dataclass(frozen=True)
class SearchHit:
    chunk: LegalChunk
    score: float


def connect(url: str, api_key: str | None = None, timeout: int = 30) -> QdrantClient:
    client = QdrantClient(url=url, api_key=api_key, timeout=timeout)
    try:
        client.get_collections()
    except Exception as exc:  # lỗi mạng / xác thực có nhiều kiểu tùy phiên bản qdrant-client
        raise QdrantUnavailableError(f"Không kết nối được Qdrant tại {url}: {exc}") from exc
    return client


def point_id(chunk_id: str) -> str:
    """Qdrant chỉ nhận id là số hoặc UUID → UUID cố định suy ra từ id chunk."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"legal-chunk:{chunk_id}"))


class LegalIndex:
    def __init__(self, client: QdrantClient, collection: str) -> None:
        self.client = client
        self.collection = collection

    def exists(self) -> bool:
        return self.client.collection_exists(self.collection)

    def count(self) -> int:
        return self.client.count(self.collection).count if self.exists() else 0

    def recreate(self, dimension: int, *, payload_indexes: bool = True) -> None:
        """Xóa và tạo lại collection — kho luật nhỏ nên nạp lại toàn bộ cho chắc chắn.

        payload_indexes=False: Qdrant trong bộ nhớ (không dùng tới chỉ mục, chỉ cảnh báo)."""
        if self.exists():
            self.client.delete_collection(self.collection)
        self.client.create_collection(
            self.collection,
            vectors_config={
                DENSE: models.VectorParams(size=dimension, distance=models.Distance.COSINE)
            },
            sparse_vectors_config={
                KEYWORDS: models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )
        for field in _FILTER_FIELDS if payload_indexes else ():
            self.client.create_payload_index(
                self.collection, field, models.PayloadSchemaType.KEYWORD
            )

    def upsert(
        self,
        chunks: Sequence[LegalChunk],
        dense: Sequence[Sequence[float]],
        keywords: Sequence[SparseVector],
        batch_size: int = 64,
    ) -> None:
        rows = list(zip(chunks, dense, keywords, strict=True))
        for start in range(0, len(rows), batch_size):
            points = [
                models.PointStruct(
                    id=point_id(chunk.id),
                    vector={DENSE: list(map(float, vector)), KEYWORDS: _sparse(sparse)},
                    payload=chunk.model_dump(mode="json"),
                )
                for chunk, vector, sparse in rows[start : start + batch_size]
            ]
            self.client.upsert(self.collection, points=points, wait=True)

    def search(
        self,
        *,
        dense: Sequence[float] | None = None,
        keywords: SparseVector | None = None,
        limit: int = 10,
        contract_types: Sequence[str] | None = None,
        codes: Sequence[str] | None = None,
    ) -> list[SearchHit]:
        """Có cả hai loại vector → kết hợp bằng RRF; chỉ có một → tìm theo loại đó.

        contract_types: chỉ lấy văn bản dùng cho các loại hợp đồng này (trường `applies_to`).
        codes: chỉ lấy các văn bản có mã này, vd ["LTM2005"].
        """
        query_filter = _filter(contract_types, codes)
        queries: list[tuple[list[float] | models.SparseVector, str]] = []
        if dense is not None:
            queries.append((list(map(float, dense)), DENSE))
        if keywords is not None and keywords.indices:
            queries.append((_sparse(keywords), KEYWORDS))
        if not queries:
            return []

        if len(queries) == 1:
            query, using = queries[0]
            response = self.client.query_points(
                self.collection,
                query=query,
                using=using,
                query_filter=query_filter,
                limit=limit,
                with_payload=True,
            )
        else:
            response = self.client.query_points(
                self.collection,
                prefetch=[
                    models.Prefetch(
                        query=query,
                        using=using,
                        filter=query_filter,
                        limit=max(_PREFETCH_MIN, limit * 5),
                    )
                    for query, using in queries
                ],
                query=models.FusionQuery(fusion=models.Fusion.RRF),
                limit=limit,
                with_payload=True,
            )
        return [SearchHit(LegalChunk.model_validate(p.payload), p.score) for p in response.points]


class LegalRetriever:
    """Tìm căn cứ luật bằng câu chữ: nhúng câu hỏi rồi tìm trong LegalIndex."""

    def __init__(
        self,
        index: LegalIndex,
        embedder: Embedder | None,
        keywords: KeywordEncoder | None = None,
    ) -> None:
        self.index = index
        self.embedder = embedder  # None được phép nếu chỉ tìm theo từ khóa
        self.keywords = keywords or KeywordEncoder()

    def search(
        self,
        query: str,
        *,
        mode: SearchMode = "hybrid",
        limit: int = 10,
        contract_types: Sequence[str] | None = None,
        codes: Sequence[str] | None = None,
    ) -> list[SearchHit]:
        dense = None
        if mode != "keywords":
            if self.embedder is None:
                raise ValueError(f"Cách tìm '{mode}' cần mô hình embedding")
            dense = self.embedder.embed([query])[0]
        sparse = self.keywords.encode_query(query) if mode != "dense" else None
        return self.index.search(
            dense=dense, keywords=sparse, limit=limit, contract_types=contract_types, codes=codes
        )


def memory_index(
    chunks: Sequence[LegalChunk],
    vectors: Sequence[Sequence[float]],
    collection: str = "legal_chunks",
) -> LegalIndex:
    """Kho luật trong bộ nhớ: cùng collection, cùng cách tìm với Qdrant chạy riêng (kết quả gần
    như trùng — chênh ở thứ tự giữa các chunk bằng điểm). vectors: cùng thứ tự với chunks."""
    index = LegalIndex(QdrantClient(location=":memory:"), collection)
    texts = [c.text for c in chunks]
    keywords = KeywordEncoder.fit(texts)
    index.recreate(len(vectors[0]) if len(vectors) else 0, payload_indexes=False)
    index.upsert(chunks, vectors, [keywords.encode_document(t) for t in texts], batch_size=256)
    return index


def _sparse(vector: SparseVector) -> models.SparseVector:
    return models.SparseVector(indices=vector.indices, values=vector.values)


def _filter(
    contract_types: Sequence[str] | None, codes: Sequence[str] | None
) -> models.Filter | None:
    conditions = [
        models.FieldCondition(key=key, match=models.MatchAny(any=list(values)))
        for key, values in (("applies_to", contract_types), ("code", codes))
        if values
    ]
    return models.Filter(must=conditions) if conditions else None
