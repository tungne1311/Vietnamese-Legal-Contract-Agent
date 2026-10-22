"""Đánh giá truy hồi: tìm kiếm có trả về đúng căn cứ luật không?

Hai bộ đề, cùng đáp án = các chunk chứa căn cứ trong `legal_basis` của item checklist:
- checklist (`build_cases`): câu hỏi = `question` của item — phép đo gần đúng.
- contracts (`build_contract_cases`): câu hỏi = nội dung Điều của hợp đồng thử có cài rủi ro —
  sát thực tế hơn, vì khi chạy thật Agent tìm bằng chính điều khoản hợp đồng.

Chỉ số (k = số kết quả đầu được xem):
- recall@k — theo CĂN CỨ: bao nhiêu % căn cứ có chunk chứa nó nằm trong k kết quả đầu.
- hit@k    — theo CÂU HỎI: bao nhiêu % câu hỏi có ít nhất một căn cứ nằm trong k kết quả đầu.
- MRR      — trung bình 1/hạng của căn cứ đầu tiên tìm thấy (không thấy = 0); 1,0 = luôn đứng đầu.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from legal_agent.contracts.models import ContractDoc
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.legal_corpus.chunking import chunk_covers
from legal_agent.legal_corpus.citations import CitationError, LegalRef
from legal_agent.legal_corpus.models import LegalChunk


@dataclass(frozen=True)
class EvalCase:
    item_id: str
    query: str
    refs: tuple[str, ...]  # căn cứ, vd ("LTM2005#D301",)
    contract_types: tuple[str, ...]


@dataclass(frozen=True)
class CaseResult:
    case: EvalCase
    retrieved: tuple[str, ...]  # id chunk theo thứ hạng
    ranks: dict[str, int | None]  # căn cứ → hạng của chunk đầu tiên chứa nó (1 = đứng đầu)

    @property
    def first_rank(self) -> int | None:
        found = [r for r in self.ranks.values() if r is not None]
        return min(found) if found else None


@dataclass(frozen=True)
class EvalReport:
    results: list[CaseResult]

    def recall_at(self, k: int) -> float:
        ranks = [r for result in self.results for r in result.ranks.values()]
        return _ratio(sum(r is not None and r <= k for r in ranks), len(ranks))

    def hit_at(self, k: int) -> float:
        hits = sum(r.first_rank is not None and r.first_rank <= k for r in self.results)
        return _ratio(hits, len(self.results))

    def mrr(self) -> float:
        reciprocal = [1 / r.first_rank if r.first_rank else 0.0 for r in self.results]
        return _ratio(sum(reciprocal), len(reciprocal))

    def misses(self, k: int) -> list[CaseResult]:
        """Câu hỏi không có căn cứ nào trong k kết quả đầu — nơi cần xem lại."""
        return [r for r in self.results if r.first_rank is None or r.first_rank > k]


def build_cases(items: Sequence[ChecklistItem]) -> list[EvalCase]:
    """Một câu hỏi cho mỗi item có căn cứ hợp lệ (bỏ chính sách và căn cứ "#?")."""
    cases = []
    for item in items:
        refs = tuple(r for r in item.legal_basis if _is_valid(r))
        if refs:
            cases.append(EvalCase(item.id, item.question, refs, tuple(item.contract_types)))
    return cases


def build_contract_cases(
    docs: Sequence[ContractDoc], items: Sequence[ChecklistItem]
) -> list[EvalCase]:
    """Một câu hỏi cho mỗi rủi ro cài sẵn nằm trong một Điều và có căn cứ luật.

    Câu hỏi = tên + nội dung Điều đó; id dạng "HD-MB-03:CH-13". Rủi ro "thiếu điều khoản" không
    có Điều để tìm nên không nằm trong bộ đề này.
    """
    by_id = {i.id: i for i in items}
    cases = []
    for doc in docs:
        if doc.kind != "test":
            continue
        for finding in doc.expected:
            item = by_id.get(finding.item)
            article = doc.article(finding.article) if finding.article else None
            refs = tuple(r for r in item.legal_basis if _is_valid(r)) if item else ()
            if article is None or not refs:
                continue
            cases.append(
                EvalCase(
                    f"{doc.id}:{finding.item}",
                    f"{article.title}\n{article.text}",
                    refs,
                    (doc.contract_type,),
                )
            )
    return cases


def score_case(case: EvalCase, retrieved: Sequence[LegalChunk]) -> CaseResult:
    ranks: dict[str, int | None] = {}
    for text in case.refs:
        ref = LegalRef.parse(text)
        ranks[text] = next((i for i, c in enumerate(retrieved, 1) if chunk_covers(c, ref)), None)
    return CaseResult(case, tuple(c.id for c in retrieved), ranks)


def evaluate(
    cases: Sequence[EvalCase], search: Callable[[EvalCase], Sequence[LegalChunk]]
) -> EvalReport:
    return EvalReport([score_case(case, search(case)) for case in cases])


def _is_valid(ref: str) -> bool:
    try:
        LegalRef.parse(ref)
    except CitationError:
        return False
    return True


def _ratio(part: float, whole: int) -> float:
    return part / whole if whole else 0.0
