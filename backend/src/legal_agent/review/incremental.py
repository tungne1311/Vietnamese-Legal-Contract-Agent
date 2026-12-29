"""Chỉ rà soát lại các phần đã đổi so với lần rà soát của bản trước (việc 5.2) — docs/rereview.md.

Phiên bản mới của một hợp đồng thường chỉ sửa vài Điều. Phần **không đổi** (thông tin các bên, Điều,
phụ lục có câu chữ giữ nguyên — đánh số lại vẫn tính là giữ nguyên) thì không hỏi LLM lại: chép đề
xuất của lần rà soát trước sang, kèm đoạn sửa (và quyết định của luật sư, ở review/runs.py). Phần
sửa / thêm được hỏi như thường; bước tóm tắt và câu hỏi "toàn bộ hợp đồng" chạy lại khi có gì đổi;
rủi ro "thiếu" và văn bản hết hiệu lực ở phần căn cứ (việc 5.4) luôn do code kiểm lại — đề xuất
y hệt lần trước thì chép đề xuất cũ để giữ quyết định của luật sư.

Rà soát cả hợp đồng (ghi lý do) khi kết quả cũ không còn dùng được:
- checklist / câu lệnh cho LLM / mô hình đã đổi từ lần trước (so `fingerprint`);
- loại hợp đồng, thương mại / dân sự, X là bên nào hoặc vai trò của X khác;
- bản mới bỏ Điều / phụ lục — câu trả lời ở các phần khác có thể đã dựa vào phần bị bỏ ("nội dung đó
  nằm ở Điều khác" là một cách trả lời "khong" của prompt).

Module này không đụng cơ sở dữ liệu: lần rà soát trước được nạp ở review/runs.py
(`previous_review`), hoặc dựng thẳng từ kết quả trong bộ nhớ khi đo (`legal-agent review
eval-rereview`).
"""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from legal_agent.compare import compare
from legal_agent.contract_reader.models import ParsedContract
from legal_agent.knowledge.models import ChecklistItem
from legal_agent.review.agent import Digest, Part, RuleCheck, contract_parts, quote_in
from legal_agent.review.agent import _norm as norm
from legal_agent.review.models import ArticleTypes, ContractProfile, Finding, ReviewResult

FullReason = Literal["checklist", "ho_so", "bo_phan"]


@dataclass(frozen=True)
class PreviousReview:
    """Lần rà soát xong của một bản trước, đủ để dùng lại kết quả cho phần không đổi."""

    run_id: int
    version_no: int
    contract: ParsedContract  # bản đã được rà soát (đã áp X là Bên nào nếu người dùng chỉ định)
    profile: ContractProfile
    articles: list[ArticleTypes]
    findings: list[tuple[int, Finding]]  # (mã đề xuất, đề xuất)
    digest: Digest | None
    rule_checks: list[RuleCheck]
    fingerprint: str | None  # None: lần rà soát chạy trước việc 5.2


