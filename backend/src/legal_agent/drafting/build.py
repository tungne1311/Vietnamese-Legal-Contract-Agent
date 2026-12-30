"""Ghép dự thảo: hợp đồng mẫu của X + thông tin người soạn đưa (theo phiếu drafting.yaml) + các
điều khoản ưa dùng đã duyệt được chọn. Chỉ code điền: mỗi thông tin vào đúng ô trống phiếu chỉ
định; thông tin chưa có thì ô trống giữ [●]. Xem docs/drafting.md."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from legal_agent.contracts.models import ContractDoc
from legal_agent.drafting.values import (
    BLANK,
    PARTS,
    Value,
    ValueProblem,
    parse_value,
    render,
    tokens,
)
from legal_agent.knowledge.models import DraftForm, Drafting, DraftRule
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review.style import ContractStyle, PartyName, rename_parties

_PLACEHOLDER_RE = re.compile(r"\[●\]|\[(?!●\])[^\[\]]+\]")
_KEY_RE = re.compile(r"[a-z][a-z0-9_]*")
_ARTICLE_HEAD_RE = re.compile(r"^(?:Điều|ĐIỀU)\s+\d{1,2}[A-Za-zđĐ]?\s*[.:]")
_MARK_RE = re.compile(r"^(?:\d{1,2}[A-Za-zđĐ]?\.\d{1,2}\.?|\d{1,2}[.)]|\(\d{1,2}\))\s+")
_LIBRARY_BLANKS = ("[…]", "[...]")


class DraftError(ValueError):
    """Phiếu không khớp mẫu hoặc thông tin không dùng được — lời báo tiếng Việt."""


# --- Các chỗ có chữ trong một hợp đồng mẫu ----------------------------------------------------

Slot = tuple[Any, Any]  # (list hoặc dict, chỉ số / khóa)


def _editable(template: ContractDoc) -> dict[str, Any]:
    doc = template.model_dump(exclude={"expected", "not_expected"})
    for party in doc["parties"]:
        party["details"] = [list(d) for d in party["details"]]
    return doc


def _slots(doc: dict[str, Any]) -> list[Slot]:
    """Mọi chỗ có chữ của hợp đồng (trừ tiêu đề cột của bảng và người ký)."""
    slots: list[Slot] = [(doc, k) for k in ("title", "number", "intro", "lead_in") if doc.get(k)]
    slots += [(doc["preamble"], i) for i in range(len(doc["preamble"]))]
    for party in doc["parties"]:
        slots += [(party, "label"), (party, "name")]
        slots += [(d, 1) for d in party["details"]]
    for article in doc["articles"]:
        slots.append((article, "title"))
        slots += [(article["paragraphs"], i) for i in range(len(article["paragraphs"]))]
    for appendix in doc["appendices"]:
        slots.append((appendix, "title"))
        for name in ("paragraphs", "notes"):
            slots += [(appendix[name], i) for i in range(len(appendix[name]))]
        if appendix.get("table"):
            slots += [(row, i) for row in appendix["table"]["rows"] for i in range(len(row))]
    return slots


def count_blanks(doc: ContractDoc) -> int:
    """Số ô trống còn lại: mỗi "[●]" và mỗi chỗ ghi trong ngoặc vuông ("[TÊN DOANH NGHIỆP …]")."""
    editable = _editable(doc)
    texts = [c[k] for c, k in _slots(editable)]
    return sum(len(_PLACEHOLDER_RE.findall(t)) for t in texts)


def _party(doc: dict[str, Any], role: str) -> dict[str, Any] | None:
    return next((p for p in doc["parties"] if p["role"] == role), None)


def _target(doc: dict[str, Any], rule: DraftRule) -> Slot:
    """Chỗ một quy tắc điền vào. Không có / không duy nhất → DraftError."""
    if rule.anchor is not None:
        found = [(c, k) for c, k in _slots(doc) for _ in range(c[k].count(rule.anchor))]
        if len(found) != 1:
            raise DraftError(f"đoạn “{rule.anchor}” có {len(found)} lần trong mẫu (cần đúng 1)")
        return found[0]
    if rule.cell is not None:
        cell = rule.cell
        if not 1 <= cell.appendix <= len(doc["appendices"]):
            raise DraftError(f"mẫu không có phụ lục {cell.appendix}")
        table = doc["appendices"][cell.appendix - 1].get("table")
        if not table or cell.column not in table["header"]:
            raise DraftError(f"phụ lục {cell.appendix} không có cột “{cell.column}”")
        if not 1 <= cell.row <= len(table["rows"]):
            raise DraftError(f"bảng của phụ lục {cell.appendix} không có dòng {cell.row}")
        return table["rows"][cell.row - 1], table["header"].index(cell.column)
    party = _party(doc, rule.party or "")
    if party is None:
        raise DraftError(f"mẫu không có Bên {rule.party}")
    if rule.part is not None:
        return party, rule.part
    rows = [d for d in party["details"] if d[0] == rule.detail]
    if len(rows) != 1:
        raise DraftError(f"Bên {rule.party} có {len(rows)} mục “{rule.detail}” (cần đúng 1)")
    return rows[0], 1


def _original(doc: dict[str, Any], rule: DraftRule) -> str:
    container, key = _target(doc, rule)
    return rule.anchor if rule.anchor is not None else (container[key] or "")


def _one_placeholder(text: str) -> bool:
    """Cả đoạn là MỘT chỗ ghi trong ngoặc vuông: "[TÊN DOANH NGHIỆP BÊN BÁN]", "[a / b [●] c]"."""
    if not (text.startswith("[") and text.endswith("]")):
        return False
    depth = 0
    for i, char in enumerate(text):
        depth += {"[": 1, "]": -1}.get(char, 0)
        if depth == 0 and i < len(text) - 1:
            return False
    return depth == 0


def _keys(form: DraftForm, text: str) -> list[str]:
    """Các thông tin một câu của phiếu dẫn tới, kể cả qua chữ của lựa chọn."""
    specs = {f.key: f for f in form.fields}
    keys = []
    for key, _part in tokens(text):
        keys.append(key)
        for option in specs[key].options if key in specs else ():
            keys += [k for k, _ in tokens(option.text)]
    return keys


def _used(text: str, values: Mapping[str, Value]) -> list[str]:
    """Các thông tin đã có mà một câu của phiếu thật sự dùng: {mã} của câu, và {mã} trong chữ của
    lựa chọn đã chọn (lựa chọn khác dẫn tới thông tin nào thì không tính)."""
    used = []
    for key, _part in tokens(text):
        value = values.get(key)
        if value is None:
            continue
        used.append(key)
        if value.choice is not None:
            used += [k for k, _ in tokens(value.text) if k in values]
    return used


# --- Kiểm phiếu với hợp đồng mẫu --------------------------------------------------------------


def form_problems(
    contract_type: str, form: DraftForm, templates: Mapping[str, ContractDoc]
) -> list[str]:
    """Lỗi của một phiếu: mẫu không có, chỗ điền không có / không duy nhất, phiếu sửa chữ của mẫu
    ngoài ô trống, thông tin không dùng hoặc không có trên phiếu, giá trị mẫu không đọc được."""
    where = f"drafting.yaml {contract_type}"
    template = templates.get(form.template)
    if template is None:
        return [f"{where}: không có hợp đồng mẫu {form.template}"]
    problems = []
    if template.contract_type != contract_type:
        problems.append(f"{where}: mẫu {form.template} là hợp đồng {template.contract_type}")
    specs = {f.key: f for f in form.fields}
    if len(specs) != len(form.fields):
        problems.append(f"{where}: mã thông tin bị trùng")
    for spec in form.fields:
        if not _KEY_RE.fullmatch(spec.key):
            problems.append(f"{where}: mã “{spec.key}” chỉ dùng chữ thường không dấu, số, _")
        if spec.unit is not None and spec.kind != "count":
            problems.append(f"{where}: {spec.key} — chỉ kiểu count mới có unit")
        if (spec.min is not None or spec.max is not None) and spec.kind not in (
            "money",
            "percent",
            "count",
            "year",
        ):
            problems.append(f"{where}: {spec.key} — kiểu {spec.kind} không có min/max")
        for option in spec.options:
            for key, part in tokens(option.text):
                other = specs.get(key)
                if other is None or other.kind == "choice" or part is not None:
                    problems.append(f"{where}: {spec.key} — lựa chọn dẫn tới “{key}”: không được")
        if spec.example is not None:
            try:
                parse_value(spec, spec.example)
            except ValueProblem as exc:
                problems.append(f"{where}: {spec.key} — giá trị mẫu “{spec.example}”: {exc}")
    doc = _editable(template)
    used: set[str] = set()
    places: list[tuple[int, Any, int, int]] = []  # anchor: (chỗ, khóa, đầu, cuối) — không chồng
    targets: list[Slot] = []
    for rule in form.fill:
        label = rule.anchor or rule.detail or rule.part or str(rule.cell)
        for key, part in tokens(rule.text):
            spec = specs.get(key)
            if spec is None:
                problems.append(f"{where}: “{label}” dẫn tới “{key}” — không có trên phiếu")
            elif part is not None and part not in PARTS.get(spec.kind, ()):
                problems.append(f"{where}: “{label}” — kiểu {spec.kind} không có {{{key}.{part}}}")
        used.update(_keys(form, rule.text))
        if not tokens(rule.text):
            problems.append(f"{where}: “{label}” không điền thông tin nào")
        try:
            container, key = _target(doc, rule)
        except DraftError as exc:
            problems.append(f"{where}: {exc}")
            continue
        if any(c is container and k == key for c, k in targets) and rule.anchor is None:
            problems.append(f"{where}: hai chỗ điền cùng vào “{label}”")
        targets.append((container, key))
        if rule.anchor is not None:
            start = container[key].index(rule.anchor)
            end = start + len(rule.anchor)
            if any(
                c == id(container) and k == key and b < end and start < e for c, k, b, e in places
            ):
                problems.append(f"{where}: “{rule.anchor}” chồng lên một chỗ điền khác")
            places.append((id(container), key, start, end))
        original = _original(doc, rule)
        blank = render(rule.text, {})
        if blank != original and original and not _one_placeholder(original):
            problems.append(
                f"{where}: để trống mọi thông tin thì “{blank}” khác chữ của mẫu “{original}” — "
                "phiếu chỉ được điền ô trống"
            )
    for spec in form.fields:
        if spec.key not in used:
            problems.append(f"{where}: thông tin {spec.key} không được điền vào đâu")
    return problems


def drafting_problems(
    drafting: Drafting, templates: Mapping[str, ContractDoc], contract_types: set[str]
) -> list[str]:
    problems = []
    for contract_type, form in drafting.forms.items():
        if contract_type not in contract_types:
            problems.append(f"drafting.yaml: loại hợp đồng “{contract_type}” không có taxonomy")
            continue
        problems += form_problems(contract_type, form, templates)
    return problems


# --- Đọc thông tin người soạn đưa -------------------------------------------------------------


def read_values(form: DraftForm, raw: Mapping[str, str]) -> tuple[dict[str, Value], dict[str, str]]:
    """Giá trị đã đọc theo mã + lỗi theo mã. Chuỗi rỗng = để trống."""
    specs = {f.key: f for f in form.fields}
    values: dict[str, Value] = {}
    problems: dict[str, str] = {}
    for key, text in raw.items():
        spec = specs.get(key)
        if spec is None:
            problems[key] = "không có trên phiếu"
        elif text and text.strip():
            try:
                values[key] = parse_value(spec, text)
            except ValueProblem as exc:
                problems[key] = str(exc)
    return values, problems


def missing_required(form: DraftForm, values: Mapping[str, Value]) -> list[str]:
    return [f.key for f in form.fields if f.required and f.key not in values]


def example_values(form: DraftForm) -> dict[str, Value]:
    """Giá trị mẫu của phiếu (`legal-agent drafts check`, test)."""
    return {f.key: parse_value(f, f.example) for f in form.fields if f.example is not None}


# --- Ghép dự thảo -----------------------------------------------------------------------------


@dataclass(frozen=True)
class PlacedClause:
    id: int  # mã trong kho điều khoản ưa dùng
    article: str  # số Điều của dự thảo nhận điều khoản


@dataclass(frozen=True)
class SkippedClause:
    id: int
    reason: str


@dataclass(frozen=True)
class Draft:
    contract_type: str
    template: str
    doc: ContractDoc
    filled: list[str]  # mã các thông tin đã điền vào hợp đồng
    unused: list[str]  # đã đưa nhưng không có chỗ điền (vd thời hạn khi chọn "không xác định")
    blanks_before: int  # ô trống của mẫu
    blanks_after: int  # ô trống còn lại trong dự thảo
    inserted: list[PlacedClause] = field(default_factory=list)
    skipped: list[SkippedClause] = field(default_factory=list)


def _apply(doc: dict[str, Any], rule: DraftRule, text: str) -> None:
    container, key = _target(doc, rule)
    if rule.anchor is not None:
        container[key] = container[key].replace(rule.anchor, text, 1)
    else:
        container[key] = text


def target_article(template: ContractDoc, clause_type: str) -> str | None:
    """Điều đầu tiên của mẫu chứa loại điều khoản này — nơi điều khoản ưa dùng được thêm vào."""
    return next((a.number for a in template.articles if clause_type in a.clause_types), None)


def _clause_lines(clause: TemplateClause, style: ContractStyle, x_party: str) -> list[str]:
    body = clause.body
    for blank in _LIBRARY_BLANKS:
        body = body.replace(blank, BLANK)
    body = rename_parties(body, clause.x_party, style) if clause.x_party != x_party else body
    lines = [line.strip() for line in body.splitlines() if line.strip()]
    if lines and _ARTICLE_HEAD_RE.match(lines[0]):
        lines = lines[1:]  # đoạn chèn cả một Điều: tên Điều bỏ, các khoản nhập vào Điều của mẫu
    return lines


def _insert(article: dict[str, Any], lines: list[str]) -> None:
    number = article["number"]
    own = re.compile(rf"^{re.escape(number)}\.(\d{{1,2}})\.")
    taken = [int(m.group(1)) for p in article["paragraphs"] if (m := own.match(p))]
    for i, line in enumerate(lines):
        marked = _MARK_RE.match(line)
        text = line[marked.end() :] if marked else line
        if taken and (i == 0 or marked):
            taken.append(max(taken) + 1)
            text = f"{number}.{taken[-1]}. {text}"
        article["paragraphs"].append(text)


def build_draft(
    contract_type: str,
    form: DraftForm,
    template: ContractDoc,
    values: Mapping[str, Value],
    preferred: Sequence[TemplateClause] = (),
    *,
    draft_id: str = "DU-THAO",
) -> Draft:
    """Dự thảo từ mẫu: câu nào của phiếu có ít nhất một {mã} đã có thì điền (thông tin còn thiếu
    trong cùng câu → [●]); điều khoản ưa dùng nối vào cuối Điều đầu tiên của mẫu cùng loại."""
    doc = _editable(template)
    filled: set[str] = set()
    for rule in form.fill:
        used = _used(rule.text, values)
        if not used:
            continue
        _apply(doc, rule, render(rule.text, dict(values)))
        filled.update(used)

    x_party = template.x_party
    style = ContractStyle(
        parties=(PartyName("A", "Bên A", x_party == "A"), PartyName("B", "Bên B", x_party == "B"))
    )
    inserted, skipped = [], []
    articles = {a["number"]: a for a in doc["articles"]}
    for clause in preferred:
        clause_type = clause.clause_types[0] if clause.clause_types else ""
        number = target_article(template, clause_type)
        if clause.contract_type != contract_type:
            skipped.append(SkippedClause(clause.order, "khác loại hợp đồng"))
        elif number is None:
            skipped.append(SkippedClause(clause.order, "mẫu không có Điều cho loại điều khoản này"))
        else:
            lines = _clause_lines(clause, style, x_party)
            if not lines:
                skipped.append(SkippedClause(clause.order, "điều khoản rỗng"))
                continue
            _insert(articles[number], lines)
            inserted.append(PlacedClause(clause.order, number))

    doc["id"] = draft_id
    result = ContractDoc.model_validate(doc)
    return Draft(
        contract_type=contract_type,
        template=template.id,
        doc=result,
        filled=sorted(filled),
        unused=sorted(set(values) - filled),
        blanks_before=count_blanks(template),
        blanks_after=count_blanks(result),
        inserted=inserted,
        skipped=skipped,
    )


def templates_by_id(docs: Sequence[ContractDoc]) -> dict[str, ContractDoc]:
    return {d.id: d for d in docs if d.kind == "template"}
