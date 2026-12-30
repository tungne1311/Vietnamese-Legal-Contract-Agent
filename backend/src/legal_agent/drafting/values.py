"""Đọc thông tin người soạn nhập (hoặc LLM chép từ mô tả) theo kiểu của nó và viết lại theo cách
viết của hợp đồng mẫu: "1,2 tỷ" → "1.200.000.000" + "Một tỷ hai trăm triệu"; "15/1/2027" →
"15/01/2027"; "7 ngày" → "07". Không LLM; không đọc ra thì báo lỗi, không đoán."""

import re
from dataclasses import dataclass, field
from datetime import date

from legal_agent.knowledge.models import DraftField

BLANK = "[●]"
TEXT_CHARS = 200
MAX_MONEY = 10**15  # 1 triệu tỷ đồng: lớn hơn thì là gõ nhầm

_HONORIFIC_RE = re.compile(r"^(?:ông\s*/\s*bà|ông|bà|anh|chị)\s+", re.IGNORECASE)


class ValueProblem(ValueError):
    """Giá trị không đọc được theo kiểu của thông tin — lời báo cho người soạn."""


@dataclass(frozen=True)
class Value:
    """Một thông tin đã đọc. `text`: chữ điền vào hợp đồng; `parts`: {mã.phần} (chu, ngay, thang,
    nam, ten). Lựa chọn: `text` là `text` của lựa chọn (có thể còn {mã} khác), `choice` là mã."""

    key: str
    text: str
    parts: dict[str, str] = field(default_factory=dict)
    choice: str | None = None


# --- Số bằng chữ ------------------------------------------------------------------------------

_DIGITS = ("không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín")
_GROUPS = ("", "nghìn", "triệu")


def _three(n: int, full: bool) -> list[str]:
    """Đọc một nhóm 3 chữ số. full: nhóm không đứng đầu → đọc cả "không trăm", "linh"."""
    hundreds, tens, units = n // 100, n // 10 % 10, n % 10
    words = []
    if hundreds or full:
        words += [_DIGITS[hundreds], "trăm"]
    if tens == 0:
        if units and (hundreds or full):
            words.append("linh")
    elif tens == 1:
        words.append("mười")
    else:
        words += [_DIGITS[tens], "mươi"]
    if units:
        if units == 1 and tens >= 2:
            words.append("mốt")
        elif units == 4 and tens >= 2:
            words.append("tư")
        elif units == 5 and tens >= 1:
            words.append("lăm")
        else:
            words.append(_DIGITS[units])
    return words


