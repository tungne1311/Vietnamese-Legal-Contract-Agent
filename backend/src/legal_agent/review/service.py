"""Bộ công cụ rà soát dùng chung cho API (việc 2.4) và CLI.

Phần nặng dựng MỘT lần khi máy chủ khởi động (checklist, bộ xếp loại Điều kèm vector của các Điều
mẫu, kho luật, kho điều khoản mẫu của X). Mỗi lần rà soát tạo Agent + đồ thị mới (rất nhẹ) với
client LLM riêng — bộ đếm token / chi phí không bị lẫn khi hai hợp đồng được rà soát cùng lúc.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from legal_agent.config import Settings
from legal_agent.contracts import load_contracts
from legal_agent.knowledge import load_knowledge
from legal_agent.knowledge.cited import CitedLawIndex
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.legal_corpus.citations import LegalCorpus
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval import Embedder, EmbeddingCache, embed_with_cache
from legal_agent.retrieval.templates import (
    FileTemplateClauses,
    TemplateClause,
    TemplateClauses,
    TemplateIndex,
    template_clauses_from_docs,
)
from legal_agent.review.agent import ContractAgent, LegalTexts
from legal_agent.review.classify import (
    ClauseClassifier,
    LabelledExample,
    split_clause_examples,
)
from legal_agent.review.graph import build_review_graph, make_planner


class TemplateStoreError(Exception):
    """Kho điều khoản mẫu trong Qdrant chưa nạp (chạy `legal-agent index templates`)."""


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

    def build_graph(self, llm: StructuredLlm):
        """Đồ thị cho MỘT lần rà soát; đầu vào {"contract": ParsedContract}, bắt đầu từ plan."""
        agent = ContractAgent(
            llm,
            self.taxonomy,
            self.items,
            self.legal,
            redact=self.redact,
            workers=self.workers,
            template_clauses=self.template_clauses,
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
