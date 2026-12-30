"""Rà soát hợp đồng.

Không cần LLM:
    profile.py     bước Plan: loại hợp đồng, vai trò của X, thương mại hay dân sự
    classify.py    loại điều khoản (taxonomy) của từng Điều: theo tên, theo nội dung, theo
                   từng đoạn (chủ đề phụ nằm trong Điều), rồi theo từng khoản (việc 5.6)
    checks.py      các item checklist kiểu "thiếu": thiếu điều khoản, thiếu thông tin các bên
    legal_bases.py phần "Căn cứ" viện dẫn văn bản đã hết hiệu lực (việc 5.4)
    style.py       quy ước văn phong: cách gọi các bên, đánh số khoản — của hợp đồng đang xét và
                   của X (style.yaml); đoạn sửa đề xuất viết và được kiểm theo quy ước đó (việc 6.3)
Có LLM:
    agent.py       item `rule` + `llm`: tóm tắt, hỏi theo từng Điều, kiểm chứng trích dẫn
    rules.py       item `rule`: so giá trị LLM trích được với ngưỡng (bằng Python)
Chấm điểm:
    evaluation.py  chấm bằng hợp đồng thử (data/contracts/) — đã biết đáp án
"""

from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.knowledge.cited import CitedLawIndex
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.review.checks import applies, missing_checks
from legal_agent.review.classify import ClauseClassifier, LabelledExample
from legal_agent.review.legal_bases import check_legal_bases
from legal_agent.review.models import ArticleTypes, ContractProfile, Finding, ReviewResult
from legal_agent.review.profile import detect_profile

# Điều "chứa đủ thứ": tên không nói lên nội dung, nên chủ đề chỉ "có nhắc tới" ở từng đoạn cũng
# được đem ra hỏi (vd khoản thanh toán nằm trong "Điều khoản thi hành")
_CATCH_ALL = {"quyen_nghia_vu", "dieu_khoan_cuoi"}


def review_contract(
    contract: ParsedContract,
    taxonomy: Taxonomy,
    items: Sequence[ChecklistItem],
    classifier: ClauseClassifier,
    *,
    exclude_source: str = "",
    cited_laws: CitedLawIndex | None = None,
) -> ReviewResult:
    """exclude_source: id hợp đồng — khi chấm, không cho tầng 2 nhìn nhãn của chính nó.
    cited_laws: danh mục văn bản + tình trạng hiệu lực — có thì kiểm phần "Căn cứ" (việc 5.4)."""
    profile = detect_profile(contract, taxonomy)
    articles = []
    for article in contract.articles:
        types, method = classifier.classify(
            article.title, article.text, profile.contract_type, exclude_source=exclude_source
        )
        confident, mentioned = classifier.paragraph_topics(
            article.lines, profile.contract_type, exclude_source=exclude_source
        )
        catch_all = method != "title" or set(types) <= _CATCH_ALL
        also = [t for t in (*confident, *(mentioned if catch_all else ())) if t not in types]
        # khoản nói về loại khác (việc 5.6): chỉ thêm câu hỏi ở Điều này
        clauses = classifier.clause_topics(
            article.lines, types, profile.contract_type, exclude_source=exclude_source
        )
        articles.append(
            ArticleTypes(
                article=article.number,
                title=article.title,
                clause_types=types,
                method=method,
                also=also,
                mentioned=[t for t in mentioned if t not in types and t not in also],
                clauses=clauses,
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
    # "thiếu điều khoản" chỉ báo khi không Điều nào, không đoạn nào nói tới loại đó. Loại theo
    # khoản (tầng 4) không tính: ngưỡng của nó chọn để hỏi thêm, không phải để kết luận "có"
    present = {t for a in articles for t in (*a.clause_types, *a.also, *a.mentioned)}
    findings = missing_checks(profile, present, contract.parties, items, taxonomy)
    bases = []
    if cited_laws is not None:
        found, bases = check_legal_bases(contract, profile, items, cited_laws)
        findings += found
    return ReviewResult(
        profile=profile,
        articles=articles,
        present_types=sorted(present),
        findings=findings,
        legal_bases=bases,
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
