"""Bộ công cụ rà soát dùng chung cho API (việc 2.4) và CLI.

Phần nặng dựng MỘT lần khi máy chủ khởi động (checklist, bộ xếp loại Điều kèm vector của các Điều
mẫu, kho luật, hợp đồng mẫu của X). Mỗi lần rà soát tạo Agent + đồ thị mới (rất nhẹ) với client LLM
riêng — bộ đếm token / chi phí không bị lẫn khi hai hợp đồng được rà soát cùng lúc.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from legal_agent.config import Settings
from legal_agent.contracts import load_contracts
from legal_agent.knowledge import load_knowledge
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.legal_corpus.citations import LegalCorpus
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval import Embedder, EmbeddingCache, embed_with_cache
from legal_agent.review.agent import ContractAgent, LegalTexts
from legal_agent.review.classify import ClauseClassifier, LabelledExample
from legal_agent.review.graph import build_review_graph, make_planner


def clause_classifier(
    settings: Settings,
    taxonomy: Taxonomy,
    docs: Sequence[Any],
    embedder: Embedder,
    *,
    on_embed: Callable[[int], None] | None = None,
) -> ClauseClassifier:
    """Bộ xếp loại Điều; tầng 2 học từ các Điều đã gắn nhãn trong data/contracts/.

    Vector của các Điều mẫu lưu đệm trong data/processed/contracts/embeddings/ (lần đầu nhúng mất
    vài phút). on_embed(số Điều) được gọi trước khi nhúng — để CLI hiện thông báo.
    """
    examples = [
        LabelledExample(d.id, d.contract_type, f"{a.title}\n{a.text}", tuple(a.clause_types))
        for d in docs
        for a in d.articles
    ]
    name = settings.embedding_model.replace("/", "__")
    cache = EmbeddingCache(
        settings.processed_dir / "contracts" / "embeddings" / f"{name}.npz", embedder.fingerprint
    )
    if on_embed is not None:
        on_embed(len(examples))
    vectors = embed_with_cache([e.text for e in examples], embedder, cache)
    return ClauseClassifier(taxonomy, examples, embedder, vectors)


@dataclass(frozen=True)
class ReviewToolkit:
    taxonomy: Taxonomy
    items: Sequence[ChecklistItem]
    classifier: Any
    legal: LegalTexts
    templates: Sequence[Any] = ()
    redact: bool = True
    workers: int = 4

    def build_graph(self, llm: StructuredLlm):
        """Đồ thị cho MỘT lần rà soát; đầu vào {"contract": ParsedContract}, bắt đầu từ plan."""
        agent = ContractAgent(
            llm,
            self.taxonomy,
            self.items,
            self.legal,
            redact=self.redact,
            workers=self.workers,
            templates=self.templates,
        )
        return build_review_graph(
            agent, planner=make_planner(self.taxonomy, list(self.items), self.classifier)
        )


def load_review_toolkit(settings: Settings, embedder: Embedder) -> ReviewToolkit:
    """Dựng bộ công cụ từ data/ (giống `legal-agent review run --llm`)."""
    kb = load_knowledge(settings.knowledge_dir)
    docs = load_contracts(settings.contracts_dir)
    return ReviewToolkit(
        taxonomy=kb.taxonomy,
        items=kb.checklist.items,
        classifier=clause_classifier(settings, kb.taxonomy, docs, embedder),
        legal=LegalCorpus(settings.processed_dir / "legal"),
        # hợp đồng mẫu của X: nguồn điều khoản mẫu cho bước đề xuất sửa
        templates=[d for d in docs if d.kind == "template"],
        redact=settings.llm_redact,
        workers=settings.llm_workers,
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
