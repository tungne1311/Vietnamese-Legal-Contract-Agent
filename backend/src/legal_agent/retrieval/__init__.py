"""Tìm căn cứ luật (RAG): chunk → vector → Qdrant → tìm theo ý nghĩa + từ khóa.

    keywords.py    BM25: văn bản → vector thưa (tìm khớp chính xác "8%", "Điều 301")
    embedding.py   mô hình nhúng vector chạy trên máy + bộ nhớ đệm vector
    index.py       collection Qdrant: tạo, nạp, tìm (dense / keywords / hybrid), lọc
    evaluation.py  đo chất lượng tìm kiếm bằng căn cứ trong checklist

Không import torch khi chỉ import package này — mô hình chỉ được nạp khi tạo
SentenceTransformerEmbedder.
"""

from legal_agent.retrieval.embedding import (
    Embedder,
    EmbeddingCache,
    MemoEmbedder,
    SentenceTransformerEmbedder,
    embed_with_cache,
)
from legal_agent.retrieval.index import (
    SEARCH_MODES,
    LegalIndex,
    LegalRetriever,
    QdrantUnavailableError,
    SearchHit,
    SearchMode,
    connect,
    memory_index,
)
from legal_agent.retrieval.keywords import KeywordEncoder, SparseVector

__all__ = [
    "SEARCH_MODES",
    "Embedder",
    "EmbeddingCache",
    "MemoEmbedder",
    "KeywordEncoder",
    "LegalIndex",
    "LegalRetriever",
    "QdrantUnavailableError",
    "SearchHit",
    "SearchMode",
    "SentenceTransformerEmbedder",
    "SparseVector",
    "connect",
    "embed_with_cache",
    "memory_index",
]
