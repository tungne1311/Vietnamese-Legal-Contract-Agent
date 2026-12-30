"""Kiểm tra chéo giữa taxonomy, checklist và danh mục văn bản luật."""

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from legal_agent.knowledge.cited import CitedLawIndex, name_key, number_key
from legal_agent.knowledge.loader import KnowledgeBase
from legal_agent.knowledge.models import (
    IN_FORCE,
    NAMED_TYPES,
    NO_NUMBER,
    ChecklistItem,
    Taxonomy,
)


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    todos: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def validate_knowledge(kb: KnowledgeBase) -> ValidationReport:
    report = ValidationReport()
    _check_taxonomy(kb, report)
    _check_items(kb, report)
    _check_mandatory_coverage(kb, report)
    _check_cited_laws(kb, report)
    _check_style(kb, report)
    return report


def _check_style(kb: KnowledgeBase, report: ValidationReport) -> None:
    """style.yaml (việc 6.3): loại hợp đồng phải có trong taxonomy. Đối chiếu với hợp đồng mẫu
    của X nằm ở review/style.py (cần đọc file mẫu) — `legal-agent knowledge validate` gọi cả hai."""
    if kb.style is None:
        return
    for code in sorted(set(kb.style.contract_types) - set(kb.taxonomy.contract_types)):
        report.errors.append(f"style.yaml: loại hợp đồng '{code}' không có trong taxonomy.yaml")
    for code in sorted(set(kb.taxonomy.contract_types) - set(kb.style.contract_types)):
        report.todos.append(f"style.yaml: chưa có quy ước cho loại hợp đồng '{code}'")


def _check_taxonomy(kb: KnowledgeBase, report: ValidationReport) -> None:
    tax, sources = kb.taxonomy, kb.legal_sources.sources

    for ct_code, ct in tax.contract_types.items():
        if ct.default_x_role not in tax.x_roles:
            report.errors.append(
                f"contract_type {ct_code}: default_x_role '{ct.default_x_role}' không hợp lệ"
            )
        for law in ct.main_laws:
            if law not in sources:
                report.errors.append(
                    f"contract_type {ct_code}: main_laws '{law}' không có trong legal_sources.yaml"
                )

    for code, n in Counter(c.code for c in tax.clause_types).items():
        if n > 1:
            report.errors.append(f"clause_type '{code}' bị khai báo {n} lần")

    for c in tax.clause_types:
        unknown = set(c.contract_types) - set(tax.contract_types)
        if unknown:
            report.errors.append(f"clause_type {c.code}: contract_types lạ {sorted(unknown)}")
        extra = set(c.mandatory_for) - set(c.contract_types)
        if extra:
            report.errors.append(
                f"clause_type {c.code}: mandatory_for {sorted(extra)} "
                "không nằm trong contract_types"
            )


def _check_items(kb: KnowledgeBase, report: ValidationReport) -> None:
    tax, sources = kb.taxonomy, kb.legal_sources.sources
    clause_types = {c.code: c for c in tax.clause_types}
    allowed = {
        "risk_kind": tax.risk_kinds,
        "check_method": tax.check_methods,
        "severity": tax.severity_levels,
        "x_role": tax.x_roles,
    }

    for item_id, n in Counter(i.id for i in kb.checklist.items).items():
        if n > 1:
            report.errors.append(f"id '{item_id}' bị trùng {n} lần")

    for item in kb.checklist.items:
        ct = clause_types.get(item.clause_type)
        if ct is None:
            report.errors.append(
                f"{item.id}: clause_type '{item.clause_type}' không có trong taxonomy"
            )
        else:
            extra = set(item.contract_types) - set(ct.contract_types)
            if extra:
                report.errors.append(
                    f"{item.id}: contract_types {sorted(extra)} không thuộc clause_type '{ct.code}'"
                )

        for field_name, values in allowed.items():
            value = getattr(item, field_name)
            if value not in values:
                report.errors.append(f"{item.id}: {field_name} '{value}' không hợp lệ")
        if item.condition is not None and item.condition not in tax.conditions:
            report.errors.append(f"{item.id}: condition '{item.condition}' không hợp lệ")

        for ref in item.legal_basis:
            doc, _, article = ref.partition("#")
            if doc not in sources:
                report.errors.append(
                    f"{item.id}: legal_basis '{ref}' — văn bản '{doc}' "
                    "không có trong legal_sources.yaml"
                )
            elif article == "?":
                report.todos.append(f"{item.id}: tra điều cụ thể cho '{doc}'")

        if item.is_policy:
            # Không có căn cứ luật thì không có gì để đối chiếu — chính sách cần X phê duyệt
            if item.verified:
                report.errors.append(f"{item.id}: verified=true nhưng không có legal_basis")
            if item.approval is None:
                report.todos.append(f"{item.id}: chính sách chưa được phê duyệt (approval)")
        elif item.approval is not None:
            report.errors.append(
                f"{item.id}: có legal_basis thì đối chiếu bằng 'verified', không dùng 'approval'"
            )

        _check_rule(item, set(tax.units), report)
        _check_rule_groups(item, tax, report)


