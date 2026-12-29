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
from typing import TYPE_CHECKING

from legal_agent.contracts.models import ContractDoc

if TYPE_CHECKING:
    from legal_agent.contracts.real import RealContractLabels
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.review.models import Finding, ReviewResult


@dataclass
class ReviewScore:
    doc_id: str
    profile_ok: dict[str, bool]
    articles: int = 0
    exact: int = 0  # Điều gán đúng y hệt tập loại
    true_types: int = 0  # cặp (Điều, loại) đúng
    predicted_types: int = 0
    expected_types: int = 0
    extra_types: int = 0  # chủ đề phụ theo đoạn (`also`) — đem ra hỏi thêm
    extra_true: int = 0  # … trong đó có trong nhãn
    clause_extra: int = 0  # loại theo khoản (tầng 4, việc 5.6) hỏi thêm, ngoài `also`
    clause_extra_true: int = 0  # … trong đó có trong nhãn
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
        also = set(got.also) if got else set()
        score.extra_types += len(also)
        score.extra_true += len(also & expected)
        by_clause = set(got.asked_types) - types - also if got else set()
        score.clause_extra += len(by_clause)
        score.clause_extra_true += len(by_clause & expected)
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


@dataclass
class FindingScore:
    """Chấm danh sách đề xuất (mọi check_method) của một hợp đồng so với nhãn.

    Đơn vị chấm là ITEM trong một hợp đồng: một item báo ở nhiều Điều vẫn tính là một lần báo.
    Số Điều và kết luận ("rủi ro" hay "cần xem xét") được chấm riêng, chỉ trên item báo đúng.
    """

    doc_id: str
    found: list[str] = field(default_factory=list)  # item đáp án được báo
    skipped: list[str] = field(default_factory=list)  # item đáp án bị bỏ sót
    false: list[str] = field(default_factory=list)  # báo mà đáp án không có (thế giới đóng)
    traps: list[str] = field(default_factory=list)  # dính bẫy (not_expected)
    trap_total: int = 0
    article_ok: int = 0
    article_checked: int = 0
    outcome_ok: int = 0
    expected_by: Counter[str] = field(default_factory=Counter)  # "method:x", "severity:x", "risk:x"
    found_by: Counter[str] = field(default_factory=Counter)


def score_findings(
    findings: Sequence[Finding],
    truth: "ContractDoc | RealContractLabels",
    items: Sequence[ChecklistItem],
    methods: Sequence[str] = ("missing", "rule", "llm"),
) -> FindingScore:
    by_id = {i.id: i for i in items}
    reported: dict[str, list[Finding]] = {}
    for f in findings:
        if f.method in methods:
            reported.setdefault(f.item, []).append(f)
    score = FindingScore(truth.id)
    used: set[str] = set()
    for expected in truth.expected:
        item = by_id[expected.item]
        if item.check_method not in methods:
            continue
        keys = (
            f"method:{item.check_method}",
            f"severity:{item.severity}",
            f"risk:{item.risk_kind}",  # risk:trai_luat — cảnh báo trái luật (việc 5.3)
        )
        score.expected_by.update(keys)
        hits = ({expected.item, *expected.accept_also} & reported.keys()) - used
        if not hits:
            score.skipped.append(expected.item)
            continue
        hit = expected.item if expected.item in hits else sorted(hits)[0]
        used.add(hit)
        score.found.append(expected.item)
        score.found_by.update(keys)
        got = reported[hit]
        if expected.article is not None:
            score.article_checked += 1
            score.article_ok += any(f.article == expected.article for f in got)
        score.outcome_ok += any(f.outcome == expected.outcome for f in got)
    # Hợp đồng thật: item "báo hay không đều chấp nhận" (ô trống, tài liệu dẫn chiếu…) không
    # tính là báo nhầm. Hợp đồng thử không có trường này.
    tolerated = {a.item for a in getattr(truth, "acceptable", [])}
    score.false = sorted(reported.keys() - used - tolerated)
    for trap in truth.not_expected:
        if by_id[trap.item].check_method not in methods:
            continue
        score.trap_total += 1
        got = reported.get(trap.item, [])
        if any(trap.article is None or f.article == trap.article for f in got):
            score.traps.append(trap.item)
    return score


def summarize_findings(scores: Sequence[FindingScore]) -> dict[str, float]:
    def ratio(part: float, whole: float) -> float:
        return part / whole if whole else 0.0

    found = sum(len(s.found) for s in scores)
    false = sum(len(s.false) for s in scores)
    expected = found + sum(len(s.skipped) for s in scores)
    expected_by = sum((s.expected_by for s in scores), Counter())
    found_by = sum((s.found_by for s in scores), Counter())
    result: dict[str, float] = {
        "contracts": len(scores),
        "expected": expected,
        "found": found,
        "false": false,
        "precision": ratio(found, found + false),
        "recall": ratio(found, expected),
        "traps": sum(len(s.traps) for s in scores),
        "trap_total": sum(s.trap_total for s in scores),
        "article_accuracy": ratio(
            sum(s.article_ok for s in scores), sum(s.article_checked for s in scores)
        ),
        "outcome_agreement": ratio(sum(s.outcome_ok for s in scores), found),
    }
    for key in sorted(expected_by):
        result[f"recall[{key}]"] = ratio(found_by[key], expected_by[key])
        result[f"expected[{key}]"] = expected_by[key]
    return result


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
        "extra_types": sum(s.extra_types for s in scores),
        "extra_true": sum(s.extra_true for s in scores),
        "recall_with_extra": ratio(
            sum(s.true_types + s.extra_true for s in scores),
            sum(s.expected_types for s in scores),
        ),
        "clause_extra": sum(s.clause_extra for s in scores),
        "clause_extra_true": sum(s.clause_extra_true for s in scores),
        "missing_expected": found + skipped,
        "missing_found": found,
        "missing_false": false,
        "missing_precision": ratio(found, found + false),
        "missing_recall": ratio(found, found + skipped),
    }
