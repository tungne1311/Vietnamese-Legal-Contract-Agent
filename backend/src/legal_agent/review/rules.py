"""Item kiểu `rule`: LLM chỉ TRÍCH giá trị (kèm đơn vị, nhóm), còn so với ngưỡng là việc của Python.

LLM hay sai khi so số và đổi đơn vị; code thì không, và kiểm tra lại được. Nguyên tắc: không chắc
thì trả `needs_review`, không tự kết luận —
- không xác định được nhóm của ngưỡng (vùng lương, vị trí công việc…);
- đơn vị không quy đổi được (ngày theo lịch ↔ ngày làm việc), hoặc đơn vị lạ;
- quy đổi GẦN ĐÚNG (tháng ↔ ngày) mà giá trị nằm sát ngưỡng;
- hợp đồng có nhắc tới đại lượng nhưng không ra được con số (vd mẫu số khác câu hỏi).
"""

import operator
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

from legal_agent.knowledge.models import ChecklistItem, RuleCondition


class ExtractedValue(BaseModel):
    """Một giá trị LLM trích từ hợp đồng — CHƯA so sánh. Cũng là schema LLM trả về."""

    item: str = Field(description="Mã item checklist, vd CH-13")
    extract: str = Field(description="Tên đại lượng cần trích, đúng như trong câu hỏi")
    quote: str = Field(description="Nguyên văn câu chứa giá trị; rỗng nếu không có")
    found: bool = Field(description="Hợp đồng có nói tới đại lượng này không")
    value: float | None = Field(description="Con số đúng như hợp đồng ghi; null nếu không ra số")
    unit: str | None = Field(description="Mã đơn vị đúng như hợp đồng ghi, hoặc 'khac'")
    group: str | None = Field(description="Nhóm áp dụng ngưỡng (nếu câu hỏi có); null nếu không rõ")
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
_EXACT = {("nam", "thang"): 12.0, ("thang", "nam"): 1 / 12}
# Quy đổi gần đúng (1 tháng ≈ 30 ngày): sát ngưỡng trong khoảng ±_TOLERANCE → needs_review
_APPROX = {("thang", "ngay"): 30.0, ("nam", "ngay"): 365.0, ("ngay", "thang"): 1 / 30}
_TOLERANCE = 0.05


@dataclass(frozen=True)
class RuleResult:
    outcome: Outcome
    explanation: str
    quote: str = ""


def evaluate_item(
    item: ChecklistItem, values: Sequence[ExtractedValue], unit_names: dict[str, str]
) -> RuleResult:
    """Ghép kết quả các điều kiện của một item: có điều kiện vi phạm → finding; còn không, có
    điều kiện chưa kết luận được → needs_review; còn lại → ok."""
    by_extract = {v.extract: v for v in values if v.item == item.id}
    results = [evaluate(c, by_extract.get(c.extract), unit_names) for c in item.rules]
    results = [r for r in results if r is not None]
    for outcome in ("finding", "needs_review"):
        hits = [r for r in results if r.outcome == outcome]
        if hits:
            return RuleResult(
                outcome, "; ".join(r.explanation for r in hits), next(r.quote for r in hits)
            )
    groups = {v.group for v in by_extract.values() if v.found and v.group}
    known = {g for c in item.rules for g in (c.values or {})}
    if groups - known and any(c.value_by for c in item.rules):
        return RuleResult(
            "needs_review",
            f"Nhóm {', '.join(sorted(groups - known))} không có trong bảng ngưỡng",
            next(v.quote for v in by_extract.values() if v.group in groups - known),
        )
    return RuleResult("ok", "; ".join(r.explanation for r in results))


def evaluate(
    cond: RuleCondition, value: ExtractedValue | None, unit_names: dict[str, str]
) -> RuleResult | None:
    """Một điều kiện. None = điều kiện không áp dụng (hợp đồng không nói tới, hoặc khác nhóm)."""
    if value is None or not value.found:
        return None
    label = unit_names.get(cond.unit, cond.unit)

    threshold = cond.value
    if cond.value_by:
        if not value.group:
            return RuleResult(
                "needs_review",
                f"Chưa xác định được {cond.value_by} để chọn ngưỡng ({value.note})".strip(),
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

    amount, approx = value.value, False
    if value.unit != cond.unit:
        key = (value.unit or "", cond.unit)
        if key in _EXACT:
            amount = value.value * _EXACT[key]
        elif key in _APPROX:
            amount, approx = value.value * _APPROX[key], True
        else:
            got = unit_names.get(value.unit or "", value.unit or "không rõ đơn vị")
            return RuleResult(
                "needs_review",
                f"Hợp đồng ghi {value.value:g} {got}, không quy đổi chắc chắn sang {label} "
                f"để so với ngưỡng {threshold:g} {label}",
                value.quote,
            )

    shown = f"{amount:g} {label}" + (f" (quy đổi gần đúng từ {value.value:g})" if approx else "")
    if approx and abs(amount - threshold) <= _TOLERANCE * threshold:
        return RuleResult(
            "needs_review", f"{shown} — quá sát ngưỡng {threshold:g} {label}", value.quote
        )
    if _OPS[cond.op](amount, threshold):
        return RuleResult("finding", f"{shown} {cond.op} ngưỡng {threshold:g} {label}", value.quote)
    return RuleResult("ok", f"{shown}, trong ngưỡng {threshold:g} {label}", value.quote)
