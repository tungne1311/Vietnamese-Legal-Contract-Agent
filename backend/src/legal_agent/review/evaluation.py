"""Chấm phần rà soát không cần LLM bằng hợp đồng thử (data/contracts/) — đã biết đáp án.

1. Plan: loại hợp đồng, vai trò của X, thương mại/dân sự — so với khai báo trong YAML.
2. Loại điều khoản của từng Điều — so với `clause_types` gắn tay trong YAML.
   precision: trong các loại máy gán, bao nhiêu % đúng; recall: trong các loại đúng, máy tìm ra
   bao nhiêu %.
3. Rủi ro kiểu "thiếu" — so với nhãn `expected` (chỉ các item check_method: missing). Theo quy
   ước thế giới đóng: máy báo mà nhãn không có là BÁO NHẦM; nhãn có mà máy không báo là BỎ SÓT.
"""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from legal_agent.contracts.models import ContractDoc
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.review.models import ReviewResult


@dataclass
class ReviewScore:
    doc_id: str
    profile_ok: dict[str, bool]
    articles: int = 0
    exact: int = 0  # Điều gán đúng y hệt tập loại
    true_types: int = 0  # cặp (Điều, loại) đúng
    predicted_types: int = 0
    expected_types: int = 0
    methods: Counter[str] = field(default_factory=Counter)
    missing_found: list[str] = field(default_factory=list)  # báo đúng
    missing_false: list[str] = field(default_factory=list)  # báo nhầm
    missing_skipped: list[str] = field(default_factory=list)  # bỏ sót
    wrong_articles: list[str] = field(default_factory=list)


def score_review(
    result: ReviewResult, truth: ContractDoc, items: Sequence[ChecklistItem]
) -> ReviewScore:
    profile = result.profile
    score = ReviewScore(
        truth.id,
        {
            "contract_type": profile.contract_type == truth.contract_type,
            "x_role": profile.x_role == truth.x_role,
            "condition": profile.condition == truth.condition,
        },
    )
    predicted = {a.article: a for a in result.articles}
    for article in truth.articles:
        expected = set(article.clause_types)
        got = predicted.get(article.number)
        types = set(got.clause_types) if got else set()
        score.articles += 1
        score.exact += types == expected
        score.true_types += len(types & expected)
        score.predicted_types += len(types)
        score.expected_types += len(expected)
        score.methods[got.method if got else "none"] += 1
        if types != expected:
            title = got.title if got else article.title
            score.wrong_articles.append(
                f"Điều {article.number} “{title}”: {sorted(types) or '—'} ≠ {sorted(expected)}"
            )

    missing_items = {i.id for i in items if i.check_method == "missing"}
    expected = [f for f in truth.expected if f.item in missing_items]
    reported = {f.item for f in result.findings}
    matched: set[str] = set()
    for finding in expected:
        hit = ({finding.item, *finding.accept_also} & reported) - matched
        if hit:
            matched |= hit
            score.missing_found.append(finding.item)
        else:
            score.missing_skipped.append(finding.item)
    score.missing_false = sorted(reported - matched)
    return score


def summarize(scores: Sequence[ReviewScore]) -> dict[str, float]:
    def ratio(part: float, whole: float) -> float:
        return part / whole if whole else 0.0

    found = sum(len(s.missing_found) for s in scores)
    false = sum(len(s.missing_false) for s in scores)
    skipped = sum(len(s.missing_skipped) for s in scores)
    return {
        "contracts": len(scores),
        "contract_type": ratio(sum(s.profile_ok["contract_type"] for s in scores), len(scores)),
        "x_role": ratio(sum(s.profile_ok["x_role"] for s in scores), len(scores)),
        "condition": ratio(sum(s.profile_ok["condition"] for s in scores), len(scores)),
        "articles": sum(s.articles for s in scores),
        "exact": ratio(sum(s.exact for s in scores), sum(s.articles for s in scores)),
        "precision": ratio(
            sum(s.true_types for s in scores), sum(s.predicted_types for s in scores)
        ),
        "recall": ratio(sum(s.true_types for s in scores), sum(s.expected_types for s in scores)),
        "missing_expected": found + skipped,
        "missing_found": found,
        "missing_false": false,
        "missing_precision": ratio(found, found + false),
        "missing_recall": ratio(found, found + skipped),
    }
