"""Quy ước văn phong (việc 6.3) — docs/style.md.

Đoạn sửa đề xuất phải viết theo đúng câu chữ và cách gọi các bên của hợp đồng đang xét (FR-45).
Hai nguồn quy ước, đều không cần LLM:

- Hợp đồng đang xét: code đọc cách gọi các bên ("Bên A", "Công ty", "Người lao động"), cách đánh
  số khoản ("9.2.", "2.", "(2)") và đơn vị tiền ("VNĐ", "đồng") từ chính hợp đồng (read_style).
- Quy ước của X (data/knowledge/style.yaml — bộ nhớ tổ chức): dùng khi hợp đồng không có quy ước
  riêng (vd không đánh số khoản), và cho dự thảo X tự soạn. `legal-agent knowledge validate` kiểm
  quy ước này còn khớp với hợp đồng mẫu của X (template_problems).

Dùng ở bước đề xuất sửa (review/agent.py):
1. describe: dặn LLM quy ước của hợp đồng (cách gọi các bên, đánh số, đơn vị tiền).
2. rename_parties: điều khoản mẫu / điều khoản ưa dùng của X được đổi cách gọi các bên theo hợp
   đồng đang xét TRƯỚC khi đưa cho LLM — mẫu đặt X là Bên A, hợp đồng đặt X là Bên B thì "Bên A"
   của mẫu thành "Bên B", để nghĩa vụ không bị chuyển nhầm sang bên kia.
3. foreign_names: đoạn sửa gọi một bên bằng tên hợp đồng không hề dùng ("Bên cho thuê" trong hợp
   đồng mua bán, "Bên A" trong hợp đồng gọi các bên là "Công ty" / "Người lao động") bị loại.
4. layout_insert: điều khoản chèn thêm viết liền một dòng ("Điều 9A. Phạt vi phạm 9A.1. … 9A.2. …")
   được tách thành tên Điều và từng khoản, đánh số khoản theo hợp đồng (không có thì theo X).
"""

import re
import tempfile
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.knowledge.models import NumberStyle, XStyle

if TYPE_CHECKING:
    from legal_agent.contracts.models import ContractDoc

# Tỷ lệ khoản phải cùng một cách đánh số thì mới coi là quy ước của hợp đồng
NUMBERING_SHARE = 0.6
TITLE_CHARS = 80  # tên Điều dài hơn ngần này thì không phải tên Điều
CONVENTIONS_HEADING = (
    "# QUY ƯỚC CỦA HỢP ĐỒNG NÀY (code đọc từ chính hợp đồng — đoạn sửa viết theo đúng)"
)

# --- Cách gọi các bên ------------------------------------------------------------------------

_QUOTES = "“”\"'‘’"
# "(sau đây gọi là “Bên A”)", "(gọi tắt là Bên B)"
_ALIAS_RE = re.compile(
    rf"gọi\s+(?:tắt\s+)?là\s*[{_QUOTES}]?([^{_QUOTES}():;,]+?)[{_QUOTES}]?\s*[):;,]",
    re.IGNORECASE,
)
_QUOTED_RE = re.compile(rf"\(\s*[{_QUOTES}]([^{_QUOTES}()]+)[{_QUOTES}]\s*\)")  # (“Bên A”)
_LETTER_RE = re.compile(r"(?<!\w)bên\s+[a-c](?!\w)", re.IGNORECASE)  # BÊN A
_PAREN_RE = re.compile(r"\(([^()]+)\)")  # "BÊN A (BÊN BÁN)"
_HEAD_RE = re.compile(r"^[^(:–—/-]+")  # "BÊN MUA" trong "BÊN MUA:"
# Cách gọi chung chung — tên riêng của doanh nghiệp không bao giờ được coi là cách gọi một bên
_GENERIC_NAMES = {
    "công ty",
    "người lao động",
    "người sử dụng lao động",
    "khách hàng",
    "nhà cung cấp",
    "nhà thầu",
    "chủ đầu tư",
    "cộng tác viên",
    "đại lý",
    "người mua",
    "người bán",
}
# Tên vai trò hay gặp sau "Bên" — để nhận ra đoạn sửa gọi một bên bằng tên hợp đồng không dùng.
# Không gồm "Công ty", "Người lao động": hai từ đó thường xuất hiện với nghĩa chung.
_ROLE_WORDS = (
    "cho thuê",
    "thuê",
    "mua",
    "bán",
    "giao",
    "nhận đặt hàng",
    "đặt hàng",
    "nhận",
    "cho vay",
    "vay",
    "tư vấn",
    "cung cấp dịch vụ",
    "cung cấp",
    "cung ứng dịch vụ",
    "cung ứng",
    "sử dụng lao động",
    "sử dụng dịch vụ",
    "sử dụng",
    "lao động",
    "bảo lãnh",
    "đại lý",
    "vận chuyển",
    "đặt gia công",
    "gia công",
)
_ROLES = "|".join(re.escape(w) for w in sorted(_ROLE_WORDS, key=len, reverse=True))
_PARTY_TERM_RE = re.compile(rf"(?<!\w)(?:Bên|BÊN)\s+(?:[A-C]|(?i:{_ROLES}))(?!\w)")
_PARTY_LETTER_RE = re.compile(r"(?<!\w)(Bên|BÊN|bên)\s+([AB])(?!\w)")