def _words(n: int, full: bool) -> list[str]:
    if n >= 10**9:
        head, rest = divmod(n, 10**9)
        return [*_words(head, full), "tỷ", *(_words(rest, True) if rest else [])]
    words: list[str] = []
    groups = [n // 10**6 % 1000, n // 1000 % 1000, n % 1000]
    for i, group in enumerate(groups):
        if not group:
            continue
        words += _three(group, full or bool(words))
        if _GROUPS[2 - i]:
            words.append(_GROUPS[2 - i])
    return words


def number_words(n: int) -> str:
    """1200000000 → "Một tỷ hai trăm triệu"; 105 → "Một trăm linh năm"."""
    if n < 0:
        raise ValueError(n)
    text = " ".join(_words(n, False)) if n else "không"
    return text[0].upper() + text[1:]


# --- Đọc từng kiểu ----------------------------------------------------------------------------

_UNITS = {"tỷ": 10**9, "tỉ": 10**9, "triệu": 10**6, "tr": 10**6, "nghìn": 10**3, "ngàn": 10**3}
_UNIT_RE = "|".join(sorted(map(re.escape, [*_UNITS, "k"]), key=len, reverse=True))
_GROUPED_RE = re.compile(r"\d{1,3}(?:[.,\s]\d{3})+|\d+")
_PART_RE = re.compile(rf"(\d+(?:[.,]\d+)*)\s*({_UNIT_RE})(?![^\W\d_])")
_CURRENCY_RE = re.compile(
    r"\s*(?:(?:/|mỗi|một)\s*tháng|việt nam đồng|đồng|vnđ|vnd|đ)\.?\s*$", re.IGNORECASE
)


def _squash(raw: str) -> str:
    return " ".join(raw.split())


def _decimal(digits: str) -> float:
    """ "1,2" / "1.2" → 1.2; "1.200" (nhóm 3 chữ số) → 1200."""
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", digits):
        return float(re.sub(r"[.,]", "", digits))
    if digits.count(",") + digits.count(".") > 1:
        raise ValueProblem(f"không đọc được số “{digits}”")
    return float(digits.replace(",", "."))


def parse_money(raw: str) -> int:
    """Số đồng từ "600.000.000", "600 triệu", "1,2 tỷ", "1 tỷ 200 triệu", "1 tỷ 2", "730k"."""
    text = _squash(raw).lower()
    while True:
        stripped = _CURRENCY_RE.sub("", text)
        if stripped == text:
            break
        text = stripped
    if not text:
        raise ValueProblem("chưa có số tiền")
    if _GROUPED_RE.fullmatch(text):
        return int(re.sub(r"[.,\s]", "", text))
    total, pos, last_unit = 0.0, 0, 0
    for match in _PART_RE.finditer(text):
        if text[pos : match.start()].strip():
            raise ValueProblem(f"không đọc được số tiền “{raw.strip()}”")
        unit = 1000 if match.group(2) == "k" else _UNITS[match.group(2)]
        if last_unit and unit >= last_unit:
            raise ValueProblem(f"không đọc được số tiền “{raw.strip()}”")
        total += _decimal(match.group(1)) * unit
        pos, last_unit = match.end(), unit
    tail = text[pos:].strip()
    if not last_unit:
        raise ValueProblem(f"không đọc được số tiền “{raw.strip()}”")
    if tail:
        # "1 tỷ 2" = 1,2 tỷ; "5 triệu 5" = 5,5 triệu
        if not tail.isdigit() or len(tail) > 3:
            raise ValueProblem(f"không đọc được số tiền “{raw.strip()}”")
        total += int(tail) * last_unit / 10 ** len(tail)
    if abs(total - round(total)) > 1e-6:
        raise ValueProblem(f"số tiền “{raw.strip()}” lẻ dưới 01 đồng")
    return round(total)


def money_text(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")


def _number(raw: str, unit_words: tuple[str, ...] = ()) -> str:
    text = _squash(raw).lower()
    for word in unit_words:
        text = re.sub(rf"\s*{re.escape(word)}$", "", text)
    return text


def parse_percent(raw: str) -> float:
    text = _number(raw, ("phần trăm", "%"))
    if not re.fullmatch(r"\d{1,3}(?:[.,]\d{1,2})?", text):
        raise ValueProblem(f"không đọc được tỷ lệ “{raw.strip()}”")
    return float(text.replace(",", "."))


def percent_text(value: float) -> str:
    return f"{value:g}".replace(".", ",")


def parse_count(raw: str, unit: str | None) -> int:
    text = _number(raw, (unit,) if unit else ())
    if not re.fullmatch(r"\d{1,5}", text):
        raise ValueProblem(f"không đọc được số “{raw.strip()}”")
    return int(text)


def count_text(value: int) -> str:
    """Hợp đồng của X viết số nhỏ hơn 10 có số 0 ở trước: "07 ngày", "02 năm"."""
    return f"{value:02d}"


_DATE_RES = (
    re.compile(r"(?P<d>\d{1,2})\s*[/.-]\s*(?P<m>\d{1,2})\s*[/.-]\s*(?P<y>\d{4})"),
    re.compile(r"(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})"),
    re.compile(r"(?:ngày\s+)?(?P<d>\d{1,2})\s+tháng\s+(?P<m>\d{1,2})\s+năm\s+(?P<y>\d{4})"),
)


def parse_date(raw: str) -> date:
    text = _squash(raw).lower().rstrip(".")
    for pattern in _DATE_RES:
        match = pattern.fullmatch(text)
        if match:
            try:
                return date(int(match["y"]), int(match["m"]), int(match["d"]))
            except ValueError:
                break
    raise ValueProblem(f"không đọc được ngày “{raw.strip()}” (viết như 15/01/2027)")


def parse_year(raw: str) -> int:
    text = _number(raw)
    text = re.sub(r"^năm\s+", "", text)
    if not re.fullmatch(r"\d{4}", text) or not 1900 <= int(text) <= 2100:
        raise ValueProblem(f"không đọc được năm “{raw.strip()}”")
    return int(text)


def _plain(raw: str) -> str:
    return re.sub(r"[^\w]+", " ", raw.lower()).strip()


def parse_text(raw: str) -> str:
    text = _squash(raw).strip(" ,;")
    if not text:
        raise ValueProblem("chưa có nội dung")
    if len(text) > TEXT_CHARS:
        raise ValueProblem(f"dài quá {TEXT_CHARS} ký tự")
    if any(c in text for c in "[]{}●"):
        raise ValueProblem("không dùng các ký tự [ ] { } ●")
    return text


def _check_range(spec: DraftField, number: float, shown: str) -> None:
    if spec.min is not None and number < spec.min:
        raise ValueProblem(f"{shown} nhỏ hơn mức tối thiểu {spec.min:g}")
    if spec.max is not None and number > spec.max:
        raise ValueProblem(f"{shown} lớn hơn mức tối đa {spec.max:g}")


def parse_value(spec: DraftField, raw: str) -> Value:
    """Đọc một giá trị theo kiểu của thông tin `spec`. Lỗi → ValueProblem (lời báo tiếng Việt)."""
    if not raw or not raw.strip():
        raise ValueProblem("chưa có nội dung")
    if spec.kind == "money":
        amount = parse_money(raw)
        if amount > MAX_MONEY:
            raise ValueProblem("số tiền lớn bất thường")
        _check_range(spec, amount, money_text(amount))
        words = number_words(amount)
        return Value(spec.key, money_text(amount), {"chu": words})
    if spec.kind == "percent":
        percent = parse_percent(raw)
        _check_range(spec, percent, f"{percent_text(percent)}%")
        return Value(spec.key, percent_text(percent))
    if spec.kind == "count":
        count = parse_count(raw, spec.unit)
        _check_range(spec, count, str(count))
        return Value(spec.key, count_text(count))
    if spec.kind == "year":
        year = parse_year(raw)
        _check_range(spec, year, str(year))
        return Value(spec.key, str(year))
    if spec.kind == "date":
        day = parse_date(raw)
        parts = {"ngay": f"{day.day:02d}", "thang": f"{day.month:02d}", "nam": str(day.year)}
        return Value(spec.key, f"{day:%d/%m/%Y}", parts)
    if spec.kind == "choice":
        wanted = _plain(raw)
        for option in spec.options:
            if wanted in (_plain(option.value), _plain(option.label)):
                return Value(spec.key, option.text, choice=option.value)
        labels = ", ".join(o.label for o in spec.options)
        raise ValueProblem(f"chọn một trong: {labels}")
    text = parse_text(raw)
    return Value(spec.key, text, {"ten": _HONORIFIC_RE.sub("", text)})


# --- Ghép vào câu chữ của mẫu -----------------------------------------------------------------

TOKEN_RE = re.compile(r"\{([a-z][a-z0-9_]*)(?:\.([a-z]+))?\}")
PARTS: dict[str, tuple[str, ...]] = {
    "money": ("chu",),
    "date": ("ngay", "thang", "nam"),
    "text": ("ten",),
}


def tokens(text: str) -> list[tuple[str, str | None]]:
    """Các {mã} / {mã.phần} trong một câu của phiếu."""
    return [(m.group(1), m.group(2)) for m in TOKEN_RE.finditer(text)]


def render(text: str, values: dict[str, Value]) -> str:
    """Thay {mã} bằng giá trị; thông tin chưa có → [●]. Lựa chọn: chữ của lựa chọn được ghép tiếp
    (dẫn được thông tin khác, vd "xác định thời hạn {thoi_han_thang} tháng")."""

    def fill(match: re.Match[str]) -> str:
        value = values.get(match.group(1))
        if value is None:
            return BLANK
        if match.group(2):
            return value.parts.get(match.group(2), BLANK)
        if value.choice is not None:
            return TOKEN_RE.sub(fill, value.text)
        return value.text

    return TOKEN_RE.sub(fill, text)
