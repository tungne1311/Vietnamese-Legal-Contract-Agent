"""Kiểm tra chéo giữa taxonomy, checklist và danh mục văn bản luật."""

from collections import Counter
from dataclasses import dataclass, field

from legal_agent.knowledge.loader import KnowledgeBase
from legal_agent.knowledge.models import ChecklistItem, Taxonomy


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
    return report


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
