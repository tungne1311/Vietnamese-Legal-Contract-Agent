"""So sánh hai phiên bản của một hợp đồng (việc 5.1) — docs/versions.md.

Ghép từng phần của bản cũ với bản mới rồi so từng đoạn:

- Phần mở đầu (căn cứ, tên và số hợp đồng, thông tin các bên, câu dẫn) và khối ký tên: mỗi bản một
  phần, so thẳng với nhau.
- Các Điều, các phụ lục: ghép theo NỘI DUNG (tên Điều + câu chữ), không theo số, nên Điều bị đánh
  số lại vì chèn / bỏ một Điều phía trước vẫn ghép đúng. Số khoản đầu đoạn ("3.1.") không tính khi
  so: Điều 3 thành Điều 4 thì "3.1." thành "4.1." mà nội dung không đổi.

Không gọi LLM, không phụ thuộc FastAPI; tính lại mỗi lần xem (vài chục Điều: dưới một giây).
"""

import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel

from legal_agent.contract_reader import ParsedContract
from legal_agent.contract_reader.structure import strip_clause_marker

SectionKind = Literal["mo_dau", "dieu", "phu_luc", "ky_ten"]
SectionStatus = Literal["giu_nguyen", "sua", "them", "bo"]
LineKind = Literal["giu", "sua", "them", "bo"]

# Điểm ghép hai Điều = 60% câu chữ + 40% tên Điều. Dưới ngưỡng thì là Điều bị bỏ + Điều mới thêm.
# Cùng tên Điều thì chỉ cần chung ~10% câu chữ là ghép (Điều viết lại gần hết vẫn là "sửa").
BODY_WEIGHT = 0.6
MATCH_THRESHOLD = 0.45
SAME_NUMBER_BONUS = 0.02  # hai cách ghép điểm ngang nhau: ưu tiên Điều cùng số
# Trong một chỗ sửa, đoạn cũ và đoạn mới giống nhau ít nhất ngần này thì là "sửa đoạn"
LINE_THRESHOLD = 0.4
# Ghép được dưới tỷ lệ này số Điều thì cảnh báo: có thể không phải hai bản của cùng hợp đồng
LOW_MATCH_SHARE = 0.5


class LineChange(BaseModel):
    kind: LineKind  # giu | sua | them (chỉ có ở bản mới) | bo (chỉ có ở bản cũ)
    before: str | None  # đoạn ở bản cũ; None: đoạn mới thêm
    after: str | None  # đoạn ở bản mới; None: đoạn bị bỏ


class SectionChange(BaseModel):
    kind: SectionKind  # mo_dau | dieu | phu_luc | ky_ten
    status: SectionStatus  # giu_nguyen | sua | them (chỉ có ở bản mới) | bo (chỉ có ở bản cũ)
    base_number: str | None  # số Điều / phụ lục ("PL1") ở bản cũ; None: phần mới thêm
    number: str | None  # số ở bản mới; None: phần bị bỏ
    base_title: str | None
    title: str | None
    renumbered: bool  # Điều / phụ lục mang số khác ở bản mới
    similarity: float  # 1: giống hệt; 0: phần thêm / bỏ
    # Mọi đoạn của phần này, kể cả đoạn giữ nguyên; rỗng khi cả phần giữ nguyên
    lines: list[LineChange]


class Comparison(BaseModel):
    sections: list[SectionChange]  # theo thứ tự của bản mới; phần bị bỏ đứng ở chỗ cũ của nó
    summary: list[str]  # "Sửa 2 Điều: Điều 5 và 9."
    warning: str | None  # hai bản khác hẳn nhau — có thể không phải cùng một hợp đồng

    def number_map(self) -> dict[str, str | None]:
        """Số Điều / phụ lục ở bản cũ → số ở bản mới (None: đã bị bỏ)."""
        return {
            s.base_number: s.number
            for s in self.sections
            if s.kind in ("dieu", "phu_luc") and s.base_number is not None
        }


# --- Một phần của hợp đồng ------------------------------------------------------------------


@dataclass(frozen=True)
class _Part:
    number: str | None
    title: str | None
    lines: tuple[str, ...]  # nguyên văn, để hiện
    keys: tuple[str, ...]  # để so: bỏ khoảng trắng thừa, bỏ số khoản đầu đoạn
    words: tuple[tuple[str, ...], ...]  # từ (chữ thường) của từng đoạn
    title_key: str

    @property
    def body_words(self) -> list[str]:
        return [word for line in self.words for word in line]


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFC", text).split())