# --- Đánh số khoản, đơn vị tiền ---------------------------------------------------------------

_MARKER_STYLES: tuple[tuple[NumberStyle, re.Pattern[str]], ...] = (
    ("dieu_khoan", re.compile(r"\d{1,2}[A-Za-zđ]?\.\d{1,2}\.?")),  # "9.2."
    ("khoan", re.compile(r"\d{1,2}[.)]")),  # "2."
    ("ngoac", re.compile(r"\(\d{1,2}\)")),  # "(2)"
)
_IN_WORDS_RE = re.compile(r"\(\s*bằng chữ[^)]*\)", re.IGNORECASE)
_MONEY_RE = re.compile(r"(?:\d|\]|…)\s*(VNĐ|VND|đồng)(?!\w)")

# --- Điều khoản chèn thêm --------------------------------------------------------------------

# "Điều 9A. Phạt vi phạm", "ĐIỀU 21:", "Điều [●]." — số Điều có thể là ô để trống
_INSERT_HEAD_RE = re.compile(
    r"^\s*(Điều|ĐIỀU)\s+(\d{1,3}[A-Za-zđĐ]?|\[[^\]\n]{0,5}\])(?!\w)\s*[.:\-–—]?\s*"
)
# Số đứng sau những từ này là chỗ dẫn chiếu ("theo khoản 18.2"), không phải đầu một khoản
_REFERENCE_RE = re.compile(r"(?:Điều|khoản|điểm|mục|Phụ lục|số|tại|theo)\s*$", re.IGNORECASE)
_BARE_MARKER_RE = re.compile(r"(?:(?<=\s)|^)(?P<k>\d{1,2})[.)](?=\s)")
_PAREN_MARKER_RE = re.compile(r"(?:(?<=\s)|^)\((?P<k>\d{1,2})\)(?=\s)")
# Cách đánh điểm trong khoản: "(a) …" hoặc "a) …"
_POINTS_RE = {
    "(a)": re.compile(r"(?:(?<=\s)|^)\([a-zđ]\)\s", re.MULTILINE),
    "a)": re.compile(r"(?:(?<=\s)|^)[a-zđ]\)\s", re.MULTILINE),
}


@dataclass(frozen=True)
class PartyName:
    role: str  # "A" | "B"
    name: str  # cách hợp đồng gọi bên này trong thân hợp đồng: "Bên A", "Công ty"
    is_x: bool


