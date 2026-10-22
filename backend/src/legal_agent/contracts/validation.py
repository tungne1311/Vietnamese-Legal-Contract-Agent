"""Kiểm tra chéo hợp đồng mẫu / hợp đồng thử với taxonomy và checklist.

Quy ước chấm điểm (docs/contracts.md): với hợp đồng thử, mọi item áp dụng được mà KHÔNG có
trong `expected` đều được coi là "không có rủi ro". Vì vậy kiểm tra ở đây cố bắt các chỗ nhãn
không khớp nội dung — nhất là điều khoản bị thiếu mà quên gắn nhãn.
"""

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field

from legal_agent.contracts.models import ContractDoc
from legal_agent.knowledge.loader import KnowledgeBase
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.knowledge.validation import ValidationReport

# Item kiểm tra phần thông tin các bên: phần này luôn có, nên "thiếu" nghĩa là thiếu thông tin
_PARTIES_CLAUSE = "chu_the"


@dataclass
class Coverage:
    """Mỗi item checklist có bao nhiêu ví dụ rủi ro trong bộ hợp đồng thử."""

    positives: Counter[str] = field(default_factory=Counter)
    traps: Counter[str] = field(default_factory=Counter)
    applicable: Counter[str] = field(default_factory=Counter)  # số hợp đồng thử item áp dụng được


def applies(item: ChecklistItem, doc: ContractDoc) -> bool:
    """Item có áp dụng cho hợp đồng này không (loại hợp đồng, điều kiện, vai trò của X)."""
    return (
        doc.contract_type in item.contract_types
        and (item.condition is None or item.condition == doc.condition)
        and item.x_role in ("any", doc.x_role)
    )


def validate_contracts(
    docs: Sequence[ContractDoc], kb: KnowledgeBase
) -> tuple[ValidationReport, Coverage]:
    report, coverage = ValidationReport(), Coverage()
    for doc_id, n in Counter(d.id for d in docs).items():
        if n > 1:
            report.errors.append(f"id hợp đồng '{doc_id}' bị trùng")
    for doc in docs:
        _check_doc(doc, kb, report, coverage)

    tests = [d for d in docs if d.kind == "test"]
    if tests:
        for item in kb.checklist.items:
            if coverage.applicable[item.id] and not coverage.positives[item.id]:
                report.todos.append(f"{item.id}: chưa có hợp đồng thử nào cài rủi ro này")
    return report, coverage


