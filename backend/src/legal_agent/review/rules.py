"""Item kiểu `rule`: LLM chỉ TRÍCH giá trị (kèm đơn vị, nhóm), còn so với ngưỡng là việc của Python.

LLM hay sai khi so số và đổi đơn vị; code thì không, và kiểm tra lại được. Nguyên tắc: không chắc
thì trả `needs_review`, không tự kết luận —
- không xác định được nhóm của ngưỡng (vùng lương, vị trí công việc…) VÀ kết luận khác nhau tùy
  nhóm. Con số đạt cả ngưỡng khắt khe nhất (lương 7,2 triệu ≥ mức vùng I) hoặc vi phạm cả ngưỡng dễ
  nhất (lương 3,5 triệu < mức vùng IV) thì kết luận luôn, không cần biết nhóm;
- đơn vị không quy đổi được, hoặc đơn vị lạ. Ngày theo lịch ↔ ngày làm việc chỉ biết một chiều (số
  ngày làm việc không vượt số ngày theo lịch), nên chỉ kết luận khi chiều đó đủ để chắc chắn;
- quy đổi GẦN ĐÚNG (tháng ↔ ngày) mà giá trị nằm sát ngưỡng;
- hợp đồng có nhắc tới đại lượng nhưng không ra được con số (vd mẫu số khác câu hỏi);
- ngưỡng chỉ là cận của mức luật thật (`review_if_within`) và giá trị chưa vượt ngưỡng.

Hợp đồng có nhiều giá trị cho cùng đại lượng ("bảo hành 06 tháng, riêng máy điện tim 12 tháng"):
xét từng giá trị, lấy kết luận xấu nhất. Nhóm chỉ được dùng khi có câu nguyên văn chứng minh —
việc kiểm câu đó nằm ở agent.py (cần cả hợp đồng); nhóm không có chứng minh thì coi như chưa rõ.
"""

import operator
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from legal_agent.knowledge.models import ChecklistItem, GroupIfFound, RuleCondition, RuleGroup

# value_by → tên hiển thị và tên các nhóm (taxonomy.rule_groups)
GroupNames = Mapping[str, RuleGroup]


class ExtractedValue(BaseModel):
    """Một giá trị LLM trích từ hợp đồng — CHƯA so sánh. Cũng là schema LLM trả về."""

    item: str = Field(description="Mã item checklist, vd CH-13")
    extract: str = Field(description="Tên đại lượng cần trích, đúng như trong câu hỏi")
    quote: str = Field(description="Nguyên văn câu chứa giá trị; rỗng nếu không có")
    found: bool = Field(description="Hợp đồng có nói tới đại lượng này không")
    value: float | None = Field(description="Con số đúng như hợp đồng ghi; null nếu không ra số")
    unit: str | None = Field(description="Mã đơn vị đúng như hợp đồng ghi, hoặc 'khac'")
    group: str | None = Field(description="Nhóm áp dụng ngưỡng (nếu câu hỏi có); null nếu không rõ")
    group_quote: str = Field(
        description="Nguyên văn câu của hợp đồng chứa dữ kiện quyết định nhóm; rỗng nếu không có"
    )
    note: str = Field(description="Giải thích ngắn: mẫu số, điều kiện, vì sao không ra số…")


Outcome = Literal["finding", "needs_review", "ok"]

_OPS: dict[str, Callable[[float, float], bool]] = {
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
}
# (đơn vị hợp đồng, đơn vị ngưỡng) → hệ số. Quy đổi chính xác:
_EXACT = {
    ("nam", "thang"): 12.0,
    ("thang", "nam"): 1 / 12,
    ("tuan", "ngay"): 7.0,
    ("ngay", "tuan"): 1 / 7,
}
# Quy đổi gần đúng (1 tháng ≈ 30 ngày): sát ngưỡng trong khoảng ±_TOLERANCE → needs_review
_APPROX = {
    ("thang", "ngay"): 30.0,
    ("nam", "ngay"): 365.0,
    ("ngay", "thang"): 1 / 30,
    ("tuan", "thang"): 7 / 30,  # "trả lương hằng tuần" → ≈ 0,23 tháng
    ("thang", "tuan"): 30 / 7,
}
_TOLERANCE = 0.05
# Chỉ biết một chiều: số ngày làm việc ≤ số ngày theo lịch. Hợp đồng ghi N ngày theo lịch thì số
# ngày làm việc TỐI ĐA là N ("upper"); ghi N ngày làm việc thì số ngày theo lịch TỐI THIỂU là N.
_BOUND = {("ngay", "ngay_lam_viec"): "upper", ("ngay_lam_viec", "ngay"): "lower"}


