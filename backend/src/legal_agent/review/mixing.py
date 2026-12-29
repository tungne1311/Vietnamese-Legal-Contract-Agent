"""Bộ "trộn khoản" (việc 5.6): đo xem rủi ro nằm lẫn ở Điều khác loại có còn được hỏi không.

Hợp đồng thật hay để một khoản ở Điều khác chủ đề (khoản thanh toán trong "Điều khoản thi hành",
cam kết sở hữu trí tuệ trong "Quyền và nghĩa vụ"). Hợp đồng thử thì gọn gàng: mọi rủi ro LLM đều
nằm ở Điều đúng loại. Để đo, lấy từng rủi ro có đoạn trích trong hợp đồng thử, chuyển nguyên khoản
chứa nó sang một Điều khác (đánh số lại cho khớp Điều mới), rồi xem item của rủi ro đó có được hỏi
ở Điều mới không. Hai kiểu Điều nhận:

    chung      Điều "chứa đủ thứ": điều khoản chung / thi hành, hoặc quyền và nghĩa vụ
    khac_loai  một Điều khác chủ đề (không phải loại của item, không "chứa đủ thứ", không phải
               định nghĩa), chọn theo SHA-256 — không chọn tay

Bỏ qua: khoản là cả Điều (chuyển đi thì thành Điều sai tên — việc khác), không thấy đoạn trích.
Không gọi LLM.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from legal_agent.contract_reader.models import ParsedArticle, ParsedContract
from legal_agent.contract_reader.structure import build_article, strip_clause_marker
from legal_agent.contracts.models import ContractDoc
from legal_agent.knowledge.models import ChecklistItem

CATCH_ALL = frozenset({"quyen_nghia_vu", "dieu_khoan_cuoi"})
QUOTE_PREFIX = 60  # so phần đầu đoạn trích — đủ để nhận ra, không lệ thuộc dấu câu cuối câu
_WS_RE = re.compile(r"\s+")
_DOTTED_RE = re.compile(r"^\d+\.\d+")

Scenario = Literal["chung", "khac_loai"]


@dataclass(frozen=True)
class MixedCase:
    doc_id: str
    item: str
    clause_type: str  # loại điều khoản của item — phải được hỏi ở Điều nhận
    source_article: str  # Điều có khoản chứa rủi ro
    host_article: str  # Điều nhận khoản đó
    scenario: Scenario
    contract: ParsedContract  # hợp đồng sau khi chuyển khoản


def _clean(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def clause_line_groups(lines: Sequence[str]) -> list[list[int]]:
    """Chỉ số các đoạn thuộc từng khoản, theo đúng cách bộ đọc xếp khoản / điểm."""
    groups: list[list[int]] = []
    for index in range(len(lines)):
        count = len(build_article("", "", lines[: index + 1]).clauses)
        if count > len(groups):
            groups.append([])
        groups[-1].append(index)
    return groups


def renumbered(host: ParsedArticle, moved: Sequence[str]) -> list[str]:
    """Khoản chuyển sang Điều nhận, đánh số tiếp theo kiểu của Điều nhận ("12.5." hoặc "5.")."""
    numbered = [c for c in host.clauses if c.label]
    first = strip_clause_marker(moved[0])
    if numbered and _DOTTED_RE.match(numbered[0].marker or ""):
        first = f"{host.number}.{len(numbered) + 1}. {first}"
    elif numbered:
        first = f"{len(numbered) + 1}. {first}"
    return [first, *moved[1:]]


def mixed_cases(
    doc: ContractDoc, contract: ParsedContract, items: Sequence[ChecklistItem]
) -> tuple[list[MixedCase], Counter[str]]:
    """Các ca trộn khoản của một hợp đồng thử (đã đọc từ file), kèm số ca bỏ qua theo lý do."""
    by_id = {i.id: i for i in items}
    articles = {a.number: a for a in contract.articles}
    labels = {a.number: set(a.clause_types) for a in doc.articles}
    cases: list[MixedCase] = []
    skipped: Counter[str] = Counter()
    for expected in doc.expected:
        item = by_id[expected.item]
        if item.check_method not in ("llm", "rule") or item.scope != "clause":
            continue
        if item.clause_type == "chu_the" or expected.article is None or not expected.quote:
            continue
        source = articles.get(expected.article)
        if source is None:
            skipped["không có Điều"] += 1
            continue
        quote = _clean(expected.quote)[:QUOTE_PREFIX]
        hit = next((i for i, line in enumerate(source.lines) if quote in _clean(line)), None)
        if hit is None:
            skipped["không thấy đoạn trích"] += 1
            continue
        group = next(g for g in clause_line_groups(source.lines) if hit in g)
        if len(group) == len(source.lines):
            skipped["khoản là cả Điều"] += 1
            continue
        moved = [source.lines[i] for i in group]
        rest = [line for i, line in enumerate(source.lines) if i not in group]
        target = item.clause_type
        others = {n: t for n, t in labels.items() if n != source.number and t}
        general = sorted(
            (n for n, t in others.items() if t <= CATCH_ALL),
            key=lambda n: "dieu_khoan_cuoi" not in labels[n],
        )
        unrelated = [n for n, t in others.items() if not t & ({target, "dinh_nghia"} | CATCH_ALL)]
        hosts: list[tuple[Scenario, str]] = []
        if general:
            hosts.append(("chung", general[0]))
        if unrelated:
            key = f"{doc.id}{expected.item}{source.number}".encode()
            pick = int(hashlib.sha256(key).hexdigest(), 16) % len(unrelated)
            hosts.append(("khac_loai", unrelated[pick]))
        for scenario, number in hosts:
            host = articles[number]
            new_source = build_article(source.number, source.title, rest, source.tables)
            new_host = build_article(
                host.number, host.title, [*host.lines, *renumbered(host, moved)], host.tables
            )
            changed = {source.number: new_source, number: new_host}
            mixed = contract.model_copy(
                update={"articles": [changed.get(a.number, a) for a in contract.articles]}
            )
            cases.append(
                MixedCase(doc.id, expected.item, target, source.number, number, scenario, mixed)
            )
    return cases, skipped
