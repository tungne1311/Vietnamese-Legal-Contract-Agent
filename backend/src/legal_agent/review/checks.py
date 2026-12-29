"""Các item checklist kiểu "thiếu" (check_method: missing) — không cần LLM.

- Thiếu ĐIỀU KHOẢN: loại điều khoản của item không có ở Điều/phụ lục nào (vd không có Điều bất
  khả kháng → CH-20).
- Thiếu THÔNG TIN CÁC BÊN (item loại chu_the: CH-01, LD-01): kiểm tra các dòng "Khóa: giá trị"
  ở phần các bên có đủ mã số, địa chỉ, người đại diện… không.
"""

from collections.abc import Sequence

from legal_agent.contract_reader.models import ParsedParty
from legal_agent.contract_reader.structure import split_details
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.review.models import ContractProfile, Finding
from legal_agent.review.profile import is_individual

# Mỗi yêu cầu: (tên hiển thị, các từ có thể có trong KHÓA của dòng thông tin)
# "Do Ông (Bà): … – làm đại diện" (hợp đồng thật) cũng là dòng người đại diện
_REPRESENTATIVE = ("đại diện", "người giao kết", "do ông", "do bà")
_ORGANISATION = [
    ("mã số doanh nghiệp/mã số thuế", ("mã số", "mst")),
    ("địa chỉ", ("địa chỉ", "trụ sở")),
    ("người đại diện", _REPRESENTATIVE),
]
_PERSON = [
    ("số định danh/CCCD", ("định danh", "cccd", "cmnd", "căn cước")),
    ("địa chỉ/nơi cư trú", ("địa chỉ", "cư trú", "thường trú")),
]
_EMPLOYEE = [
    ("ngày sinh", ("ngày sinh", "sinh ngày")),
    ("giới tính", ("giới tính",)),
    *_PERSON,
]
_EMPLOYER = [
    ("địa chỉ", ("địa chỉ", "trụ sở")),
    ("người giao kết và chức danh", _REPRESENTATIVE),
]
# NSDLĐ là cá nhân, hộ gia đình (vd thuê người giúp việc): Điều 21.1.a BLLĐ chỉ cần tên, địa chỉ
_INDIVIDUAL_EMPLOYER = [("địa chỉ/nơi cư trú", ("địa chỉ", "cư trú", "thường trú"))]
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
                findings.append(_finding(item, "Thiếu " + "; ".join(gaps)))
        elif item.clause_type not in present_types:
            findings.append(_finding(item, f"Không có điều khoản “{names[item.clause_type]}”"))
    return findings


def _finding(item: ChecklistItem, explanation: str) -> Finding:
    return Finding(
        item=item.id,
        explanation=explanation,
        method="missing",
        severity=item.severity,
        risk_kind=item.risk_kind,
        legal_basis=list(item.legal_basis),
        fix=item.fix,
    )


def _party_gaps(parties: Sequence[ParsedParty], *, labour: bool) -> list[str]:
    gaps = []
    x_known = any(p.is_x for p in parties)
    for party in parties:
        individual = is_individual(party)
        if labour:
            # Bên là X là NSDLĐ. Chưa biết X thì đoán theo loại chủ thể: cá nhân là NLĐ.
            employer = party.is_x if x_known else not individual
            if employer:
                required = _INDIVIDUAL_EMPLOYER if individual else _EMPLOYER
            else:
                required = _EMPLOYEE
        else:
            required = _PERSON if individual else _ORGANISATION
        # mục dính nhau ("Nơi mở tài khoản: … Đại diện theo pháp luật: …") được tách ra trước
        keys = " ".join(
            (k or v).lower() for key, value in party.details for k, v in split_details(key, value)
        )
        missing = [label for label, words in required if not any(w in keys for w in words)]
        if labour and required is _EMPLOYER and not _has_title(party):
            missing.append("chức danh người giao kết")
        if missing:
            gaps.append(f"{', '.join(missing)} của Bên {party.role} ({party.name})")
    return gaps


def _has_title(party: ParsedParty) -> bool:
    text = " ".join(f"{k} {v}" for k, v in party.details).lower()
    return any(w in text for w in ("chức danh", "chức vụ"))