def _fmt(value: float) -> str:
    """Số viết theo cách Việt Nam: 7200000 → "7.200.000", 0.5 → "0,5", 12.0 → "12"."""
    if float(value).is_integer():
        return f"{int(value):,}".replace(",", ".")
    return f"{value:.4g}".replace(".", ",")


def _dimension(value_by: str, groups: GroupNames) -> str:
    """ "dieu_kien_lam_viec" → "điều kiện làm việc"; chưa có tên thì giữ mã."""
    group = groups.get(value_by)
    return group.label if group else value_by


def _member(value_by: str, code: str, groups: GroupNames) -> str:
    """ "binh_thuong" → "“điều kiện bình thường”" (trong ngoặc kép vì tên có thể có dấu phẩy)."""
    group = groups.get(value_by)
    return f"“{group.values[code]}”" if group and code in group.values else code


def group_label(item: ChecklistItem, extract: str, code: str, groups: GroupNames) -> str:
    """Tên của nhóm `code` cho đại lượng `extract` của item, trong ngoặc kép; không có thì mã."""
    value_by = next((c.value_by for c in item.rules if c.extract == extract and c.value_by), None)
    return _member(value_by, code, groups) if value_by else code


# Mã có dấu gạch dưới (vd chua_thanh_nien_khuyet_tat_nang_nhoc_doc_hai). Mã một từ ("co",
# "khong") không thay: dễ trùng chữ thường trong câu.
_CODE = re.compile(r"(?<!\w)[A-Za-z0-9]+(?:_[A-Za-z0-9]+)+(?!\w)")
# Ghi chú của LLM hay hết câu bằng dấu chấm; đặt trong ngoặc hoặc nối bằng "; " thì thành
# ".)" / ".;".
# Giữ dấu chấm của "..." và "v.v.".
_STRAY_STOP = re.compile(r"(?<!\.)(?<!v\.v)\.(?=[);])")


def readable(text: str, groups: GroupNames) -> str:
    """Câu giải thích cho người đọc: thay mã nhóm còn sót bằng tên (ghi chú của LLM chép mã từ câu
    hỏi, hoặc câu của đề xuất lưu trước khi có tên nhóm; mã lạ giữ nguyên) và bỏ dấu chấm thừa
    trước ")" / ";"."""
    names: dict[str, str] = {}
    for value_by, group in groups.items():
        names[value_by] = group.label
        names.update({code: f"“{name}”" for code, name in group.values.items()})
    if names:
        text = _CODE.sub(lambda m: names.get(m.group(0), m.group(0)), text)
    return _STRAY_STOP.sub("", text)


def _aside(note: str) -> str:
    """Ghi chú đặt trong ngoặc sau câu chính; không có ghi chú thì không có ngoặc rỗng."""
    note = note.strip()
    return f" ({note})" if note else ""


@dataclass(frozen=True)
class RuleResult:
    outcome: Outcome
    explanation: str
    quote: str = ""


def evaluate_item(
    item: ChecklistItem,
    values: Sequence[ExtractedValue],
    unit_names: dict[str, str],
    groups: GroupNames | None = None,
) -> RuleResult:
    """Ghép kết quả các điều kiện của một item: có điều kiện vi phạm → finding; còn không, có
    điều kiện chưa kết luận được → needs_review; còn lại → ok. Một đại lượng có nhiều giá trị
    thì xét từng giá trị — kết luận xấu nhất thắng. `groups`: tên hiển thị của các nhóm, để câu
    giải thích không có mã."""
    result = _evaluate_item(item, values, unit_names, groups or {})
    return RuleResult(result.outcome, readable(result.explanation, groups or {}), result.quote)


