"""Văn bản hết hiệu lực ở phần "Căn cứ" của hợp đồng (việc 5.4) — docs/legal-bases.md.

Đọc các dòng "Căn cứ …", tìm văn bản pháp luật được viện dẫn (theo số hiệu, hoặc theo tên + năm với
Bộ luật / Luật / Pháp lệnh) rồi tra danh mục cited_laws.yaml + tình trạng lấy từ vbpl.vn
(knowledge/cited.py):

- văn bản đã hết hiệu lực → rủi ro của item `can_cu`, căn cứ là câu bãi bỏ trong kho luật (nếu có),
  đoạn sửa thay bằng văn bản đang áp dụng;
- số hiệu là của văn bản khác tên → cần xem xét;
- văn bản nhà nước không có trong danh mục, hoặc không ghi số hiệu / năm → không kết luận, chỉ liệt
  kê (`LegalBasis`) để luật sư biết phần căn cứ đã được kiểm những gì.

Không gọi LLM; chạy ở bước plan cùng rủi ro "thiếu". Văn bản nội bộ (nội quy, nghị quyết hội đồng
quản trị, hợp đồng trước…) không phải văn bản pháp luật nên bỏ qua.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.contract_reader.structure import BASIS_WORD
from legal_agent.knowledge.cited import CitedDoc, CitedLawIndex, name_key, number_key
from legal_agent.knowledge.models import NAMED_TYPES, ChecklistItem
from legal_agent.legal_corpus.citations import CitationError, LegalRef
from legal_agent.review.checks import applies
from legal_agent.review.models import (
    PREAMBLE,
    BasisStatus,
    ContractProfile,
    Finding,
    LegalBasis,
    Proposal,
)

# Loại văn bản viết hoa chữ đầu ("Luật", không phải "pháp luật"); "Bộ luật" thử trước "Luật"
_TYPE_RE = re.compile(
    r"(?<!\w)(?:Bộ\s+[Ll]uật|BỘ\s+LUẬT|Luật|LUẬT|Pháp\s+lệnh|PHÁP\s+LỆNH|Nghị\s+định|NGHỊ\s+ĐỊNH"
    r"|Nghị\s+quyết|NGHỊ\s+QUYẾT|Thông\s+tư(?:\s+liên\s+tịch)?|THÔNG\s+TƯ(?:\s+LIÊN\s+TỊCH)?"
    r"|Quyết\s+định|QUYẾT\s+ĐỊNH)(?!\w)"
)
# Một văn bản mới chỉ bắt đầu sau "Căn cứ" (kể cả OCR đọc sai: "Cân cử"), dấu phẩy, "và"… — "… của
# Bộ luật Lao động" trong trích yếu của Nghị định không phải văn bản thứ hai
_STARTER_RE = re.compile(rf"(?:^|(?i:{BASIS_WORD})|[Xx]ét|[,;:(–—-]|\bvà|\bhoặc|\bcùng)\s*$")
_NUMBER_RE = re.compile(
    r"(?<![\w/])(?:\d{1,4}[a-zA-Z]?\s*/\s*(?:19|20)\d{2}\s*/\s*[A-ZĐa-zđ][A-ZĐa-zđ0-9]*"
    r"(?:\s*[-–]\s*[A-ZĐa-zđ0-9]+)*"
    r"|\d{1,4}\s*[-–]?\s*L\s*/\s*CTN|\d{1,4}\s*-\s*LCT\s*/\s*HĐNN\s*\d+)"
)
# Văn bản của cơ quan nhà nước (theo đuôi số hiệu) — "12/2026/NQ-HĐQT" của công ty thì bỏ qua
_STATE_RE = re.compile(
    r"(?:/(?:QH\d+|PL-UBTVQH\d+|NQ-UBTVQH\d+|ND-CP|NQ-CP|NQ-HDTP|QD-TTG|TT-[A-Z]+|TTLT-[A-Z-]+)"
    r"|L/CTN|LCT/HDNN\d+)$"
)
_NAME_END_RE = re.compile(
    r"\s+số\b|\s*\d|\s+năm\b|\s+ngày\b|\s*[(,;:]|\s+(?:của|đã|được|hiện\s+hành|và|sửa\s+đổi)\b"
)
_YEAR_RES = (
    re.compile(r"^\s*((?:19|20)\d{2})\b"),  # "Luật Thương mại 2005"
    re.compile(r"\bnăm\s+((?:19|20)\d{2})\b"),
    re.compile(
        r"\bngày\s+\d{1,2}\s*(?:[/.-]|tháng)\s*\d{1,2}\s*(?:[/.-]|năm)\s*((?:19|20)\d{2})\b"
    ),
)
# Đuôi chung của một dòng căn cứ — không thuộc văn bản nào: "và các văn bản sửa đổi, bổ sung"
_TAIL_RE = re.compile(
    r"\s*(?:[,;]\s*)?(?:và\s+)?(?:các\s+)?văn\s+bản\s+(?:sửa\s+đổi|hướng\s+dẫn|quy\s+định|liên\s+quan"
    r"|pháp\s+luật|khác|có\s+liên\s+quan)",
    re.IGNORECASE,
)
_TRAILING_RE = re.compile(r"(?:[\s,;.:]|\b(?:và|hoặc|cùng)\b)+$")

REPLACE_NOTE = (
    "Thay văn bản đã hết hiệu lực bằng văn bản đang áp dụng. Giữ văn bản cũ nếu hợp đồng cố ý "
    "viện dẫn nó (vd giao dịch xác lập trước ngày văn bản mới có hiệu lực)."
)


@dataclass(frozen=True)
class Reference:
    """Một văn bản được viện dẫn trong một dòng căn cứ."""

    start: int  # vị trí trong dòng [start, end) — để thay khi viết đoạn sửa
    end: int
    text: str  # như hợp đồng ghi
    name: str  # tên kèm loại ("Bộ luật Dân sự"); chỉ loại ("Luật") nếu không ghi tên
    number: str | None
    year: int | None
    doc: CitedDoc | None
    status: BasisStatus


def find_references(line: str, index: CitedLawIndex) -> list[Reference]:
    """Các văn bản pháp luật được viện dẫn trong một dòng căn cứ, theo thứ tự trong dòng."""
    starts = [m for m in _TYPE_RE.finditer(line) if _STARTER_RE.search(line[: m.start()])]
    refs: list[Reference] = []
    for i, match in enumerate(starts):
        end = starts[i + 1].start() if i + 1 < len(starts) else len(line)
        span = line[match.start() : end]
        semicolon = span.find(";")
        if semicolon >= 0:
            span = span[:semicolon]
        tail = _TAIL_RE.search(span)
        if tail:
            span = span[: tail.start()]
        span = _TRAILING_RE.sub("", span)
        ref = _reference(match, span, index)
        if ref is not None:
            refs.append(ref)
    return refs


def _reference(match: re.Match[str], span: str, index: CitedLawIndex) -> Reference | None:
    doc_type = " ".join(match.group(0).split())
    named = doc_type.lower() in {t.lower() for t in NAMED_TYPES}
    after_type = span[len(match.group(0)) :]
    cut = _NAME_END_RE.search(after_type)
    title = " ".join((after_type[: cut.start()] if cut else after_type).split())
    name = f"{doc_type} {title}".strip() if named else doc_type
    found = _NUMBER_RE.search(span)
    number = "".join(found.group(0).split()) if found else None

    year = None
    if number is None:
        rest = after_type[cut.start() :] if cut else ""
        for pattern in _YEAR_RES:
            hit = pattern.search(rest)
            if hit:
                year = int(hit.group(1))
                break

    doc: CitedDoc | None
    status: BasisStatus
    if number is not None:
        doc = index.by_number(number)
        if doc is None:
            if not _STATE_RE.search(number_key(number)):
                return None  # văn bản nội bộ, hợp đồng khác…
            status = "chua_co"
        elif named and title and name_key(name) != name_key(doc.law.name):
            status = "sai_so_hieu"
        else:
            status = _status(doc)
    elif named and title:
        doc = index.by_name(name, year) if year else None
        status = _status(doc) if doc else ("chua_co" if year else "khong_ro")
    else:
        return None  # "Nghị định của Chính phủ …" không số: không tra được
    start = match.start()
    return Reference(start, start + len(span), span, name, number, year, doc, status)


def _status(doc: CitedDoc) -> BasisStatus:
    if doc.expired:
        return "het_hieu_luc"
    if doc.vbpl is not None and doc.vbpl.legal_force == "PartiallyInForce":
        return "het_hieu_luc_mot_phan"
    return "con_hieu_luc"


def check_legal_bases(
    contract: ParsedContract,
    profile: ContractProfile,
    items: Sequence[ChecklistItem],
    index: CitedLawIndex,
) -> tuple[list[Finding], list[LegalBasis]]:
    """Đề xuất cho phần "Căn cứ" (một đề xuất mỗi dòng có vấn đề) và danh sách văn bản đã kiểm."""
    if not index:
        return [], []
    by_line = [(line, find_references(line, index)) for line in contract.preamble]
    bases: list[LegalBasis] = []
    for _, refs in by_line:
        for ref in refs:
            basis = _basis(ref, index)
            if basis not in bases:
                bases.append(basis)

    item = next((i for i in items if i.check_method == "can_cu" and applies(i, profile)), None)
    if item is None:
        return [], bases
    cited = {ref.doc.code for _, refs in by_line for ref in refs if ref.doc is not None}
    findings: list[Finding] = []
    for line, refs in by_line:
        expired = [r for r in refs if r.status == "het_hieu_luc"]
        wrong = [r for r in refs if r.status == "sai_so_hieu"]
        if expired:
            findings.append(_expired_finding(item, line, expired, cited, index))
        elif wrong:
            findings.append(_wrong_number_finding(item, line, wrong))
    return findings, bases


def _basis(ref: Reference, index: CitedLawIndex) -> LegalBasis:
    replacement = index.replacement(ref.doc) if ref.doc and ref.status == "het_hieu_luc" else None
    return LegalBasis(
        text=ref.text,
        status=ref.status,
        code=ref.doc.code if ref.doc else None,
        label=ref.doc.label if ref.doc else None,
        replaced_by=replacement.label if replacement else None,
    )


def _ref_label(ref: str, index: CitedLawIndex) -> str:
    """ "BLDS2015#D689" → "Điều 689 Bộ luật Dân sự số 91/2015/QH13"."""
    try:
        parsed = LegalRef.parse(ref)
    except CitationError:
        return ref
    where = str(parsed).removesuffix(f" ({parsed.code})")
    doc = index.docs.get(parsed.code)
    return f"{where} {doc.label}" if doc else where


def _expired_sentence(ref: Reference, index: CitedLawIndex) -> str:
    doc = ref.doc
    assert doc is not None
    law = doc.law
    checked = f"{doc.checked(index.checked):%d/%m/%Y}"
    if law.ended_by:
        since = f" từ ngày {law.ended_on:%d/%m/%Y}" if law.ended_on else ""
        sentence = f"{doc.label} đã hết hiệu lực{since} ({_ref_label(law.ended_by, index)})."
        if doc.vbpl is not None and not doc.vbpl_expired:
            sentence += f" vbpl.vn ({checked}) vẫn ghi “{doc.vbpl.legal_force_vi}” — chưa cập nhật."
    else:
        force = doc.vbpl.legal_force_vi if doc.vbpl else "Hết hiệu lực"
        sentence = f"{doc.label} đã hết hiệu lực (vbpl.vn, {checked}: “{force}”)."
    replacement = index.replacement(doc)
    if replacement is not None:
        sentence += f" Văn bản đang áp dụng: {replacement.label}."
    return sentence


def _expired_finding(
    item: ChecklistItem,
    line: str,
    refs: list[Reference],
    cited: set[str],
    index: CitedLawIndex,
) -> Finding:
    sentences = [_expired_sentence(ref, index) for ref in refs]
    replacements = [index.replacement(ref.doc) for ref in refs if ref.doc is not None]
    proposal = None
    if all(r is not None for r in replacements):
        already = [r for r in replacements if r is not None and r.code in cited]
        if already:
            sentences.append(
                f"Phần căn cứ đã có {', '.join(r.label for r in already)}: nên bỏ văn bản cũ."
            )
        else:
            after = line
            for ref, new in sorted(
                zip(refs, replacements, strict=True), key=lambda pair: -pair[0].start
            ):
                assert new is not None
                after = after[: ref.start] + new.cite_as + after[ref.end :]
            proposal = Proposal(kind="thay", before=line, after=after, note=REPLACE_NOTE)
    legal_basis = list(
        dict.fromkeys(r.doc.law.ended_by for r in refs if r.doc and r.doc.law.ended_by)
    )
    return Finding(
        item=item.id,
        article=PREAMBLE,
        outcome="finding",
        explanation=" ".join(sentences),
        method="can_cu",
        severity=item.severity,
        risk_kind=item.risk_kind,
        quote=line,
        legal_basis=legal_basis,
        fix=item.fix,
        proposal=proposal,
    )


def _wrong_number_finding(item: ChecklistItem, line: str, refs: list[Reference]) -> Finding:
    sentences = []
    for ref in refs:
        assert ref.doc is not None and ref.number is not None
        sentences.append(
            f"Số hiệu {ref.number} là của {ref.doc.label}, nhưng phần căn cứ ghi “{ref.name}”."
        )
    sentences.append("Kiểm lại tên hoặc số hiệu văn bản.")
    return Finding(
        item=item.id,
        article=PREAMBLE,
        outcome="needs_review",
        explanation=" ".join(sentences),
        method="can_cu",
        severity=item.severity,
        risk_kind=item.risk_kind,
        quote=line,
        fix=item.fix,
    )