def _check_rule_groups(item: ChecklistItem, tax: Taxonomy, report: ValidationReport) -> None:
    """Mỗi `value_by` và mỗi nhóm của nó phải có tên trong taxonomy.rule_groups: câu giải thích
    cho người dùng không được hiện mã."""
    for rule in item.rules:
        if not rule.value_by:
            continue
        group = tax.rule_groups.get(rule.value_by)
        if group is None:
            report.errors.append(
                f"{item.id}: value_by '{rule.value_by}' không có trong taxonomy.rule_groups"
            )
            continue
        for code in rule.values or {}:
            if code not in group.values:
                report.errors.append(
                    f"{item.id}: nhóm '{code}' của '{rule.value_by}' chưa có tên trong "
                    f"taxonomy.rule_groups"
                )


def _check_rule(item: ChecklistItem, units: set[str], report: ValidationReport) -> None:
    if item.check_method != "rule":
        if item.rule is not None:
            report.errors.append(f"{item.id}: có 'rule' nhưng check_method không phải 'rule'")
        return
    if not item.rules:
        report.errors.append(f"{item.id}: check_method 'rule' nhưng thiếu trường 'rule'")
    for rule in item.rules:
        if rule.unit not in units:
            report.errors.append(f"{item.id}: đơn vị '{rule.unit}' không có trong taxonomy.units")
        if rule.values and any(v is None for v in rule.values.values()):
            report.todos.append(f"{item.id}: điền ngưỡng còn trống trong rule.values")
        if (when := rule.group_if_found) is not None:
            others = {r.extract for r in item.rules} - {rule.extract}
            groups = {g for r in item.rules if r.extract == rule.extract for g in (r.values or {})}
            if when.extract not in others:
                report.errors.append(
                    f"{item.id}: group_if_found.extract '{when.extract}' không phải đại lượng "
                    f"khác của item"
                )
            if when.group not in groups:
                report.errors.append(
                    f"{item.id}: group_if_found.group '{when.group}' không phải nhóm của "
                    f"'{rule.extract}'"
                )


def _check_mandatory_coverage(kb: KnowledgeBase, report: ValidationReport) -> None:
    """Mỗi cặp (loại điều khoản bắt buộc, loại HĐ) phải có ít nhất một item 'missing'."""
    covered = {
        (i.clause_type, ct)
        for i in kb.checklist.items
        if i.check_method == "missing"
        for ct in i.contract_types
    }
    for c in kb.taxonomy.clause_types:
        for ct in c.mandatory_for:
            if (c.code, ct) not in covered:
                report.errors.append(
                    f"'{c.code}' bắt buộc với '{ct}' nhưng chưa có item check_method: missing"
                )


# --- cited_laws.yaml (việc 5.4) --------------------------------------------------------------


