"""Chấm bước rủi ro ngoài checklist (việc 5.5) bằng hợp đồng thử — `legal-agent review eval-open`.

Hợp đồng thử chỉ có nhãn là item checklist, nên rủi ro "ngoài checklist" được dựng bằng cách ẨN
item đáp án: với mỗi hợp đồng, bỏ mọi item trong nhãn (và item `accept_also`) khỏi danh sách câu
checklist đã hỏi, rồi chạy bước explore + judge. Rủi ro đáp án lúc này là rủi ro checklist không
hỏi, Agent phải tự nêu.

Chỉ số (rủi ro đáp án = rủi ro nằm trong một Điều, item `rule` / `llm`):
- nêu đúng Điều / đúng câu: explore nêu một vấn đề ở Điều đó / có đoạn trích trùng câu của nhãn;
- giữ sau khi tra luật: như trên, với đề xuất còn lại sau bước judge;
- căn cứ đúng: đề xuất giữ lại ở Điều đó có căn cứ cùng Điều luật với một căn cứ của item;
- ngoài nhãn: đề xuất ở Điều không có rủi ro đáp án nào — có thể là báo thừa, có thể là rủi ro
  thật mà nhãn không ghi (nhãn chỉ ghi rủi ro của checklist); trên hợp đồng mẫu MAU-* (0 rủi ro)
  thì gần như chắc là báo thừa.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field

from legal_agent.contracts.models import ContractDoc
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.legal_corpus.citations import CitationError, LegalRef
from legal_agent.review.models import Finding
from legal_agent.review.open_issues import Explored, overlaps


def hidden_items(doc: ContractDoc) -> set[str]:
    """Item ẩn khỏi checklist khi chấm hợp đồng này: item đáp án và item được chấp nhận thay."""
    return {i for e in doc.expected for i in (e.item, *e.accept_also)}


def _articles(refs: Sequence[str]) -> set[tuple[str, str]]:
    """(mã văn bản, số Điều) của các căn cứ — chấm căn cứ ở mức Điều luật."""
    found = set()
    for text in refs:
        try:
            ref = LegalRef.parse(text)
        except CitationError:
            continue
        found.add((ref.code, ref.article))
    return found


@dataclass
class OpenScore:
    doc_id: str
    template: bool  # hợp đồng mẫu MAU-*: không có rủi ro nào
    risks: list[str] = field(default_factory=list)  # rủi ro đáp án ("7:CH-13")
    explored: list[str] = field(default_factory=list)  # … explore nêu ở đúng Điều
    explored_quote: list[str] = field(default_factory=list)  # … có đoạn trích trùng câu nhãn
    kept: list[str] = field(default_factory=list)  # … còn sau bước judge (đúng Điều)
    kept_quote: list[str] = field(default_factory=list)
    with_basis: list[str] = field(default_factory=list)  # rủi ro đáp án có căn cứ luật
    basis_ok: list[str] = field(default_factory=list)  # … đề xuất giữ lại có căn cứ đúng Điều luật
    issues: int = 0  # vấn đề explore nêu (đã kiểm trích dẫn)
    findings: int = 0  # đề xuất giữ lại
    outside: int = 0  # đề xuất ở Điều không có rủi ro đáp án


def score_open(
    doc: ContractDoc,
    items: Sequence[ChecklistItem],
    explored: Sequence[Explored],
    findings: Sequence[Finding],
) -> OpenScore:
    by_id = {i.id: i for i in items}
    score = OpenScore(doc.id, doc.kind == "template", issues=len(explored), findings=len(findings))
    labelled: set[str] = set()
    for expected in doc.expected:
        item = by_id.get(expected.item)
        if item is None or item.check_method not in ("rule", "llm") or not expected.article:
            continue
        key = f"{expected.article}:{expected.item}"
        labelled.add(expected.article)
        score.risks.append(key)
        quote = expected.quote or ""
        at = [e for e in explored if e.part.label == expected.article]
        if at:
            score.explored.append(key)
        if quote and any(overlaps(e.quote, quote) for e in at):
            score.explored_quote.append(key)
        kept = [f for f in findings if f.article == expected.article]
        if kept:
            score.kept.append(key)
        if quote and any(f.quote and overlaps(f.quote, quote) for f in kept):
            score.kept_quote.append(key)
        wanted = _articles(item.legal_basis)
        if wanted:
            score.with_basis.append(key)
            if any(_articles(f.legal_basis) & wanted for f in kept):
                score.basis_ok.append(key)
    score.outside = sum(f.article not in labelled for f in findings)
    return score


def summarize_open(scores: Sequence[OpenScore]) -> dict[str, float]:
    def total(name: str) -> int:
        return sum(len(getattr(s, name)) for s in scores)

    tests = [s for s in scores if not s.template]
    templates = [s for s in scores if s.template]
    return {
        "contracts": len(scores),
        "templates": len(templates),
        "risks": total("risks"),
        "explored": total("explored"),
        "explored_quote": total("explored_quote"),
        "kept": total("kept"),
        "kept_quote": total("kept_quote"),
        "with_basis": total("with_basis"),
        "basis_ok": total("basis_ok"),
        "issues": sum(s.issues for s in scores),
        "findings": sum(s.findings for s in scores),
        "outside_tests": sum(s.outside for s in tests),
        "findings_templates": sum(s.findings for s in templates),
    }
