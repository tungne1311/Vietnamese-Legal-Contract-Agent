"""Bộ công cụ rà soát dùng chung cho API (việc 2.4) và CLI.

Phần nặng dựng MỘT lần khi máy chủ khởi động (checklist, bộ xếp loại Điều kèm vector của các Điều
mẫu, kho luật — cả bản để tìm kiếm cho bước rủi ro ngoài checklist —, kho điều khoản mẫu của X).
Mỗi lần rà soát tạo Agent + đồ thị mới (rất nhẹ) với client LLM riêng — bộ đếm token / chi phí
không bị lẫn khi hai hợp đồng được rà soát cùng lúc.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from legal_agent.config import Settings
from legal_agent.contracts import load_contracts
from legal_agent.knowledge import load_knowledge
from legal_agent.knowledge.cited import CitedLawIndex
from legal_agent.knowledge.models import ChecklistItem, Taxonomy, XStyle
from legal_agent.legal_corpus.citations import LegalCorpus
from legal_agent.legal_corpus.models import LegalChunk
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval import Embedder, EmbeddingCache, embed_with_cache
from legal_agent.retrieval.templates import (
    FileTemplateClauses,
    TemplateClause,
    TemplateClauses,
    TemplateIndex,
    WithPreferred,
    template_clauses_from_docs,
)
from legal_agent.review.agent import ContractAgent, LegalTexts
from legal_agent.review.classify import (
    ClauseClassifier,
    LabelledExample,
    split_clause_examples,
)
from legal_agent.review.graph import build_review_graph, make_planner
from legal_agent.review.open_issues import LawSearch, RetrieverLawSearch


class TemplateStoreError(Exception):
    """Kho điều khoản mẫu trong Qdrant chưa nạp (chạy `legal-agent index templates`)."""


class LegalStoreError(Exception):
    """Kho luật để tìm kiếm chưa sẵn sàng: thiếu chunks.jsonl / vector đã lưu đệm, hoặc collection
    trong Qdrant trống (docs/open-issues.md)."""


def _article_cache(settings: Settings, embedder: Embedder) -> EmbeddingCache:
    """Bộ nhớ đệm vector của các Điều mẫu / Điều thử ("tên Điều\\nnội dung")."""
    name = settings.embedding_model.replace("/", "__")
    return EmbeddingCache(
        settings.processed_dir / "contracts" / "embeddings" / f"{name}.npz", embedder.fingerprint
    )


def clause_classifier(
    settings: Settings,
    taxonomy: Taxonomy,
    docs: Sequence[Any],
    embedder: Embedder,
    *,
    on_embed: Callable[[int], None] | None = None,
) -> ClauseClassifier:
    """Bộ xếp loại Điều; tầng 2 học từ các Điều đã gắn nhãn trong data/contracts/, tầng 4 từ các
    khoản của các Điều đó.

    Vector của các Điều mẫu và khoản mẫu lưu đệm trong data/processed/contracts/embeddings/ (lần
    đầu nhúng mất vài phút; file đệm được đóng vào image khi deploy — docs/deploy.md).
    on_embed(số đoạn cần có vector) được gọi trước khi nhúng — để CLI hiện thông báo.
    """
    examples = [
        LabelledExample(
            d.id,
            d.contract_type,
            f"{a.title}\n{a.text}",
            tuple(a.clause_types),
            tuple(a.paragraphs),
        )
        for d in docs
        for a in d.articles
    ]
    clauses = split_clause_examples(taxonomy, examples)  # khoản mẫu cho tầng 4 (việc 5.6)
    if on_embed is not None:
        on_embed(len(examples) + len(clauses))
    cache = _article_cache(settings, embedder)
    vectors = embed_with_cache([e.text for e in examples], embedder, cache)
    clause_vectors = embed_with_cache([e.text for e in clauses], embedder, cache)
    return ClauseClassifier(
        taxonomy,
        examples,
        embedder,
        vectors,
        clause_examples=clauses,
        clause_vectors=clause_vectors,
    )


def legal_embedding_cache(settings: Settings, fingerprint: str) -> EmbeddingCache:
    """Bộ nhớ đệm vector của các chunk kho luật (`legal-agent index embed`)."""
    name = settings.embedding_model.replace("/", "__")
    return EmbeddingCache(
        settings.processed_dir / "legal" / "embeddings" / f"{name}.npz", fingerprint
    )


def load_legal_chunks(settings: Settings) -> list[LegalChunk]:
    """Các chunk kho luật (`legal-agent corpus chunk`); chưa có → LegalStoreError."""
    path = settings.processed_dir / "legal" / "chunks.jsonl"
    if not path.exists():
        raise LegalStoreError(f"Chưa có {path.name}: chạy `legal-agent corpus chunk`")
    with path.open(encoding="utf-8") as f:
        return [LegalChunk.model_validate_json(line) for line in f if line.strip()]


def law_search_for(settings: Settings, embedder: Embedder) -> LawSearch | None:
    """Tìm điều luật cho bước rủi ro ngoài checklist (việc 5.5); None khi LCA_OPEN_ISSUES=false.

    memory (mặc định): dựng kho trong bộ nhớ từ chunks.jsonl + vector đã lưu đệm — thiếu vector
    của chunk nào thì báo lỗi (không nhúng lại cả kho lúc máy chủ khởi động: mất hàng chục phút).
    qdrant: collection LCA_QDRANT_COLLECTION (`legal-agent index build`)."""
    from legal_agent.retrieval import LegalIndex, LegalRetriever, connect
    from legal_agent.retrieval.index import memory_index

    if not settings.open_issues:
        return None
    if settings.legal_source == "qdrant":
        api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        index = LegalIndex(connect(settings.qdrant_url, api_key), settings.qdrant_collection)
        if index.count() == 0:
            raise LegalStoreError(
                f"Collection '{index.collection}' trống: chạy `legal-agent index build`"
            )
    else:
        chunks = load_legal_chunks(settings)
        cache = legal_embedding_cache(settings, embedder.fingerprint)
        vectors = [cache.get(c.text) for c in chunks]
        missing = sum(v is None for v in vectors)
        if missing:
            raise LegalStoreError(
                f"{missing}/{len(chunks)} chunk kho luật chưa có vector đã lưu đệm: chạy "
                "`legal-agent index embed`"
            )
        index = memory_index(chunks, np.stack(vectors), settings.qdrant_collection)
    return RetrieverLawSearch(LegalRetriever(index, embedder))


def template_vectors(
    settings: Settings, clauses: Sequence[TemplateClause], embedder: Embedder
) -> np.ndarray:
    """Vector của các Điều mẫu — cùng cách nhúng và cùng bộ nhớ đệm với bộ xếp loại Điều."""
    return embed_with_cache(
        [c.embedding_text for c in clauses], embedder, _article_cache(settings, embedder)
    )


def template_clauses_for(
    settings: Settings, docs: Sequence[Any], embedder: Embedder | None = None
) -> TemplateClauses:
    """Kho điều khoản mẫu theo LCA_TEMPLATE_SOURCE.

    qdrant (mặc định): collection `template_clauses`; chưa nạp → TemplateStoreError, Qdrant không
    chạy → QdrantUnavailableError. files: đọc thẳng các hợp đồng mẫu trong data/contracts/.
    embedder: dùng để chọn khi nhiều Điều mẫu cùng khớp; None → lấy Điều đứng trước.
    """
    if settings.template_source == "files":
        clauses = template_clauses_from_docs(docs)
        vectors = template_vectors(settings, clauses, embedder) if embedder else None
        return FileTemplateClauses(clauses, embedder, vectors)
    from legal_agent.retrieval import connect

    api_key = settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
    index = TemplateIndex(
        connect(settings.qdrant_url, api_key), settings.qdrant_template_collection, embedder
    )
    if index.count() == 0:
        raise TemplateStoreError(
            f"Chưa nạp điều khoản mẫu vào Qdrant (collection '{index.collection}'): "
            "chạy `legal-agent index templates`"
        )
    return index


@dataclass(frozen=True)
class ReviewToolkit:
    taxonomy: Taxonomy
    items: Sequence[ChecklistItem]
    classifier: Any
    legal: LegalTexts
    template_clauses: TemplateClauses | None = None  # None: không có điều khoản mẫu
    redact: bool = True
    workers: int = 4
    # danh mục văn bản + tình trạng hiệu lực: kiểm phần "Căn cứ" (việc 5.4); None: không kiểm
    cited_laws: CitedLawIndex | None = None
    # tìm điều luật cho bước rủi ro ngoài checklist (việc 5.5); None: bỏ bước đó
    law: LawSearch | None = None
    # xếp hạng điều khoản ưa dùng (việc 6.1); vector của chúng nhớ giữa các lần rà soát
    embedder: Embedder | None = None
    preferred_vectors: dict[str, np.ndarray] = field(default_factory=dict)
    # quy ước văn phong của X (data/knowledge/style.yaml, việc 6.3); None: không dùng
    x_style: XStyle | None = None

    def build_graph(
        self,
        llm: StructuredLlm,
        preferred: Sequence[TemplateClause] = (),
        notes: Mapping[str, str] | None = None,
    ):
        """Đồ thị cho MỘT lần rà soát; đầu vào {"contract": ParsedContract}, bắt đầu từ plan.

        preferred: điều khoản ưa dùng đã duyệt lúc bắt đầu lần rà soát này (review/library.py) —
        bước đề xuất sửa đưa chúng cho LLM trước điều khoản mẫu. notes: ghi chú áp dụng của
        trưởng phòng theo mã item, đọc cùng lúc (review/item_notes.py, việc 6.2)."""
        templates = self.template_clauses
        if preferred:
            templates = WithPreferred(templates, preferred, self.embedder, self.preferred_vectors)
        agent = ContractAgent(
            llm,
            self.taxonomy,
            self.items,
            self.legal,
            redact=self.redact,
            workers=self.workers,
            template_clauses=templates,
            law=self.law,
            item_notes=notes,
            x_style=self.x_style,
        )
        return build_review_graph(
            agent,
            planner=make_planner(self.taxonomy, list(self.items), self.classifier, self.cited_laws),
        )


def load_review_toolkit(settings: Settings, embedder: Embedder) -> ReviewToolkit:
    """Dựng bộ công cụ từ data/ và Qdrant (giống `legal-agent review run --llm`)."""
    kb = load_knowledge(settings.knowledge_dir)
    docs = load_contracts(settings.contracts_dir)
    return ReviewToolkit(
        taxonomy=kb.taxonomy,
        items=kb.checklist.items,
        classifier=clause_classifier(settings, kb.taxonomy, docs, embedder),
        legal=LegalCorpus(settings.processed_dir / "legal"),
        # kho điều khoản mẫu của X (Qdrant): nguồn điều khoản mẫu cho bước đề xuất sửa
        template_clauses=template_clauses_for(settings, docs, embedder),
        redact=settings.llm_redact,
        workers=settings.llm_workers,
        cited_laws=CitedLawIndex(kb.cited_laws, kb.vbpl_status),
        law=law_search_for(settings, embedder),
        embedder=embedder,
        x_style=kb.style,
    )


def make_llm(settings: Settings) -> StructuredLlm | None:
    """Client Claude theo cấu hình; None nếu chưa có khóa API."""
    key = (
        settings.anthropic_api_key.get_secret_value().strip() if settings.anthropic_api_key else ""
    )
    if not key:
        return None
    from legal_agent.llm import AnthropicLlm

    return AnthropicLlm(
        key, settings.llm_model, effort=settings.llm_effort, max_tokens=settings.llm_max_tokens
    )