def _check_cited_laws(kb: KnowledgeBase, report: ValidationReport) -> None:
    """Danh mục văn bản ở phần "Căn cứ": khớp vbpl.vn, legal_sources.yaml, và nhất quán với nhau."""
    index = CitedLawIndex(kb.cited_laws, kb.vbpl_status)
    sources = kb.legal_sources.sources
    targets = {d.law.replaced_by for d in index.docs.values() if d.law.replaced_by}
    for code, doc in index.docs.items():
        law, err = doc.law, report.errors.append
        if law.doc_type in NAMED_TYPES:
            if not law.name.startswith(law.doc_type):
                err(f"cited_laws {code}: name '{law.name}' phải bắt đầu bằng '{law.doc_type}'")
        else:
            if law.name != law.doc_type:
                err(f"cited_laws {code}: {law.doc_type} thì name là '{law.doc_type}'")
            if law.number == NO_NUMBER:
                err(f"cited_laws {code}: {law.doc_type} phải có số hiệu")
            if code in targets and not (law.issuer and law.about):
                err(f"cited_laws {code}: thay cho văn bản khác thì cần issuer, about (đoạn sửa)")
        if code in sources:
            source = sources[code]
            if (source.number, source.doc_type) != (law.number, law.doc_type):
                err(f"cited_laws {code}: số hiệu / loại khác legal_sources.yaml ({source.number})")

        if doc.vbpl is None:
            err(
                f"cited_laws {code}: chưa có tình trạng trên vbpl.vn"
                " — chạy `legal-agent corpus status`"
            )
        else:
            if doc.vbpl.number != law.number:
                err(f"cited_laws {code}: số hiệu '{law.number}', vbpl.vn ghi '{doc.vbpl.number}'")
            if doc.vbpl.doc_type != law.doc_type:
                err(f"cited_laws {code}: loại '{law.doc_type}', vbpl.vn ghi '{doc.vbpl.doc_type}'")
            if doc.vbpl.issued is None:
                err(f"cited_laws {code}: vbpl.vn không có ngày ban hành")

        if law.replaced_by:
            target = index.docs.get(law.replaced_by)
            if target is None:
                err(f"cited_laws {code}: replaced_by '{law.replaced_by}' không có trong danh mục")
            elif target.expired or target.law.replaced_by:
                err(f"cited_laws {code}: văn bản thay thế {target.code} cũng đã hết hiệu lực")
            elif target.vbpl is not None and target.vbpl.legal_force not in IN_FORCE:
                err(f"cited_laws {code}: vbpl.vn chưa ghi {target.code} còn hiệu lực")
            if not doc.expired:
                err(
                    f"cited_laws {code}: có replaced_by nhưng chưa hết hiệu lực — vbpl.vn ghi "
                    f"'{doc.vbpl.legal_force_vi if doc.vbpl else '?'}' và không có ended_by"
                )
        elif doc.expired:
            report.todos.append(f"cited_laws {code}: đã hết hiệu lực, chưa ghi văn bản thay thế")

        if (law.ended_by is None) != (law.ended_on is None):
            err(f"cited_laws {code}: ended_by và ended_on phải đi cùng nhau")
        if law.ended_by:
            ender = sources.get(law.ended_by.split("#", 1)[0])
            if ender is None:
                err(
                    f"cited_laws {code}: ended_by '{law.ended_by}'"
                    " không thuộc văn bản nào trong kho"
                )
            elif ender.effective_from != law.ended_on:
                err(
                    f"cited_laws {code}: ended_on {law.ended_on} khác ngày có hiệu lực của "
                    f"{law.ended_by.split('#', 1)[0]} ({ender.effective_from})"
                )
    report.errors += [f"cited_laws: {p}" for p in index.duplicates()]


def check_cited_law_texts(kb: KnowledgeBase, cite: Callable[[str], str]) -> list[str]:
    """Nguyên văn `ended_by` phải nói văn bản đó hết hiệu lực: có số hiệu (hoặc tên) của nó và cụm
    "hết hiệu lực". `cite`: tra nguyên văn trong kho luật (LegalCorpus.cite)."""
    errors: list[str] = []
    for code, law in kb.cited_laws.documents.items():
        if not law.ended_by:
            continue
        try:
            text = " ".join(cite(law.ended_by).split())
        except Exception as exc:  # noqa: BLE001 — báo lỗi của từng căn cứ, không dừng
            errors.append(f"cited_laws {code}: không đọc được {law.ended_by}: {exc}")
            continue
        names = [number_key(n) for n in (law.number, *law.other_numbers) if n != NO_NUMBER]
        mentioned = any(n in number_key(text) for n in names) or name_key(law.name) in name_key(
            text
        )
        if not mentioned or not re.search(r"hết\s+hiệu\s+lực", text, re.IGNORECASE):
            errors.append(
                f"cited_laws {code}: nguyên văn {law.ended_by}"
                f" không ghi '{law.number}' hết hiệu lực"
            )
    return errors
