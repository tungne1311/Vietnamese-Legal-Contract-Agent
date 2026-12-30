"""Áp dụng các đề xuất đã chấp nhận vào hợp đồng (việc 4.3) — docs/approvals.md.

Không phụ thuộc cơ sở dữ liệu: vào là hợp đồng đã đọc (ParsedContract) và các thay đổi đã chấp nhận,
ra là bản mới và kết quả của từng thay đổi. Nguyên tắc (FR-34): KHÔNG có Chấp nhận thì văn bản KHÔNG
đổi. Đề xuất bị từ chối hoặc chưa quyết định không thành thay đổi; thay đổi không áp dụng được thì
câu gốc được giữ nguyên, kèm lý do để luật sư sửa tay.

Thay câu ("thay"): tìm câu gốc trong đúng Điều / phụ lục / phần thông tin các bên / phần căn cứ
(việc 5.4) của đề xuất, so như bước kiểm chứng (khoảng trắng, ngoặc kép cong / thẳng coi như nhau).
Không áp dụng khi câu gốc không còn nguyên văn, xuất hiện nhiều lần, hoặc trùng chỗ với một thay đổi
đã áp dụng (đề xuất xếp trước được ưu tiên).

Chèn điều khoản ("chen"): đặt theo số Điều mà đoạn chèn tự đánh, như màn rà soát ("Điều 21" khi
hợp đồng có 20 Điều → cuối hợp đồng). Chèn vào giữa thì đánh số "Điều 7a" sau Điều 7: số của các
Điều phía sau và mọi chỗ dẫn chiếu tới chúng giữ nguyên. Đoạn chèn viết liền một dòng ("Điều 9A.
Phạt vi phạm 9A.1. … 9A.2. …") được tách thành tên Điều và từng khoản (review/style.py, việc 6.3);
"Điều [●]" (chưa đánh số) nhận số Điều khi chèn.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from legal_agent.contract_reader.models import ParsedArticle, ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article, starts_block
from legal_agent.review.models import PREAMBLE
from legal_agent.review.style import TITLE_CHARS, layout_insert

ChangeKind = Literal["thay", "chen"]

MANUAL = "sửa tay trong file Word"
NO_TEXT = "Chấp nhận nhưng không có đoạn sửa — văn bản giữ nguyên"
NO_TARGET = "Không xác định được câu cần thay trong hợp đồng — " + MANUAL
# Thứ tự chữ cái tiếng Việt, dùng đánh số Điều chèn thêm: 7a, 7b…
_SUFFIXES = "abcdđeghiklmnopqrstuvxy"
_QUOTES = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'"})
_ELLIPSIS_RE = re.compile(r"…|\.\.\.")
# Đoạn chèn tự đánh số: "Điều 21. Bảo mật", "ĐIỀU 15A: …" (giống insertAfter của giao diện)
_OWN_NUMBER_RE = re.compile(r"^\s*Điều\s+(\d+)([a-zđ]?)\b", re.IGNORECASE)
# Dòng đầu đoạn chèn: "Điều 9A. Tên Điều"; số Điều có thể là ô để trống "Điều [●]."
_HEADING_RE = re.compile(
    r"^Điều\s+(\d+[a-zđ]?|\[[^\]]{0,5}\])\s*(?:[.:\-–—]\s*(.*))?$", re.IGNORECASE
)


@dataclass(frozen=True)
class Change:
    """Một đề xuất đã chấp nhận (hoặc sửa rồi chấp nhận)."""

    finding_id: int
    item: str  # mã item checklist, vd "MB-06"
    position: int  # thứ tự trong lần rà soát — đề xuất xếp trước được ưu tiên khi trùng chỗ
    kind: ChangeKind
    # thay: Điều ("9"), phụ lục ("PL1"), phần căn cứ ("CC"), None = thông tin các bên
    article: str | None
    target: str | None  # thay: câu gốc (đoạn sửa: câu "trước"; không có: đoạn trích); chen: None
    text: str | None  # câu / điều khoản mới; None: chấp nhận nhưng không có đoạn sửa
    title: str | None = None  # chen: tên Điều khi đoạn chèn không tự có tiêu đề


class ChangeResult(BaseModel):
    """Kết quả áp dụng một đề xuất — lưu ở contract_versions.applied_changes, không chứa nội dung
    hợp đồng."""

    finding_id: int
    item: str
    kind: ChangeKind
    article: str | None  # thay: nơi sửa; chen: số Điều mới (vd "7a")
    applied: bool
    note: str | None = None  # vì sao chưa áp dụng


def apply_changes(
    contract: ParsedContract, changes: Iterable[Change]
) -> tuple[ParsedContract, list[ChangeResult]]:
    """Bản mới của hợp đồng + kết quả từng thay đổi (theo thứ tự trong lần rà soát)."""
    ordered = sorted(changes, key=lambda c: c.position)
    updated = contract.model_copy(deep=True)
    results: dict[int, ChangeResult] = {}
    replacements: dict[str | None, list[Change]] = defaultdict(list)
    insertions: list[Change] = []
    for change in ordered:
        if not (change.text or "").strip():
            results[change.finding_id] = _skipped(change, NO_TEXT)
        elif change.kind == "chen":
            insertions.append(change)
        elif not (change.target or "").strip():
            results[change.finding_id] = _skipped(change, NO_TARGET)
        else:
            replacements[change.article].append(change)
    for scope, group in replacements.items():
        results.update(_replace(updated, scope, group))
    results.update(_insert(updated, insertions))
    return updated, [results[c.finding_id] for c in ordered]


def _skipped(change: Change, note: str) -> ChangeResult:
    return ChangeResult(
        finding_id=change.finding_id,
        item=change.item,
        kind=change.kind,
        article=change.article,
        applied=False,
        note=note,
    )


def _applied(change: Change, article: str | None) -> ChangeResult:
    return ChangeResult(
        finding_id=change.finding_id,
        item=change.item,
        kind=change.kind,
        article=article,
        applied=True,
    )


# --- So khớp nguyên văn ------------------------------------------------------------------


def _normalize(text: str) -> tuple[str, list[int]]:
    """Gộp khoảng trắng, đồng nhất ngoặc kép; kèm vị trí gốc của từng ký tự."""
    chars: list[str] = []
    origin: list[int] = []
    for index, char in enumerate(text):
        if char.isspace():
            if not chars or chars[-1] == " ":
                continue
            char = " "
        chars.append(char.translate(_QUOTES))
        origin.append(index)
    return "".join(chars), origin


def _occurrences(haystack: str, needle: str) -> list[tuple[int, int]]:
    """Mọi chỗ (không chồng nhau) có `needle` trong `haystack`, tính theo vị trí gốc [đầu, cuối)."""
    text, origin = _normalize(haystack)
    wanted = " ".join(needle.translate(_QUOTES).split())
    spans: list[tuple[int, int]] = []
    if not wanted:
        return spans
    at = text.find(wanted)
    while at >= 0:
        spans.append((origin[at], origin[at + len(wanted) - 1] + 1))
        at = text.find(wanted, at + len(wanted))
    return spans


def _without_prefix(text: str, prefix: str) -> str | None:
    """Phần sau `prefix` nếu `text` mở đầu bằng nó (so như trên); None nếu không."""
    spans = _occurrences(text, prefix)
    if not spans or text[: spans[0][0]].strip():
        return None
    return text[spans[0][1] :]


def _lines(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.split("\n") if line.strip()]


# --- Thay câu ------------------------------------------------------------------------------


@dataclass
class _Located:
    change: Change
    segment: int  # đoạn chữ chứa câu gốc
    start: int
    end: int
    text: str  # câu mới (đã bỏ tiêu đề nếu câu gốc có tiêu đề)


def _replace(
    contract: ParsedContract, scope: str | None, changes: Sequence[Change]
) -> dict[int, ChangeResult]:
    """Thay các câu gốc trong một phần của hợp đồng (Điều / phụ lục / thông tin các bên)."""
    where, heading, segments, write_back = _scope(contract, scope)
    if write_back is None:
        return {
            c.finding_id: _skipped(c, f"Không thấy {where} trong hợp đồng — {MANUAL}")
            for c in changes
        }
    results: dict[int, ChangeResult] = {}
    located: list[_Located] = []
    for change in changes:
        found = _locate(change, where, heading, segments)
        if isinstance(found, str):
            results[change.finding_id] = _skipped(change, found)
            continue
        clash = next(
            (
                other
                for other in located
                if other.segment == found.segment
                and found.start < other.end
                and other.start < found.end
            ),
            None,
        )
        if clash is not None:
            note = f"Trùng chỗ với thay đổi của đề xuất {clash.change.item} đã áp dụng — {MANUAL}"
            results[change.finding_id] = _skipped(change, note)
            continue
        located.append(found)
        results[change.finding_id] = _applied(change, scope)
    if located:
        texts = list(segments)
        for found in sorted(located, key=lambda f: (f.segment, f.start), reverse=True):
            current = texts[found.segment]
            texts[found.segment] = current[: found.start] + found.text + current[found.end :]
        write_back(texts)
    return results


def _locate(
    change: Change, where: str, heading: str | None, segments: Sequence[str]
) -> "_Located | str":
    """Vị trí câu gốc, hoặc lý do không áp dụng được."""
    assert change.target is not None and change.text is not None
    target, text = change.target, change.text.strip()
    hits = [
        (i, span) for i, segment in enumerate(segments) for span in _occurrences(segment, target)
    ]
    if not hits and heading:
        # Câu gốc kèm tiêu đề ("Điều 9. Phạt vi phạm 9.1. …"): được nếu câu mới giữ nguyên tiêu đề
        body = _without_prefix(target, heading)
        if body is not None:
            new_body = _without_prefix(text, heading)
            if new_body is None:
                return f"Đoạn sửa đổi cả tiêu đề {where} — {MANUAL}"
            target, text = body, new_body.strip()
            hits = [
                (i, span)
                for i, segment in enumerate(segments)
                for span in _occurrences(segment, target)
            ]
    if not hits:
        if _ELLIPSIS_RE.search(target):
            return f"Câu gốc có lược bớt (…) nên không thay tự động được — {MANUAL}"
        return f"Không còn tìm thấy nguyên văn câu gốc trong {where} — {MANUAL}"
    if len(hits) > 1:
        return f"Câu gốc xuất hiện {len(hits)} lần trong {where}, không rõ sửa chỗ nào — {MANUAL}"
    segment, (start, end) = hits[0]
    return _Located(change, segment, start, end, text)


def _scope(contract: ParsedContract, scope: str | None):
    """(tên để báo, tiêu đề, các đoạn chữ, hàm ghi lại các đoạn đã sửa); hàm là None nếu không có
    phần đó trong hợp đồng."""
    if scope is None:
        return "phần thông tin các bên", None, *_party_segments(contract)
    if scope == PREAMBLE:
        # mỗi dòng "Căn cứ …" là một đoạn, như đề xuất trích nguyên dòng (review/legal_bases.py)
        def write_preamble(texts: list[str]) -> None:
            contract.preamble = [" ".join(t.split()) for t in texts]

        return "phần căn cứ", None, list(contract.preamble), write_preamble
    appendix = re.fullmatch(r"PL(\d+)", scope.strip(), re.IGNORECASE)
    if appendix:
        index = int(appendix.group(1)) - 1
        where = f"Phụ lục {appendix.group(1)}"
        if not 0 <= index < len(contract.appendices):
            return where, None, [], None
        current = contract.appendices[index]

        def write_appendix(texts: list[str]) -> None:
            contract.appendices[index] = current.model_copy(update={"lines": _lines(texts[0])})

        return where, current.title, ["\n".join(current.lines)], write_appendix
    where = f"Điều {scope}"
    position = next((i for i, a in enumerate(contract.articles) if a.number == scope), None)
    if position is None:
        return where, None, [], None
    article = contract.articles[position]

    def write_article(texts: list[str]) -> None:
        contract.articles[position] = build_article(
            article.number, article.title, _lines(texts[0]), article.tables
        )

    return (
        where,
        f"Điều {article.number}. {article.title}",
        ["\n".join(article.lines)],
        write_article,
    )


def _party_segments(contract: ParsedContract):
    """Mỗi dòng thông tin các bên (nhãn, tên, "Khóa: giá trị", dòng ký tên) là một đoạn riêng —
    cùng cách ghép với phần "Thông tin các bên" mà Agent đã đọc (review.agent.contract_parts)."""
    slots: list[tuple[ParsedParty | None, str, int]] = []
    segments: list[str] = []
    for party in contract.parties:
        slots += [(party, "label", 0), (party, "name", 0)]
        segments += [party.label, party.name]
        for i, (key, value) in enumerate(party.details):
            slots.append((party, "detail", i))
            segments.append(f"{key}: {value}" if key else value)
    for i, line in enumerate(contract.signature):
        slots.append((None, "signature", i))
        segments.append(line)

    def write_back(texts: list[str]) -> None:
        for (party, field, index), old, new in zip(slots, segments, texts, strict=True):
            if new == old:
                continue
            new = " ".join(new.split())
            if party is None:
                contract.signature[index] = new
            elif field == "detail":
                key, sep, value = new.partition(":")
                party.details[index] = (key.strip(), value.strip()) if sep else ("", new)
            else:
                setattr(party, field, new)

    return segments, write_back


# --- Chèn điều khoản ---------------------------------------------------------------------


def insert_after(text: str | None, numbers: Sequence[str]) -> str | None:
    """Chèn sau Điều nào — như insertAfter của giao diện: "Điều 20A" → sau Điều 20; "Điều 21" → sau
    Điều 20; không đánh số / số không khớp → cuối phần các Điều; None: hợp đồng chưa có Điều nào."""
    last = numbers[-1] if numbers else None
    match = _OWN_NUMBER_RE.match(text or "")
    if not match:
        return last
    number = int(match.group(1))
    candidate = str(number) if match.group(2) else str(number - 1)
    return candidate if candidate in numbers else last


def _own_order(text: str | None) -> int:
    match = _OWN_NUMBER_RE.match(text or "")
    return int(match.group(1)) if match else 1 << 30


def _digits(number: str) -> int:
    match = re.match(r"\d+", number)
    return int(match.group()) if match else 0


def _insert(contract: ParsedContract, changes: Sequence[Change]) -> dict[int, ChangeResult]:
    """Chèn các điều khoản mới, mỗi điều khoản một Điều."""
    original = [a.number for a in contract.articles]
    planned = sorted(changes, key=lambda c: (_own_order(c.text), c.position))
    results: dict[int, ChangeResult] = {}
    for change in planned:
        anchor = insert_after(change.text, original)
        articles = contract.articles
        if anchor is None or anchor == original[-1]:
            # cuối hợp đồng (sau cả các Điều vừa chèn): số tiếp theo
            index = len(articles)
            number = str(_digits(articles[-1].number) + 1) if articles else "1"
        else:
            base = _digits(anchor)
            index = next(i for i, a in enumerate(articles) if a.number == anchor) + 1
            while index < len(articles) and _digits(articles[index].number) == base:
                index += 1  # sau các Điều cùng số đã có: 7a, 7b…
            used = {a.number[len(str(base)) :] for a in articles if _digits(a.number) == base}
            number = f"{base}{next(s for s in _SUFFIXES if s not in used)}"
        articles.insert(index, _new_article(change, number))
        results[change.finding_id] = _applied(change, number)
    return results


def _new_article(change: Change, number: str) -> ParsedArticle:
    assert change.text is not None
    lines = _lines(layout_insert(change.text))  # mỗi khoản một dòng
    heading = _HEADING_RE.match(lines[0]) if lines else None
    if heading is None:
        return build_article(number, change.title or "Điều khoản bổ sung", lines)
    own, title, body = heading.group(1), (heading.group(2) or "").strip(), lines[1:]
    if not title and body and body[0].isupper() and not starts_block(body[0]):
        title, body = body[0], body[1:]  # "ĐIỀU 21" rồi tên Điều ở dòng sau
    if not body and len(title) > TITLE_CHARS:
        title, body = "", [title]  # cả điều khoản trên một dòng, không tách được tên Điều
    if own != number:
        # khoản đánh số theo Điều cũ: "21.1." → "7a.1.", "7A.1." → "7a.1."
        pattern = re.compile(rf"^{re.escape(own)}\.(?=\d)", re.IGNORECASE)
        body = [pattern.sub(f"{number}.", line) for line in body]
    return build_article(number, title or change.title or "Điều khoản bổ sung", body)