def _evaluate_item(
    item: ChecklistItem,
    values: Sequence[ExtractedValue],
    unit_names: dict[str, str],
    groups: GroupNames,
) -> RuleResult:
    by_extract: dict[str, list[ExtractedValue]] = {}
    for v in values:
        if v.item == item.id:
            by_extract.setdefault(v.extract, []).append(v)
    # nhóm suy ra từ đại lượng khác của cùng phần (MB-04: đã có mốc riêng "kể từ ngày hết bảo
    # hành" thì mức "kể từ ngày giao hàng" là của hàng không bảo hành)
    for cond in item.rules:
        when = cond.group_if_found
        if when and any(v.found and v.value is not None for v in by_extract.get(when.extract, [])):
            by_extract[cond.extract] = [
                _regroup(v, when, cond.value_by, groups) for v in by_extract.get(cond.extract, [])
            ]
    results: list[RuleResult] = []
    # Chưa biết nhóm: xét chung mọi nhóm của các điều kiện cùng đại lượng (LD-12 chia nhóm vị trí
    # ra hai điều kiện: ngày theo lịch và ngày làm việc) — riêng cho từng giá trị
    no_group: dict[tuple[str, str, int], list[tuple[str, RuleResult]]] = {}
    for cond in item.rules:
        for n, value in enumerate(by_extract.get(cond.extract, [])):
            if _group_unknown(cond, value):
                assert cond.value_by
                no_group.setdefault((cond.extract, cond.value_by, n), []).extend(
                    _per_group(cond, value, unit_names, groups)
                )
            elif (result := evaluate(cond, value, unit_names, groups)) is not None:
                results.append(result)
    for (extract, value_by, n), per_group in no_group.items():
        results.append(_across_groups(value_by, by_extract[extract][n], per_group, groups))
    for outcome in ("finding", "needs_review"):
        hits = [r for r in results if r.outcome == outcome]
        if hits:
            # hai điều kiện cùng thiếu nhóm cho ra cùng một câu giải thích → chỉ ghi một lần
            explanation = "; ".join(dict.fromkeys(r.explanation for r in hits))
            return RuleResult(outcome, explanation, next(r.quote for r in hits))
    found = [v for vs in by_extract.values() for v in vs if v.found]
    groups = {v.group for v in found if v.group}
    known = {g for c in item.rules for g in (c.values or {})}
    if groups - known and any(c.value_by for c in item.rules):
        return RuleResult(
            "needs_review",
            f"Nhóm {', '.join(sorted(groups - known))} không có trong bảng ngưỡng",
            next(v.quote for v in found if v.group in groups - known),
        )
    return RuleResult("ok", "; ".join(r.explanation for r in results))


def _regroup(
    value: ExtractedValue, when: GroupIfFound, value_by: str | None, groups: GroupNames
) -> ExtractedValue:
    """Xếp giá trị vào nhóm `when.group`; ghi lý do vào note (hiện trong báo cáo)."""
    if not value.found or value.group == when.group:
        return value
    name = _member(value_by, when.group, groups) if value_by else when.group
    why = f"xếp vào nhóm {name} vì cùng phần đã có mốc tính riêng cho nhóm còn lại"
    return value.model_copy(
        update={"group": when.group, "note": "; ".join(filter(None, [value.note, why]))}
    )


def evaluate(
    cond: RuleCondition,
    value: ExtractedValue | None,
    unit_names: dict[str, str],
    groups: GroupNames | None = None,
) -> RuleResult | None:
    """Một điều kiện. None = điều kiện không áp dụng (hợp đồng không nói tới, hoặc khác nhóm)."""
    groups = groups or {}
    if value is None or not value.found:
        return None
    if _group_unknown(cond, value):
        assert cond.value_by
        per_group = _per_group(cond, value, unit_names, groups)
        return _across_groups(cond.value_by, value, per_group, groups)

    threshold = cond.value
    if cond.value_by:
        if not value.group:
            return RuleResult(
                "needs_review",
                f"Chưa xác định được {_dimension(cond.value_by, groups)} để chọn ngưỡng"
                f"{_aside(value.note)}",
                value.quote,
            )
        if value.group not in (cond.values or {}):
            return None  # nhóm thuộc điều kiện khác của cùng item
        threshold = (cond.values or {})[value.group]
        if threshold is None:
            return None  # nhóm này không có ngưỡng

    if value.value is None:
        return RuleResult("needs_review", f"Không xác định được con số: {value.note}", value.quote)
    assert threshold is not None
    return _compare(cond, value, threshold, unit_names)


def _group_unknown(cond: RuleCondition, value: ExtractedValue | None) -> bool:
    """Điều kiện có ngưỡng theo nhóm, hợp đồng có con số nhưng không rõ nhóm, và được phép xét
    chung mọi nhóm."""
    return bool(
        cond.value_by
        and cond.decide_without_group
        and value is not None
        and value.found
        and value.value is not None
        and not value.group
    )


def _per_group(
    cond: RuleCondition, value: ExtractedValue, unit_names: dict[str, str], groups: GroupNames
) -> list[tuple[str, RuleResult]]:
    """Kết quả so với ngưỡng của từng nhóm. Nhóm không có ngưỡng (null) là không có rủi ro."""
    assert cond.value_by
    return [
        (group, _compare(cond, value, threshold, unit_names))
        if threshold is not None
        else (
            group,
            RuleResult("ok", f"nhóm {_member(cond.value_by, group, groups)} không có ngưỡng"),
        )
        for group, threshold in (cond.values or {}).items()
    ]