@dataclass(frozen=True)
class ContractStyle:
    """Quy ước code đọc được từ một hợp đồng. Trường None / rỗng: không đọc ra."""

    parties: tuple[PartyName, ...] = ()
    numbering: NumberStyle | None = None
    currency: str | None = None
    # toàn văn hợp đồng (chữ thường, khoảng trắng gộp) — để biết một cách gọi có trong hợp đồng
    text: str = ""

    def name(self, role: str) -> str | None:
        return next((p.name for p in self.parties if p.role == role), None)

    @property
    def x_known(self) -> bool:
        """Biết X là bên nào và hai bên được gọi là gì."""
        return len(self.parties) == 2 and sum(p.is_x for p in self.parties) == 1

    @property
    def x_name(self) -> str | None:
        return next((p.name for p in self.parties if p.is_x), None) if self.x_known else None

    @property
    def other_name(self) -> str | None:
        return next((p.name for p in self.parties if not p.is_x), None) if self.x_known else None

    @property
    def x_role(self) -> str | None:
        return next((p.role for p in self.parties if p.is_x), None) if self.x_known else None


NO_STYLE = ContractStyle()


def _squash(text: str) -> str:
    return " ".join(text.split())


def _tidy(name: str) -> str:
    """ "BÊN A" → "Bên A", "NGƯỜI LAO ĐỘNG" → "Người lao động"; chữ thường giữ nguyên."""
    name = _squash(name).strip(" .,:;")
    if name and name.upper() == name:
        words = name.lower().split()
        name = " ".join(
            [words[0].capitalize(), *(w.upper() if len(w) == 1 else w for w in words[1:])]
        )
    return name


def _generic(name: str) -> bool:
    """Cách gọi chung chung ("Bên A", "Bên mua", "Công ty"), không phải tên riêng."""
    words = name.split()
    if not words:
        return False
    if words[0] == "Bên":
        rest = words[1:]
        return 1 <= len(rest) <= 4 and all(
            (len(w) == 1 and w in "ABC") or w == w.lower() for w in rest
        )
    return name.casefold() in _GENERIC_NAMES


def _candidates(label: str, role: str) -> list[str]:
    found = [m.group(1) for m in _ALIAS_RE.finditer(label)]
    found += [m.group(1) for m in _QUOTED_RE.finditer(label)]
    found += [m.group() for m in _LETTER_RE.finditer(label)]
    found += [m.group(1) for m in _PAREN_RE.finditer(label)]
    if head := _HEAD_RE.match(label):
        found.append(head.group())
    names = []
    for raw in found:
        name = _tidy(raw)
        if _generic(name) and name not in names:
            names.append(name)
    return names or [f"Bên {role}"]


