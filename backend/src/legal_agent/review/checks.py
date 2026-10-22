"""Các item checklist kiểu "thiếu" (check_method: missing) — không cần LLM.

- Thiếu ĐIỀU KHOẢN: loại điều khoản của item không có ở Điều/phụ lục nào (vd không có Điều bất
  khả kháng → CH-20).
- Thiếu THÔNG TIN CÁC BÊN (item loại chu_the: CH-01, LD-01): kiểm tra các dòng "Khóa: giá trị"
  ở phần các bên có đủ mã số, địa chỉ, người đại diện… không.
"""

from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedParty
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.review.models import ContractProfile, Finding
from legal_agent.review.profile import is_individual

# Mỗi yêu cầu: (tên hiển thị, các từ có thể có trong KHÓA của dòng thông tin)
_ORGANISATION = [
    ("mã số doanh nghiệp/mã số thuế", ("mã số", "mst")),
    ("địa chỉ", ("địa chỉ", "trụ sở")),
    ("người đại diện", ("đại diện", "người giao kết")),
]
_PERSON = [
    ("số định danh/CCCD", ("định danh", "cccd", "cmnd", "căn cước")),
    ("địa chỉ/nơi cư trú", ("địa chỉ", "cư trú", "thường trú")),
]
_EMPLOYEE = [
    ("ngày sinh", ("ngày sinh",)),
    ("giới tính", ("giới tính",)),
    *_PERSON,
]
_EMPLOYER = [
    ("địa chỉ", ("địa chỉ", "trụ sở")),
    ("người giao kết và chức danh", ("đại diện", "người giao kết")),
]
_PARTIES_CLAUSE = "chu_the"


def applies(item: ChecklistItem, profile: ContractProfile) -> bool:
    return (
        profile.contract_type in item.contract_types
        and (item.condition is None or item.condition == profile.condition)
        and item.x_role in ("any", profile.x_role)
    )


def missing_checks(
    profile: ContractProfile,
    present_types: set[str],
    parties: Sequence[ParsedParty],
    items: Sequence[ChecklistItem],
    taxonomy: Taxonomy,
) -> list[Finding]:
    names = {c.code: c.name for c in taxonomy.clause_types}
    findings = []
    for item in items:
        if item.check_method != "missing" or not applies(item, profile):
            continue
        if item.clause_type == _PARTIES_CLAUSE:
            gaps = _party_gaps(parties, labour=profile.contract_type == "lao_dong")
            if gaps:
                findings.append(Finding(item=item.id, explanation="Thiếu " + "; ".join(gaps)))
        elif item.clause_type not in present_types:
            findings.append(
                Finding(
                    item=item.id,
                    explanation=f"Không có điều khoản “{names[item.clause_type]}”",
                )
            )
    return findings


def _party_gaps(parties: Sequence[ParsedParty], *, labour: bool) -> list[str]:
    gaps = []
    for party in parties:
        if labour:
            required = _EMPLOYEE if is_individual(party) else _EMPLOYER
        else:
            required = _PERSON if is_individual(party) else _ORGANISATION
        keys = " ".join((key or value).lower() for key, value in party.details)
        missing = [label for label, words in required if not any(w in keys for w in words)]
        if labour and not is_individual(party) and not _has_title(party):
            missing.append("chức danh người giao kết")
        if missing:
            gaps.append(f"{', '.join(missing)} của Bên {party.role} ({party.name})")
    return gaps


def _has_title(party: ParsedParty) -> bool:
    text = " ".join(f"{k} {v}" for k, v in party.details).lower()
    return any(w in text for w in ("chức danh", "chức vụ"))