def _across_groups(
    value_by: str,
    value: ExtractedValue,
    per_group: Sequence[tuple[str, RuleResult]],
    groups: GroupNames,
) -> RuleResult:
    """Kết luận khi không rõ nhóm: chỉ khi mọi nhóm cho cùng một kết luận."""
    dimension = _dimension(value_by, groups)
    named = [(_member(value_by, g, groups), r) for g, r in per_group]
    outcomes = {r.outcome for _, r in named}
    if outcomes == {"ok"}:
        details = "; ".join(f"{g}: {r.explanation}" for g, r in named)
        return RuleResult("ok", f"Đạt với mọi {dimension} ({details})", value.quote)
    if outcomes == {"finding"}:
        details = "; ".join(f"{g}: {r.explanation}" for g, r in named)
        return RuleResult("finding", f"Vi phạm với mọi {dimension} ({details})", value.quote)
    by_outcome = {
        name: [g for g, r in named if r.outcome == outcome]
        for outcome, name in (("finding", "vi phạm"), ("ok", "đạt"), ("needs_review", "chưa rõ"))
    }
    depends = "; ".join(f"{name} nếu là {', '.join(gs)}" for name, gs in by_outcome.items() if gs)
    return RuleResult(
        "needs_review",
        f"Chưa xác định được {dimension} để chọn ngưỡng{_aside(value.note)}; kết luận tùy nhóm:"
        f" {depends}",
        value.quote,
    )


def _compare(
    cond: RuleCondition, value: ExtractedValue, threshold: float, unit_names: dict[str, str]
) -> RuleResult:
    """So một con số (đã có) với một ngưỡng, kể cả quy đổi đơn vị."""
    assert value.value is not None
    label = unit_names.get(cond.unit, cond.unit)
    got = unit_names.get(value.unit or "", value.unit or "không rõ đơn vị")
    amount, approx = value.value, False
    if value.unit != cond.unit:
        key = (value.unit or "", cond.unit)
        if key in _EXACT:
            amount = value.value * _EXACT[key]
        elif key in _APPROX:
            amount, approx = value.value * _APPROX[key], True
        elif key in _BOUND:
            return _compare_bound(cond, value.value, threshold, _BOUND[key], got, label, value)
        else:
            return RuleResult(
                "needs_review",
                f"Hợp đồng ghi {_fmt(value.value)} {got}, không quy đổi chắc chắn sang {label} "
                f"để so với ngưỡng {_fmt(threshold)} {label}",
                value.quote,
            )

    shown = f"{_fmt(amount)} {label}" + (
        f" (quy đổi gần đúng từ {_fmt(value.value)})" if approx else ""
    )
    if approx and abs(amount - threshold) <= _TOLERANCE * threshold:
        return RuleResult(
            "needs_review", f"{shown} — quá sát ngưỡng {_fmt(threshold)} {label}", value.quote
        )
    if _OPS[cond.op](amount, threshold):
        return RuleResult(
            "finding", f"{shown} {cond.op} ngưỡng {_fmt(threshold)} {label}", value.quote
        )
    return _within(cond, f"{shown}, trong ngưỡng {_fmt(threshold)} {label}", value.quote)


def _within(cond: RuleCondition, explanation: str, quote: str) -> RuleResult:
    """Giá trị chưa vượt ngưỡng: đạt — trừ khi ngưỡng chỉ là cận của mức luật thật."""
    if cond.review_if_within:
        return RuleResult("needs_review", f"{explanation}, nhưng {cond.review_if_within}", quote)
    return RuleResult("ok", explanation, quote)


def _compare_bound(
    cond: RuleCondition,
    amount: float,
    threshold: float,
    bound: str,
    got: str,
    label: str,
    value: ExtractedValue,
) -> RuleResult:
    """Chỉ biết giá trị thật không vượt (upper) hoặc không dưới (lower) `amount`."""
    risky = _OPS[cond.op](amount, threshold)
    grows = cond.op in (">", ">=")  # rủi ro khi giá trị lớn
    certain = cond.op != "==" and (
        (bound == "upper" and (risky != grows)) or (bound == "lower" and (risky == grows))
    )
    limit = "tối đa" if bound == "upper" else "tối thiểu"
    shown = f"{_fmt(amount)} {got} (tức {limit} {_fmt(amount)} {label})"
    if not certain:
        return RuleResult(
            "needs_review",
            f"Hợp đồng ghi {_fmt(amount)} {got}, không quy đổi chắc chắn sang {label} "
            f"để so với ngưỡng {_fmt(threshold)} {label}",
            value.quote,
        )
    if risky:
        return RuleResult(
            "finding", f"{shown} {cond.op} ngưỡng {_fmt(threshold)} {label}", value.quote
        )
    return _within(cond, f"{shown}, trong ngưỡng {_fmt(threshold)} {label}", value.quote)