def _used(name: str, text: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def _body(contract: ParsedContract) -> str:
    """Thân hợp đồng — nơi các bên được gọi bằng tên đã quy ước."""
    lines = [contract.lead_in or ""]
    for article in contract.articles:
        lines += article.lines
    for appendix in contract.appendices:
        lines += appendix.lines
    return "\n".join(lines)


def _full_text(contract: ParsedContract) -> str:
    lines = [contract.title or "", *contract.preamble, contract.intro or ""]
    for party in contract.parties:
        lines += [party.label, party.name, *(f"{k}: {v}" for k, v in party.details)]
    lines += [_body(contract), *contract.signature]
    for article in contract.articles:
        lines.append(article.title)
    for appendix in contract.appendices:
        lines += [appendix.title, *(" ".join(r) for t in appendix.tables for r in t)]
    return _squash("\n".join(lines)).casefold()


def _numbering(contract: ParsedContract) -> NumberStyle | None:
    counts: Counter[NumberStyle] = Counter()
    for article in contract.articles:
        for clause in article.clauses:
            if clause.marker:
                for style, pattern in _MARKER_STYLES:
                    if pattern.fullmatch(clause.marker):
                        counts[style] += 1
                        break
    if not counts:
        return None
    style, count = counts.most_common(1)[0]
    return style if count >= 2 and count >= NUMBERING_SHARE * sum(counts.values()) else None


def _currency(text: str) -> str | None:
    counts = Counter(m.group(1) for m in _MONEY_RE.finditer(_IN_WORDS_RE.sub(" ", text)))
    return counts.most_common(1)[0][0] if counts else None


def read_style(contract: ParsedContract) -> ContractStyle:
    """Quy ước của một hợp đồng: cách gọi các bên, cách đánh số khoản, đơn vị tiền."""
    body = _body(contract)
    parties = []
    for party in contract.parties:
        names = _candidates(party.label, party.role)
        name = next((n for n in names if _used(n, body)), names[0])
        parties.append(PartyName(party.role, name, party.is_x))
    if len(parties) != 2 or parties[0].name.casefold() == parties[1].name.casefold():
        parties = []  # không phân biệt được hai bên → không dùng cách gọi đọc được
    tables = " ".join(" ".join(r) for a in contract.appendices for t in a.tables for r in t)
    return ContractStyle(
        parties=tuple(parties),
        numbering=_numbering(contract),
        currency=_currency(f"{body}\n{tables}"),
        text=_full_text(contract),
    )


# --- Dặn LLM -----------------------------------------------------------------------------------


def marker(numbering: NumberStyle, article: str, k: int) -> str:
    """Số khoản thứ k của Điều `article` theo một cách đánh số."""
    if numbering == "dieu_khoan":
        return f"{article}.{k}."
    if numbering == "khoan":
        return f"{k}."
    return f"({k})"


def _examples(numbering: NumberStyle) -> str:
    how = {
        "dieu_khoan": "số Điều, dấu chấm, số khoản",
        "khoan": "chỉ số khoản, không kèm số Điều",
        "ngoac": "số khoản trong ngoặc đơn",
    }[numbering]
    return f'"{marker(numbering, "9", 1)}", "{marker(numbering, "9", 2)}" ({how})'


def describe(style: ContractStyle, x_style: XStyle | None = None) -> str:
    """Khối "quy ước của hợp đồng này" cho câu hỏi đề xuất sửa; "" nếu không đọc ra gì hoặc không
    có hợp đồng để đọc (NO_STYLE)."""
    if style == NO_STYLE:
        return ""
    lines = []
    if style.x_known:
        lines.append(
            f'- Cách gọi các bên: X là "{style.x_name}", bên kia là "{style.other_name}". Chỉ '
            "gọi các bên bằng hai tên này."
        )
    elif style.parties:
        a, b = (p.name for p in style.parties)
        lines.append(f'- Cách gọi các bên: "{a}" và "{b}". Chỉ gọi các bên bằng hai tên này.')
    if style.numbering:
        lines.append(f"- Đánh số khoản: {_examples(style.numbering)}.")
    elif x_style is not None:
        lines.append(
            "- Hợp đồng không đánh số khoản theo một cách thống nhất: điều khoản chèn thêm đánh "
            f"số theo quy ước của X — {_examples(x_style.numbering)}."
        )
    if style.currency:
        lines.append(f'- Số tiền viết kèm đơn vị "{style.currency}" như hợp đồng.')
    if not lines:
        return ""
    return "\n".join([CONVENTIONS_HEADING, *lines])


# --- Điều khoản mẫu: đổi cách gọi các bên ------------------------------------------------------


def rename_parties(text: str, source_x: str, style: ContractStyle) -> str:
    """Đổi "Bên A" / "Bên B" của điều khoản mẫu (X là Bên `source_x`) thành cách gọi của hợp đồng
    đang xét. Không biết X là bên nào trong hợp đồng → giữ nguyên."""
    if not style.x_known or source_x not in ("A", "B"):
        return text
    target = {
        source_x: style.x_name or "",
        ("B" if source_x == "A" else "A"): style.other_name or "",
    }

    def swap(match: re.Match[str]) -> str:
        word, name = match.group(1), target[match.group(2)]
        if word == "BÊN":
            return name.upper()
        if name.startswith("Bên "):
            return word + name[3:]  # giữ "bên" viết thường giữa câu
        return name

    return _PARTY_LETTER_RE.sub(swap, text)


# --- Kiểm đoạn sửa ---------------------------------------------------------------------------


def foreign_names(after: str, style: ContractStyle) -> list[str]:
    """Cách gọi một bên ("Bên C", "Bên cho thuê") có trong đoạn sửa nhưng hợp đồng không hề dùng."""
    if not style.text:
        return []
    found = []
    for match in _PARTY_TERM_RE.finditer(after):
        term = _squash(match.group())
        if term.casefold() not in style.text and term not in found:
            found.append(term)
    return found


# --- Điều khoản chèn thêm: tách dòng, đánh số khoản -----------------------------------------


def _sequence(matches: Iterable[re.Match[str]], text: str) -> list[re.Match[str]]:
    """Các số khoản liên tiếp từ 1, bỏ chỗ dẫn chiếu ("theo khoản 18.2")."""
    found, want = [], 1
    for match in matches:
        if _REFERENCE_RE.search(text[: match.start()]):
            continue
        if int(match.group("k")) == want:
            found.append(match)
            want += 1
    return found


def _markers(rest: str, own: str) -> tuple[list[re.Match[str]], bool]:
    """(các số khoản trong đoạn, có phải kiểu "{own}.k." không)."""
    own_re = re.compile(rf"(?:(?<=\s)|^){re.escape(own)}\.(?P<k>\d{{1,2}})\.?(?=\s)", re.IGNORECASE)
    if found := _sequence(own_re.finditer(rest), rest):
        return found, True
    for pattern in (_BARE_MARKER_RE, _PAREN_MARKER_RE):
        found = _sequence(pattern.finditer(rest), rest)
        if len(found) >= 2:
            return found, False
    return [], False


def _lines(text: str) -> list[str]:
    return [_squash(line) for line in text.split("\n") if line.strip()]


def _split_title(head: str) -> tuple[str, list[str]]:
    """Phần trước khoản đầu tiên → (tên Điều, các đoạn dẫn)."""
    lines = _lines(head)
    if not lines:
        return "", []
    title, intro = lines[0], lines[1:]
    if len(lines) == 1 and len(title) > TITLE_CHARS:
        cut = title.find(". ")
        if 0 < cut <= TITLE_CHARS:
            title, intro = title[:cut], [title[cut + 2 :]]
    return title.rstrip(" .:"), intro


def layout_insert(text: str, numbering: NumberStyle | None = None) -> str:
    """Điều khoản chèn thêm, mỗi khoản một dòng: "Điều 9A. Phạt vi phạm 9A.1. … 9A.2. …" →
    "Điều 9A. Phạt vi phạm" / "9A.1. …" / "9A.2. …". numbering: đánh lại số khoản theo cách này
    (None: giữ như đoạn viết). Không có dòng "Điều <số>" ở đầu → giữ nguyên."""
    head = _INSERT_HEAD_RE.match(text)
    if head is None:
        return text
    word, own = head.group(1), head.group(2)
    rest = text[head.end() :]
    found, own_style = _markers(rest, own)
    if not found:
        lines = _lines(rest)
        if len(lines) != 1:
            return text  # đã chia dòng (hoặc chỉ có tên Điều)
        title, body = lines[0], []
        cut = title.find(". ")
        if 0 < cut <= TITLE_CHARS:
            title, body = title[:cut], [title[cut + 2 :]]
        elif len(title) > TITLE_CHARS:
            return text
        heading = f"{word} {own}. {title.rstrip(' .:')}"
        return "\n".join([heading, *body])

    title, intro = _split_title(rest[: found[0].start()])
    out = [f"{word} {own}. {title}" if title else f"{word} {own}.", *intro]
    for n, match in enumerate(found):
        end = found[n + 1].start() if n + 1 < len(found) else len(rest)
        clause = _lines(rest[match.end() : end])
        if not clause:
            continue
        k = int(match.group("k"))
        number = marker(numbering, own, k) if numbering else _squash(match.group())
        out.append(f"{number} {clause[0]}")
        out += clause[1:]
    laid = "\n".join(out)
    if own_style and numbering in ("khoan", "ngoac"):
        # chỗ dẫn chiếu trong chính Điều này: "khoản 9A.2" → "khoản 2 Điều 9A"
        laid = re.sub(
            rf"(?<!\w)(khoản)\s+{re.escape(own)}\.(\d{{1,2}})(?!\d|\.\d)",
            lambda m: f"{m.group(1)} {m.group(2)} Điều {own}",
            laid,
            flags=re.IGNORECASE,
        )
    return laid


# --- Quy ước của X: kiểm với hợp đồng mẫu -----------------------------------------------------


def template_problems(
    x_style: XStyle, templates: Sequence[tuple[str, str, ParsedContract]]
) -> list[str]:
    """Chỗ hợp đồng mẫu của X không đúng quy ước trong style.yaml. templates: (mã mẫu, loại hợp
    đồng, hợp đồng mẫu đã đọc như một file tải lên)."""
    problems = []
    seen = set()
    uses_points = False
    for code, contract_type, contract in templates:
        rule = x_style.contract_types.get(contract_type)
        if rule is None:
            problems.append(f"style.yaml: chưa có quy ước cho loại {contract_type} ({code})")
            continue
        seen.add(contract_type)
        style = read_style(contract)
        if not style.x_known:
            problems.append(f"{code}: không đọc ra X là bên nào và cách gọi hai bên")
        else:
            for what, want, got in (
                ("cách gọi X", rule.x, style.x_name),
                ("cách gọi bên kia", rule.other, style.other_name),
            ):
                if want != got:
                    problems.append(f'{code}: {what} là "{got}", style.yaml ghi "{want}"')
            labels = {p.is_x: p.label for p in contract.parties}
            for what, want, label in (
                ("nhãn của X", rule.x_label, labels[True]),
                ("nhãn bên kia", rule.other_label, labels[False]),
            ):
                if want.casefold() not in label.casefold():
                    problems.append(f'{code}: {what} "{label}" không có "{want}"')
        if style.numbering != x_style.numbering:
            problems.append(
                f'{code}: đánh số khoản kiểu "{style.numbering}", style.yaml ghi '
                f'"{x_style.numbering}"'
            )
        if style.currency != rule.currency:
            problems.append(
                f'{code}: đơn vị tiền "{style.currency}", style.yaml ghi "{rule.currency}"'
            )
        text = "\n".join(line for a in contract.articles for line in a.lines)
        if x_style.blank not in text:
            problems.append(f'{code}: không có ô để trống "{x_style.blank}"')
        if _POINTS_RE[_other_points(x_style.points)].search(text):
            problems.append(
                f'{code}: có điểm đánh kiểu "{_other_points(x_style.points)}", '
                f'style.yaml ghi "{x_style.points}"'
            )
        uses_points = uses_points or bool(_POINTS_RE[x_style.points].search(text))
    for contract_type in sorted(set(x_style.contract_types) - seen):
        problems.append(f"style.yaml: loại {contract_type} không có hợp đồng mẫu để đối chiếu")
    if templates and not uses_points:
        problems.append(f'Không hợp đồng mẫu nào có điểm đánh kiểu "{x_style.points}"')
    return problems


def _other_points(points: str) -> str:
    return "a)" if points == "(a)" else "(a)"


def read_templates(
    docs: Sequence["ContractDoc"],
    *,
    x_tax_codes: Sequence[str] = (),
    x_name_pattern: str | None = None,
) -> list[tuple[str, str, ParsedContract]]:
    """Hợp đồng mẫu của X, dựng file Word rồi đọc lại như một hợp đồng tải lên."""
    from legal_agent.contract_reader.readers import read_contract
    from legal_agent.contracts.render import render_docx

    out = []
    with tempfile.TemporaryDirectory() as folder:
        for doc in docs:
            if doc.kind != "template":
                continue
            render_docx(doc, path := Path(folder) / f"{doc.id}.docx")
            contract = read_contract(path, x_tax_codes=x_tax_codes, x_name_pattern=x_name_pattern)
            if contract.x_party is None:
                contract = contract.with_x_party(doc.x_party)
            out.append((doc.id, doc.contract_type, contract))
    return out