def _part(
    number: str | None,
    title: str | None,
    lines: Iterable[str | None],
    tables: Iterable[list[list[str]]] = (),
    *,
    numbered: bool = False,
) -> _Part:
    shown: list[tuple[str, str]] = []
    for line in lines:
        if line and line.strip():
            text = line.strip()
            shown.append((text, _clean(strip_clause_marker(text) if numbered else text)))
    for table in tables:
        for row in table:
            text = " | ".join(cell.strip() for cell in row)
            if text.strip(" |"):
                shown.append((text, _clean(text)))
    keys = tuple(key for _, key in shown)
    return _Part(
        number=number,
        title=title,
        lines=tuple(text for text, _ in shown),
        keys=keys,
        words=tuple(tuple(key.lower().split()) for key in keys),
        title_key=_clean(title or "").lower(),
    )


def _opening(contract: ParsedContract) -> _Part:
    lines: list[str | None] = [*contract.preamble, contract.title, contract.number, contract.intro]
    for party in contract.parties:
        # Nhãn trong file thường có sẵn dấu hai chấm: "BÊN MUA (sau đây gọi là “Bên A”):"
        lines.append(f"{party.label.rstrip().rstrip(':').rstrip()}: {party.name}")
        lines += [f"{key}: {value}" for key, value in party.details]
    lines.append(contract.lead_in)
    return _part(None, None, lines)


def _articles(contract: ParsedContract) -> list[_Part]:
    return [_part(a.number, a.title, a.lines, a.tables, numbered=True) for a in contract.articles]


def _appendices(contract: ParsedContract) -> list[_Part]:
    # "PL1", "PL2" như số Điều của đề xuất nằm ở phụ lục
    return [
        _part(f"PL{n}", a.title, a.lines, a.tables)
        for n, a in enumerate(contract.appendices, start=1)
    ]


# --- So sánh --------------------------------------------------------------------------------


def compare(base: ParsedContract, new: ParsedContract) -> Comparison:
    """So bản cũ `base` với bản mới `new`."""
    base_articles, new_articles = _articles(base), _articles(new)
    articles = _match("dieu", base_articles, new_articles)
    sections = [
        *_single("mo_dau", _opening(base), _opening(new)),
        *articles,
        *_match("phu_luc", _appendices(base), _appendices(new)),
        *_single("ky_ten", _part(None, None, base.signature), _part(None, None, new.signature)),
    ]
    return Comparison(
        sections=sections,
        summary=_summary(sections),
        warning=_warning(articles, len(base_articles), len(new_articles)),
    )


def _single(kind: SectionKind, base: _Part, new: _Part) -> list[SectionChange]:
    if not base.lines and not new.lines:
        return []
    if not base.lines:
        return [_added(kind, new)]
    if not new.lines:
        return [_removed(kind, base)]
    return [_paired(kind, base, new, _score(base, new))]


def _paired(kind: SectionKind, base: _Part, new: _Part, score: float) -> SectionChange:
    same = base.keys == new.keys and base.title_key == new.title_key
    return SectionChange(
        kind=kind,
        status="giu_nguyen" if same else "sua",
        base_number=base.number,
        number=new.number,
        base_title=base.title,
        title=new.title,
        renumbered=base.number != new.number,
        similarity=1.0 if same else round(min(score, 0.999), 3),
        # Phần giữ nguyên vẫn kèm các đoạn (đều là "giu"), để xem cả phần không đổi khi cần
        lines=_line_changes(base, new),
    )


def _added(kind: SectionKind, new: _Part) -> SectionChange:
    return SectionChange(
        kind=kind,
        status="them",
        base_number=None,
        number=new.number,
        base_title=None,
        title=new.title,
        renumbered=False,
        similarity=0.0,
        lines=[LineChange(kind="them", before=None, after=line) for line in new.lines],
    )


def _removed(kind: SectionKind, base: _Part) -> SectionChange:
    return SectionChange(
        kind=kind,
        status="bo",
        base_number=base.number,
        number=None,
        base_title=base.title,
        title=None,
        renumbered=False,
        similarity=0.0,
        lines=[LineChange(kind="bo", before=line, after=None) for line in base.lines],
    )