@dataclass(frozen=True)
class Reuse:
    """Kế hoạch dùng lại kết quả của lần rà soát trước cho lần rà soát này."""

    base_run_id: int
    base_version_no: int
    parts_total: int
    # Rà soát cả hợp đồng: vì sao, và các phần gây ra (vd Điều bị bỏ) — chỉ số, không có nội dung
    full_reason: FullReason | None = None
    full_parts: tuple[str, ...] = ()
    # Phần dùng lại: nhãn ở bản mới → nhãn ở bản cũ (None: thông tin các bên)
    parts: dict[str | None, str | None] = field(default_factory=dict)
    everything: bool = False  # không phần nào đổi: dùng lại cả tóm tắt và câu hỏi toàn bộ HĐ
    findings: list[Finding] = field(default_factory=list)  # carried_from = mã đề xuất cũ
    missing: dict[str, Finding] = field(default_factory=dict)  # item "thiếu" → đề xuất cũ
    # dòng căn cứ → đề xuất cũ cho dòng đó, khi bước plan tìm lại đúng đề xuất ấy (việc 5.4)
    preamble: dict[str, Finding] = field(default_factory=dict)
    rule_checks: list[RuleCheck] = field(default_factory=list)
    digest: Digest | None = None  # chỉ khi everything

    @property
    def active(self) -> bool:
        return self.full_reason is None

    def carry(self, finding: Finding) -> Finding:
        """Đề xuất code tìm ở bước plan ("thiếu", phần căn cứ) → đề xuất cũ tương ứng, nếu có, để
        giữ đoạn sửa và quyết định của luật sư."""
        if finding.method == "missing":
            return self.missing.get(finding.item, finding)
        if finding.method == "can_cu":
            return self.preamble.get(finding.quote or "", finding)
        return finding

    def message(self) -> str | None:
        """Vì sao rà soát cả hợp đồng — câu hiển thị; None: có dùng lại."""
        since = f"lần rà soát phiên bản {self.base_version_no}"
        match self.full_reason:
            case "checklist":
                return f"Checklist hoặc cách hỏi LLM đã đổi từ {since}"
            case "ho_so":
                return f"Loại hợp đồng hoặc vai trò của Tập đoàn X khác {since}"
            case "bo_phan":
                return (
                    f"Bản mới bỏ {', '.join(self.full_parts)} so với phiên bản "
                    f"{self.base_version_no} — câu trả lời ở các phần khác có thể đã dựa vào "
                    "phần này"
                )
        return None

    def summary(self, questions_skipped: int = 0, questions_asked: int = 0) -> dict:
        """Ghi vào diagnostics["reuse"] và gửi về giao diện — chỉ số, không có nội dung hợp đồng."""
        return {
            "base_run_id": self.base_run_id,
            "base_version_no": self.base_version_no,
            "full_reason": self.full_reason,
            "full_parts": list(self.full_parts),
            "message": self.message(),
            "parts_total": self.parts_total,
            "parts_reused": len(self.parts),
            "reused_parts": list(self.parts),  # nhãn ở bản mới; None: thông tin các bên
            "everything": self.everything,
            "findings_carried": len(self.findings) + len(self.missing) + len(self.preamble),
            "questions_skipped": questions_skipped,
            "questions_asked": questions_asked,
        }


def _clean(text: str) -> str:
    return " ".join(text.split())


def _still_there(finding: Finding, text: str) -> bool:
    """Đoạn trích và câu cần thay của đề xuất cũ còn nguyên văn trong phần ở bản mới — khi duyệt,
    đoạn sửa được áp dụng bằng cách tìm đúng câu đó (review/apply.py)."""
    if finding.quote and not quote_in(finding.quote, text):
        return False
    proposal = finding.proposal
    return not (proposal and proposal.kind == "thay" and norm(proposal.before) not in norm(text))


def _same_finding(old: Finding, new: Finding) -> bool:
    """Đề xuất code tìm lại y hệt lần trước — cùng kết luận, lời giải thích, căn cứ, đoạn sửa."""
    fields = ("item", "outcome", "explanation", "quote", "legal_basis", "proposal")
    return all(getattr(old, name) == getattr(new, name) for name in fields)


def _where(label: str | None) -> str:
    if label is None:
        return "thông tin các bên"
    return f"Phụ lục {label[2:]}" if label.startswith("PL") else f"Điều {label}"


