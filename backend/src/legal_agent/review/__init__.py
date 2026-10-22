"""Rà soát hợp đồng — phần chạy được KHÔNG cần LLM.

    profile.py     bước Plan: loại hợp đồng, vai trò của X, thương mại hay dân sự
    classify.py    loại điều khoản (taxonomy) của từng Điều: theo tên, rồi theo nội dung
    checks.py      các item checklist kiểu "thiếu": thiếu điều khoản, thiếu thông tin các bên
    evaluation.py  chấm bằng hợp đồng thử (data/contracts/) — đã biết đáp án

Các item cần hiểu nội dung (rule, llm) thuộc bước Agent sau.
"""

from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.review.checks import applies, missing_checks
from legal_agent.review.classify import ClauseClassifier, LabelledExample
from legal_agent.review.models import ArticleTypes, ContractProfile, Finding, ReviewResult
from legal_agent.review.profile import detect_profile


def review_contract(
    contract: ParsedContract,
    taxonomy: Taxonomy,
    items: Sequence[ChecklistItem],
    classifier: ClauseClassifier,
    *,
    exclude_source: str = "",
) -> ReviewResult:
    """exclude_source: id hợp đồng — khi chấm, không cho tầng 2 nhìn nhãn của chính nó."""
    profile = detect_profile(contract, taxonomy)
    articles = []
    for article in contract.articles:
        types, method = classifier.classify(
            article.title, article.text, profile.contract_type, exclude_source=exclude_source
        )
        articles.append(
            ArticleTypes(
                article=article.number, title=article.title, clause_types=types, method=method
            )
        )
    for i, appendix in enumerate(contract.appendices, 1):
        text = "\n".join([*appendix.lines, *(" | ".join(r) for t in appendix.tables for r in t)])
        types, method = classifier.classify(
            appendix.title, text, profile.contract_type, exclude_source=exclude_source
        )
        articles.append(
            ArticleTypes(article=f"PL{i}", title=appendix.title, clause_types=types, method=method)
        )
    present = {t for a in articles for t in a.clause_types}
    findings = missing_checks(profile, present, contract.parties, items, taxonomy)
    return ReviewResult(
        profile=profile, articles=articles, present_types=sorted(present), findings=findings
    )


__all__ = [
    "ArticleTypes",
    "ClauseClassifier",
    "ContractProfile",
    "Finding",
    "LabelledExample",
    "ReviewResult",
    "applies",
    "detect_profile",
    "missing_checks",
    "review_contract",
]