def _ratio(a: Sequence[str], b: Sequence[str]) -> float:
    if not a and not b:
        return 1.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def _score(base: _Part, new: _Part, *, floor: float = 0.0) -> float:
    """Hai phần giống nhau tới đâu (0–1). Chắc chắn dưới `floor` thì trả 0 cho nhanh."""
    a, b = base.body_words, new.body_words
    if not (base.title_key and new.title_key):
        return _ratio(a, b)
    title = SequenceMatcher(None, base.title_key, new.title_key, autojunk=False).ratio()
    body = 0.0  # cả hai Điều không có câu nào: chỉ ghép khi giống hệt (bước 1 của _match)
    if a and b:
        matcher = SequenceMatcher(None, a, b, autojunk=False)
        # quick_ratio là cận trên của ratio: so trước để bỏ qua các cặp chắc chắn không ghép
        if BODY_WEIGHT * matcher.quick_ratio() + (1 - BODY_WEIGHT) * title < floor:
            return 0.0
        body = matcher.ratio()
    return BODY_WEIGHT * body + (1 - BODY_WEIGHT) * title


def _match(kind: SectionKind, base: list[_Part], new: list[_Part]) -> list[SectionChange]:
    """Ghép các Điều (hoặc phụ lục) của hai bản; trả về theo thứ tự bản mới, phần bị bỏ đặt ngay
    sau phần đứng trước nó ở bản cũ."""
    pairs: dict[int, tuple[int, float]] = {}  # vị trí ở bản mới → (vị trí ở bản cũ, điểm)
    used: set[int] = set()

    # 1. Giống hệt (kể cả khi mang số khác): ghép trước, ưu tiên cùng số
    identical: dict[tuple[str, tuple[str, ...]], list[int]] = defaultdict(list)
    for i, part in enumerate(base):
        identical[(part.title_key, part.keys)].append(i)
    for j, part in enumerate(new):
        free = [i for i in identical.get((part.title_key, part.keys), []) if i not in used]
        if free:
            i = next((i for i in free if base[i].number == part.number), free[0])
            pairs[j] = (i, 1.0)
            used.add(i)

    # 2. Còn lại: cặp giống nhau nhất trước; điểm ngang nhau thì cùng số, rồi gần vị trí cũ
    candidates: list[tuple[float, int, int, int, float]] = []
    for j, part in enumerate(new):
        if j in pairs:
            continue
        for i, old in enumerate(base):
            if i in used:
                continue
            score = _score(old, part, floor=MATCH_THRESHOLD)
            if score >= MATCH_THRESHOLD:
                bonus = SAME_NUMBER_BONUS if old.number == part.number else 0.0
                candidates.append((score + bonus, -abs(i - j), i, j, score))
    for _, _, i, j, score in sorted(candidates, reverse=True):
        if i not in used and j not in pairs:
            pairs[j] = (i, score)
            used.add(i)

    # 3. Thứ tự: theo bản mới; phần bị bỏ đi ngay sau phần đứng trước nó ở bản cũ
    new_of = {i: j for j, (i, _) in pairs.items()}
    removed_after: dict[int, list[int]] = defaultdict(list)  # vị trí ở bản mới (-1: đầu) → bỏ
    for i in range(len(base)):
        if i not in used:
            before = [k for k in new_of if k < i]
            removed_after[new_of[max(before)] if before else -1].append(i)
    out = [_removed(kind, base[i]) for i in removed_after[-1]]
    for j, part in enumerate(new):
        if j in pairs:
            i, score = pairs[j]
            out.append(_paired(kind, base[i], part, score))
        else:
            out.append(_added(kind, part))
        out += [_removed(kind, base[i]) for i in removed_after[j]]
    return out