def plan_reuse(
    previous: PreviousReview,
    contract: ParsedContract,
    base: ReviewResult,
    parts: Sequence[Part],
    items: Sequence[ChecklistItem],
    fingerprint: str,
) -> Reuse:
    """Phần nào của `contract` dùng lại được kết quả của `previous`, đề xuất nào chép sang.

    `base`: Plan của bản mới (loại hợp đồng, loại điều khoản từng Điều, rủi ro "thiếu");
    `parts`: các phần sẽ rà soát (agent.prepare)."""
    reuse = Reuse(previous.run_id, previous.version_no, len(parts))
    if previous.fingerprint is None or previous.fingerprint != fingerprint:
        return _full(reuse, "checklist")
    old, new = previous.profile, base.profile
    if (old.contract_type, old.x_role, old.condition, previous.contract.x_party) != (
        new.contract_type,
        new.x_role,
        new.condition,
        contract.x_party,
    ):
        return _full(reuse, "ho_so")

    comparison = compare(previous.contract, contract)
    removed = [
        s
        for s in comparison.sections
        if s.kind in ("dieu", "phu_luc") and s.status == "bo" and s.base_number
    ]
    if removed:
        return _full(reuse, "bo_phan", tuple(_where(s.base_number) for s in removed))

    scope = {item.id: item.scope for item in items}
    # Đề xuất cũ theo phần: chỉ đề xuất của câu hỏi theo từng phần (không phải "thiếu" hay câu hỏi
    # toàn bộ hợp đồng — hai loại đó luôn chạy lại khi có gì đổi)
    by_part: dict[str | None, list[tuple[int, Finding]]] = defaultdict(list)
    whole: list[tuple[int, Finding]] = []
    missing: dict[str, tuple[int, Finding]] = {}
    preamble: dict[str, tuple[int, Finding]] = {}
    for finding_id, finding in previous.findings:
        if finding.method == "missing":
            missing.setdefault(finding.item, (finding_id, finding))
        elif finding.method == "can_cu":
            preamble.setdefault(finding.quote or "", (finding_id, finding))
        elif scope.get(finding.item) == "whole_contract":
            whole.append((finding_id, finding))
        else:
            by_part[finding.article].append((finding_id, finding))

    old_parts = {p.label: p for p in contract_parts(previous.contract)}
    old_types = {a.article: a.asked_types for a in previous.articles}
    new_types = {a.article: a.asked_types for a in base.articles}
    # Phần tương ứng ở bản cũ, khi câu chữ giữ nguyên (bỏ qua số khoản, khoảng trắng)
    same: dict[str | None, str | None] = {}
    if None in old_parts and any(p.label is None for p in parts):
        same[None] = None
    for section in comparison.sections:
        if section.kind in ("dieu", "phu_luc") and section.status == "giu_nguyen":
            same[section.number] = section.base_number

    reused: dict[str | None, str | None] = {}
    carried: list[Finding] = []
    for part in parts:
        if part.label not in same:
            continue
        old_label = same[part.label]
        old_part = old_parts.get(old_label)
        if old_part is None:
            continue
        if part.label is None:
            if _clean(old_part.text) != _clean(part.text):
                continue
        elif old_types.get(old_label) != new_types.get(part.label):
            continue  # xếp loại điều khoản khác → câu hỏi khác
        text = f"{part.heading}\n{part.text}"
        found = by_part.get(old_label, [])
        if not all(_still_there(f, text) for _, f in found):
            continue  # đoạn trích / câu cần thay cũ không còn nguyên văn (vd có số khoản)
        reused[part.label] = old_label
        carried += [
            f.model_copy(update={"article": part.label, "carried_from": finding_id})
            for finding_id, f in found
        ]

    everything = len(reused) == len(parts) and all(
        s.status == "giu_nguyen" for s in comparison.sections
    )
    renumber = {old_label: label for label, old_label in reused.items()}
    if everything:
        carried += [
            f.model_copy(
                update={"article": renumber.get(f.article, f.article), "carried_from": finding_id}
            )
            for finding_id, f in whole
        ]
    wanted = {f.item for f in base.findings if f.method == "missing"}
    fresh = {f.quote or "": f for f in base.findings if f.method == "can_cu"}
    return Reuse(
        previous.run_id,
        previous.version_no,
        len(parts),
        parts=reused,
        everything=everything,
        findings=carried,
        missing={
            item: f.model_copy(update={"carried_from": finding_id})
            for item, (finding_id, f) in missing.items()
            if item in wanted
        },
        preamble={
            line: f.model_copy(update={"carried_from": finding_id})
            for line, (finding_id, f) in preamble.items()
            if line in fresh and _same_finding(f, fresh[line])
        },
        rule_checks=[
            c.model_copy(update={"article": renumber[c.article]})
            for c in previous.rule_checks
            if c.article in renumber and c.outcome is not None
        ],
        digest=previous.digest if everything else None,
    )


def _full(reuse: Reuse, reason: FullReason, parts: tuple[str, ...] = ()) -> Reuse:
    return Reuse(
        reuse.base_run_id, reuse.base_version_no, reuse.parts_total, reason, full_parts=parts
    )