def _check_doc(
    doc: ContractDoc, kb: KnowledgeBase, report: ValidationReport, coverage: Coverage
) -> None:
    tax = kb.taxonomy
    items = {i.id: i for i in kb.checklist.items}
    clause_types = {c.code: c for c in tax.clause_types}
    where = doc.id

    # --- hình thức chung -----------------------------------------------------------
    if doc.contract_type not in tax.contract_types:
        report.errors.append(
            f"{where}: contract_type '{doc.contract_type}' không có trong taxonomy"
        )
        return
    if doc.x_role not in tax.x_roles or doc.x_role == "any":
        report.errors.append(f"{where}: x_role '{doc.x_role}' không hợp lệ")
    if (doc.contract_type == "lao_dong") != (doc.condition is None):
        report.errors.append(
            f"{where}: condition phải bỏ trống với hợp đồng lao động và bắt buộc với loại khác"
        )
    if sorted(p.role for p in doc.parties) != ["A", "B"]:
        report.errors.append(f"{where}: phải có đúng hai bên, vai trò A và B")
    for number, n in Counter(a.number for a in doc.articles).items():
        if n > 1:
            report.errors.append(f"{where}: Điều {number} bị trùng")
    for part, label in [
        *((a, f"Điều {a.number}") for a in doc.articles),
        *((p, f"phụ lục '{p.title}'") for p in doc.appendices),
    ]:
        if not part.clause_types and label.startswith("Điều"):
            report.errors.append(f"{where}: {label} chưa gắn clause_types")
        for code in part.clause_types:
            ct = clause_types.get(code)
            if ct is None:
                report.errors.append(f"{where}: {label} có clause_type lạ '{code}'")
            elif doc.contract_type not in ct.contract_types:
                report.errors.append(
                    f"{where}: {label}: '{code}' không dùng cho hợp đồng {doc.contract_type}"
                )

    present = doc.clause_types
    mandatory = {c.code for c in tax.clause_types if doc.contract_type in c.mandatory_for}

    # --- hợp đồng mẫu: đủ điều khoản bắt buộc, không có rủi ro -----------------------
    if doc.kind == "template":
        if doc.scenario != "mau_x" or doc.x_party != "A":
            report.errors.append(f"{where}: hợp đồng mẫu phải có scenario mau_x và X là Bên A")
        if doc.expected:
            report.errors.append(f"{where}: hợp đồng mẫu không được có rủi ro (expected)")
        for code in sorted(mandatory - present):
            report.errors.append(f"{where}: mẫu thiếu loại điều khoản bắt buộc '{code}'")
        return

    # --- hợp đồng thử: nhãn khớp nội dung -----------------------------------------------
    labelled: set[str] = set()
    for i, finding in enumerate(doc.expected, 1):
        label = f"{where}: expected #{i} ({finding.item})"
        item = items.get(finding.item)
        if item is None:
            report.errors.append(f"{label}: item không có trong checklist")
            continue
        if not applies(item, doc):
            report.errors.append(
                f"{label}: item không áp dụng cho hợp đồng này "
                f"(loại {doc.contract_type}, điều kiện {doc.condition}, X là {doc.x_role})"
            )
        if (finding.item, finding.article) in {(f.item, f.article) for f in doc.expected[: i - 1]}:
            report.errors.append(f"{label}: trùng nhãn cùng item, cùng Điều")
        for other in finding.accept_also:
            if other not in items or other == finding.item:
                report.errors.append(f"{label}: accept_also '{other}' không hợp lệ")
            elif not applies(items[other], doc):
                report.errors.append(f"{label}: accept_also '{other}' không áp dụng cho hợp đồng")
        labelled.add(finding.item)
        _check_location(doc, finding.article, finding.quote, item, label, present, report)

    for trap in doc.not_expected:
        label = f"{where}: not_expected ({trap.item})"
        if trap.item not in items:
            report.errors.append(f"{label}: item không có trong checklist")
        elif trap.item in labelled:
            report.errors.append(f"{label}: item vừa là rủi ro vừa là bẫy")
        if trap.article is not None and doc.article(trap.article) is None:
            report.errors.append(f"{label}: không có Điều {trap.article}")

    # Thiếu một loại điều khoản mà có item "missing" áp dụng được → phải gắn nhãn item đó
    for item in kb.checklist.items:
        if not applies(item, doc):
            continue
        coverage.applicable[item.id] += 1
        missing_check = item.check_method == "missing" and item.clause_type != _PARTIES_CLAUSE
        if missing_check and item.clause_type not in present and item.id not in labelled:
            report.errors.append(
                f"{where}: không có điều khoản '{item.clause_type}' nhưng thiếu nhãn {item.id}"
            )
    for code in sorted(mandatory - present):
        if not any(
            items[i].clause_type == code for i in labelled if i in items
        ):  # thiếu điều khoản bắt buộc mà không item nào nói tới
            report.errors.append(f"{where}: thiếu điều khoản bắt buộc '{code}' nhưng không có nhãn")

    coverage.positives.update(labelled)
    coverage.traps.update(t.item for t in doc.not_expected)


def _check_location(
    doc: ContractDoc,
    article_no: str | None,
    quote: str | None,
    item: ChecklistItem,
    label: str,
    present: set[str],
    report: ValidationReport,
) -> None:
    is_missing = item.check_method == "missing" and item.clause_type != _PARTIES_CLAUSE
    if article_no is None:
        if is_missing:
            if item.clause_type in present:
                report.errors.append(
                    f"{label}: nhãn 'thiếu {item.clause_type}' nhưng hợp đồng có điều khoản này"
                )
        elif item.clause_type != _PARTIES_CLAUSE and item.scope != "whole_contract":
            report.errors.append(f"{label}: cần ghi Điều chứa rủi ro (article)")
        if quote and not _contains(_whole_text(doc), quote):
            report.errors.append(f"{label}: không tìm thấy quote trong hợp đồng")
        return

    if is_missing:
        report.errors.append(f"{label}: item kiểm tra 'thiếu điều khoản' thì article phải bỏ trống")
    article = doc.article(article_no)
    if article is None:
        report.errors.append(f"{label}: không có Điều {article_no}")
        return
    if item.clause_type not in article.clause_types and item.scope != "whole_contract":
        report.errors.append(
            f"{label}: Điều {article_no} chưa gắn clause_type '{item.clause_type}' của item"
        )
    if not quote:
        report.errors.append(f"{label}: cần quote — trích đoạn thể hiện rủi ro")
    elif not _contains(article.text, quote):
        report.errors.append(f"{label}: quote không có trong Điều {article_no}")


def _whole_text(doc: ContractDoc) -> str:
    parties = [
        f"{p.label} {p.name} " + " ".join(f"{k}: {v}" for k, v in p.details) for p in doc.parties
    ]
    return "\n".join([*parties, *(a.text for a in doc.articles), *(p.text for p in doc.appendices)])


def _contains(text: str, quote: str) -> bool:
    return _normalize(quote) in _normalize(text)


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()