def _line_changes(base: _Part, new: _Part) -> list[LineChange]:
    out: list[LineChange] = []
    matcher = SequenceMatcher(None, base.keys, new.keys, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            out += [
                LineChange(kind="giu", before=base.lines[i], after=new.lines[j])
                for i, j in zip(range(i1, i2), range(j1, j2), strict=True)
            ]
        elif tag == "delete":
            out += [LineChange(kind="bo", before=base.lines[i], after=None) for i in range(i1, i2)]
        elif tag == "insert":
            out += [LineChange(kind="them", before=None, after=new.lines[j]) for j in range(j1, j2)]
        else:
            out += _paired_lines(base, new, range(i1, i2), range(j1, j2))
    return out


def _paired_lines(base: _Part, new: _Part, old: range, fresh: range) -> list[LineChange]:
    """Một chỗ sửa nhiều đoạn: ghép đoạn cũ với đoạn mới giống nó nhất (giữ thứ tự); đoạn không
    ghép được là đoạn bị bỏ / đoạn thêm."""
    out: list[LineChange] = []
    j = fresh.start
    for i in old:
        best, best_score = None, LINE_THRESHOLD
        for k in range(j, fresh.stop):
            score = _ratio(base.words[i], new.words[k])
            if score >= best_score and (best is None or score > best_score):
                best, best_score = k, score
        if best is None:
            out.append(LineChange(kind="bo", before=base.lines[i], after=None))
            continue
        out += [LineChange(kind="them", before=None, after=new.lines[k]) for k in range(j, best)]
        out.append(LineChange(kind="sua", before=base.lines[i], after=new.lines[best]))
        j = best + 1
    out += [LineChange(kind="them", before=None, after=new.lines[k]) for k in range(j, fresh.stop)]
    return out


# --- Tóm tắt --------------------------------------------------------------------------------


def _and(items: Sequence[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} và {items[-1]}"


def _named(section: SectionChange, *, base: bool = False) -> str:
    number = section.base_number if base else section.number
    title = section.base_title if base else section.title
    if section.kind == "phu_luc":
        return title or f"phụ lục {(number or '').removeprefix('PL')}"
    return f"Điều {number}" + (f" ({title})" if title else "")


def _summary(sections: list[SectionChange]) -> list[str]:
    out: list[str] = []
    for section in sections:
        if section.kind == "mo_dau" and section.status != "giu_nguyen":
            out.append("Sửa phần mở đầu (căn cứ, tên hợp đồng, thông tin các bên).")

    articles = [s for s in sections if s.kind == "dieu"]
    if changed := [s for s in articles if s.status == "sua"]:
        names = [
            f"Điều {s.number}" + (f" (Điều {s.base_number} cũ)" if s.renumbered else "")
            for s in changed
        ]
        out.append(f"Sửa {len(changed)} Điều: {_and(names)}.")
    if added := [s for s in articles if s.status == "them"]:
        out.append(f"Thêm {len(added)} Điều: {_and([_named(s) for s in added])}.")
    if removed := [s for s in articles if s.status == "bo"]:
        names = [_named(s, base=True) for s in removed]
        out.append(f"Bỏ {len(removed)} Điều của bản cũ: {_and(names)}.")
    if renumbered := [s for s in articles if s.renumbered and s.status in ("sua", "giu_nguyen")]:
        out.append(f"Đánh số lại {len(renumbered)} Điều: {_and(_moves(renumbered))}.")

    appendices = [s for s in sections if s.kind == "phu_luc"]
    for status, verb in (("sua", "Sửa"), ("them", "Thêm"), ("bo", "Bỏ")):
        if picked := [s for s in appendices if s.status == status]:
            names = [_named(s, base=status == "bo") for s in picked]
            out.append(f"{verb} {len(picked)} phụ lục: {_and(names)}.")

    for section in sections:
        if section.kind == "ky_ten" and section.status != "giu_nguyen":
            out.append("Sửa phần ký tên.")
    return out or ["Nội dung hai phiên bản giống nhau."]


def _moves(sections: list[SectionChange]) -> list[str]:
    """ "3 → 4", gộp các Điều liền nhau cùng dịch một khoảng: "3–13 → 4–14"."""
    runs: list[list[SectionChange]] = []
    for s in sections:
        last = runs[-1][-1] if runs else None
        if (
            last is not None
            and _next(last.base_number, s.base_number)
            and _next(last.number, s.number)
        ):
            runs[-1].append(s)
        else:
            runs.append([s])
    return [
        f"{run[0].base_number} → {run[0].number}"
        if len(run) == 1
        else f"{run[0].base_number}–{run[-1].base_number} → {run[0].number}–{run[-1].number}"
        for run in runs
    ]


def _next(a: str | None, b: str | None) -> bool:
    return bool(a and b and a.isdigit() and b.isdigit() and int(b) == int(a) + 1)


def _warning(articles: list[SectionChange], base_count: int, new_count: int) -> str | None:
    total = max(base_count, new_count)
    matched = sum(s.status in ("sua", "giu_nguyen") for s in articles)
    if min(base_count, new_count) < 3 or matched >= LOW_MATCH_SHARE * total:
        return None
    return (
        f"Chỉ ghép được {matched}/{total} Điều giữa hai bản — kiểm tra lại đây có đúng là hai "
        "phiên bản của cùng một hợp đồng không."
    )
