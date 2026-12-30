"""Rủi ro ngoài checklist (việc 5.5) — docs/open-issues.md.

Checklist chỉ hỏi những rủi ro X đã biết trước. Bước này tìm phần còn lại, qua ba bước:

1. explore — LLM đọc từng nhóm Điều / phụ lục (≤ EXPLORE_CHUNK_CHARS ký tự, các nhóm chạy song
   song) kèm các câu checklist đã hỏi ở từng phần, rồi nêu tối đa MAX_ISSUES vấn đề pháp lý mà
   checklist chưa hỏi: đoạn trích nguyên văn, lý do, và một CÂU HỎI PHÁP LÝ viết bằng ngôn ngữ của
   luật. Code kiểm đoạn trích (phải có nguyên văn trong hợp đồng) và bỏ vấn đề trùng đoạn với một
   đề xuất đã có.
2. search — tìm điều luật bằng câu hỏi pháp lý đó (hybrid, lọc theo loại hợp đồng). Hợp đồng và
   luật viết khác nhau ("Bên B được điều chỉnh giá" ↔ "sửa đổi hợp đồng"): tìm bằng nguyên văn
   điều khoản trượt nhiều hơn hẳn (docs/retrieval.md).
3. judge — mỗi vấn đề một lần gọi: LLM đọc nguyên văn các điều luật tìm được và chỉ giữ vấn đề có
   căn cứ trong số đó. Căn cứ là mã trong kho luật (vd "BLDS2015#D421.1"), code kiểm có trong kho;
   nguyên văn hiển thị cho luật sư lấy từ kho, không do LLM viết.

Kết quả luôn là "cần xem xét" (needs_review) của item check_method `ngoai_checklist` (NC-01 trong
checklist). Mức độ lấy từ checklist; không viết đoạn sửa riêng vì chưa có hướng sửa nào được X
duyệt cho rủi ro đó.
"""

import hashlib
import json
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

from pydantic import BaseModel, Field

from legal_agent.knowledge.models import ChecklistItem
from legal_agent.legal_corpus.citations import CitationError
from legal_agent.legal_corpus.models import LegalChunk
from legal_agent.llm import LlmError, StructuredLlm
from legal_agent.llm.redact import PLACEHOLDER_RE
from legal_agent.review.agent import (
    _COMMON_RULES,
    LegalTexts,
    Part,
    Rejected,
    fenced_part,
    quote_in,
)
from legal_agent.review.injection import SUMMARY_TAG, fence, suspicious_reason
from legal_agent.review.models import Finding

if TYPE_CHECKING:
    from legal_agent.retrieval.index import LegalRetriever
    from legal_agent.review.agent import _Redaction, _Task

METHOD = "ngoai_checklist"  # check_method của item rủi ro ngoài checklist
EXPLORE_CHUNK_CHARS = 12_000  # mỗi lần gọi explore đọc ngần này ký tự hợp đồng (vài Điều)
MAX_ISSUES = 4  # vấn đề tối đa cho mỗi lần gọi explore
# Điều luật đưa cho bước judge, mỗi vấn đề. Đo 30/12/2026 (docs/open-issues.md): tìm bằng câu hỏi
# pháp lý LLM viết, căn cứ đúng nằm trong top 5 ở 79,7% rủi ro của phần tune, top 8 ở 87,0% —
# bằng cách tìm "biết trước câu hỏi checklist". LLM ở bước judge đọc cả 8 nên không cần reranker.
LAW_HITS = 8
LAW_TEXT_CHARS = 2_000  # nguyên văn mỗi điều luật (chunk dài nhất của kho đúng 2.000 ký tự)
MIN_QUESTION_CHARS = 15
_ARTICLE_RE = re.compile(r"^(?:điều\s+)?(\d+[a-zđ]?)\.?$", re.IGNORECASE)
_APPENDIX_RE = re.compile(r"^(?:phụ lục|pl)\s*(\d+)$", re.IGNORECASE)
_CLAUSE_RE = re.compile(r"^(?:khoản\s+)?(\d+[a-zđ]?)\.?$", re.IGNORECASE)

RiskKind = Literal["trai_luat", "bat_loi", "mo_ho", "kho_thuc_thi"]


class LawSearch(Protocol):
    """Tìm điều luật cho một câu hỏi pháp lý — chỉ chunk là Điều (có số Điều để trích dẫn)."""

    def find(self, query: str, contract_type: str | None, limit: int) -> list[LegalChunk]: ...


class RetrieverLawSearch:
    """LawSearch trên kho luật trong Qdrant (chạy riêng hoặc trong bộ nhớ): hybrid, lọc theo loại
    hợp đồng."""

    def __init__(self, retriever: "LegalRetriever") -> None:
        self._retriever = retriever

    def find(self, query: str, contract_type: str | None, limit: int) -> list[LegalChunk]:
        hits = self._retriever.search(
            query,
            mode="hybrid",
            limit=limit * 2,  # phụ lục của Nghị định không trích dẫn theo Điều được → bỏ
            contract_types=[contract_type] if contract_type else None,
        )
        return [h.chunk for h in hits if h.chunk.kind == "dieu" and h.chunk.article][:limit]


# --- Schema LLM trả về --------------------------------------------------------------


class OpenIssue(BaseModel):
    article: str = Field(description="Số Điều chứa đoạn trích (vd '7'), 'PL1' cho phụ lục 1")
    quote: str = Field(description="NGUYÊN VĂN đoạn ngắn nhất thể hiện vấn đề")
    concern: str = Field(description="1–2 câu: vì sao đoạn này có thể trái luật hoặc bất lợi cho X")
    question: str = Field(description="Câu hỏi pháp lý để tra luật")


class OpenIssues(BaseModel):
    issues: list[OpenIssue]


class LegalQuestion(BaseModel):
    """Câu hỏi pháp lý cho một đoạn đã biết là có vấn đề — chỉ dùng khi đo truy hồi."""

    concern: str = Field(description="1–2 câu: vì sao đoạn này có thể trái luật hoặc bất lợi cho X")
    question: str = Field(description="Câu hỏi pháp lý để tra luật")


class LawPick(BaseModel):
    number: int = Field(description="Số thứ tự của điều luật trong danh sách ([1] → 1)")
    clause: str | None = Field(
        description="Số khoản áp dụng trong Điều đó (vd '2') nếu xác định được; null: cả Điều"
    )


class IssueVerdict(BaseModel):
    reasoning: str = Field(description="1–3 câu: điều luật nào liên quan, hợp đồng khớp hay lệch")
    verdict: Literal["can_xem_xet", "khong"]
    basis: list[LawPick]
    risk_kind: RiskKind
    explanation: str = Field(description="2–3 câu cho luật sư")


# --- Prompt -------------------------------------------------------------------------

QUESTION_RULE = """\
câu hỏi để tra luật, viết như khi hỏi một luật sư: ai (bên bán, bên mua, bên cung ứng dịch vụ, \
bên thuê dịch vụ, người lao động, người sử dụng lao động…) có được làm gì, phải làm gì, giới hạn \
bao nhiêu, với điều kiện gì theo quy định pháp luật. Dùng thuật ngữ của văn bản luật (vd "đơn \
phương chấm dứt", "phạt vi phạm", "bồi thường thiệt hại", "thời hiệu", "miễn trách nhiệm") thay \
cho cách gọi riêng của hợp đồng. Không dùng tên riêng, ký hiệu trong ngoặc vuông hay số Điều của \
hợp đồng."""

_EXPLORE_SYSTEM = """\
Bạn hỗ trợ Phòng Pháp chế của Tập đoàn X (gọi tắt là X) rà soát hợp đồng. Checklist rủi ro của X \
đã được hỏi riêng cho từng Điều; việc của bạn là tìm vấn đề pháp lý mà checklist CHƯA hỏi. Kết \
quả chỉ là gợi ý: hệ thống sẽ tra luật cho từng vấn đề, rồi luật sư xem và quyết định.

Mỗi lần bạn nhận: bối cảnh của một hợp đồng, một số Điều hoặc phụ lục, và với mỗi phần là danh \
sách câu hỏi checklist đã hỏi ở phần đó.

Trả về `issues`: tối đa {max_issues} vấn đề cho cả lần gửi, quan trọng nhất trước. Chỉ nêu khi \
câu chữ của hợp đồng:
- có thể trái quy định bắt buộc của pháp luật Việt Nam (vượt mức luật cho phép, tước quyền mà luật \
bảo đảm, thỏa thuận mà luật cấm…); hoặc
- đặt X vào thế bất lợi rõ rệt so với quy định của luật (X gánh nghĩa vụ hoặc rủi ro mà luật không \
bắt X gánh, X mất quyền mà luật cho X); hoặc
- mơ hồ tới mức khó thực thi hoặc dễ tranh chấp về quyền, nghĩa vụ chính.
Không nêu:
- vấn đề mà một câu hỏi checklist đã hỏi ở phần đó hoặc cho toàn bộ hợp đồng, kể cả khi bạn diễn \
đạt khác;
- câu chữ thông thường, cân bằng giữa hai bên, hay chỉ "chưa tối ưu" về cách viết;
- việc hợp đồng thiếu một điều khoản (đã được kiểm riêng); ô để trống của mẫu.
Không có vấn đề nào thì trả danh sách rỗng — đó là kết quả bình thường với hợp đồng được soạn kỹ.

Mỗi vấn đề:
- article: số Điều (vd '7') hoặc 'PL1' — của phần chứa đoạn trích.
- quote: chép NGUYÊN VĂN đoạn ngắn nhất (thường là một câu) thể hiện vấn đề.
- concern: 1–2 câu, nêu cụ thể (bên nào, con số nào, vì sao bất lợi cho X hoặc trái luật).
- question: {question_rule}

{rules}"""

_REWRITE_SYSTEM = """\
Bạn hỗ trợ Phòng Pháp chế của Tập đoàn X (gọi tắt là X) rà soát hợp đồng. Bạn nhận bối cảnh của \
một hợp đồng, một Điều của hợp đồng và một đoạn trong Điều đó có thể có vấn đề pháp lý.

Trả về:
- concern: 1–2 câu, nêu cụ thể (bên nào, con số nào, vì sao bất lợi cho X hoặc trái luật).
- question: {question_rule}

{rules}"""

_JUDGE_SYSTEM = """\
Bạn hỗ trợ Phòng Pháp chế của Tập đoàn X (gọi tắt là X) đối chiếu MỘT vấn đề trong hợp đồng với \
điều luật. Bạn nhận: bối cảnh hợp đồng, phần hợp đồng chứa vấn đề, vấn đề (đoạn trích, lý do, câu \
hỏi pháp lý) và một số điều luật tìm được trong kho luật, đánh số [1], [2]… Kết quả là ĐỀ XUẤT \
"cần xem xét" để luật sư quyết định; bạn không đưa ra ý kiến pháp lý cuối cùng.

Trả về:
- reasoning: 1–3 câu — điều luật nào liên quan, nó quy định gì, câu chữ hợp đồng khớp hay lệch.
- verdict = "can_xem_xet" khi ít nhất một điều luật trong danh sách liên quan TRỰC TIẾP tới vấn đề \
và cho thấy câu chữ của hợp đồng có thể trái quy định đó, hoặc bất lợi cho X so với quy định đó.
- verdict = "khong" khi không điều luật nào trong danh sách liên quan trực tiếp (chỉ cùng chủ đề \
chung chung); khi luật để các bên tự thỏa thuận và câu chữ không bất lợi rõ rệt cho X; hoặc khi \
vấn đề không thật sự có trong câu chữ của hợp đồng.
- basis: điều luật làm căn cứ, CHỈ chọn trong danh sách được đưa, theo số thứ tự; clause là số \
khoản áp dụng trong Điều đó nếu xác định được, không thì null. verdict = "khong" thì để rỗng. \
Không dùng điều luật nào ngoài danh sách, kể cả khi bạn nhớ có điều luật phù hợp hơn.
- risk_kind: trai_luat (có thể trái quy định bắt buộc của luật), bat_loi (hợp pháp nhưng bất lợi \
cho X), mo_ho (mơ hồ, dễ tranh chấp), kho_thuc_thi (khó thực thi khi có tranh chấp).
- explanation: 2–3 câu cho luật sư: hợp đồng quy định gì, điều luật quy định gì, vì sao cần xem \
xét. Viết như một gợi ý, không khẳng định chắc chắn.

{rules}"""


def build_explore_system() -> str:
    return _EXPLORE_SYSTEM.format(
        max_issues=MAX_ISSUES, question_rule=QUESTION_RULE, rules=_COMMON_RULES
    )


def build_rewrite_system() -> str:
    return _REWRITE_SYSTEM.format(question_rule=QUESTION_RULE, rules=_COMMON_RULES)


def build_judge_system() -> str:
    return _JUDGE_SYSTEM.format(rules=_COMMON_RULES)


def search_query(question: str) -> str:
    """Câu hỏi pháp lý → câu tìm: bỏ ký hiệu ẩn danh, gộp khoảng trắng."""
    # ký hiệu ẩn danh ([BÊN_A_TÊN], [SỐ_1]…) không có trong luật
    return " ".join(PLACEHOLDER_RE.sub(" ", question).split())


def law_ref(chunk: LegalChunk, clause: str | None, legal: LegalTexts) -> str | None:
    """Mã căn cứ cho một chunk của kho luật: "MÃ#D<điều>[.<khoản>]", phải trích được nguyên văn.

    clause: số khoản LLM chọn — chỉ nhận khi nằm trong chunk (chunk chỉ gồm một số khoản của Điều)
    và có trong kho; không thì lấy cả Điều (hoặc khoản duy nhất của chunk)."""
    base = f"{chunk.code}#D{chunk.article}"
    wanted = []
    match = _CLAUSE_RE.match((clause or "").strip())
    if match and (not chunk.clauses or match.group(1) in chunk.clauses):
        wanted.append(f"{base}.{match.group(1)}")
    wanted.append(f"{base}.{chunk.clauses[0]}" if len(chunk.clauses) == 1 else base)
    for ref in wanted:
        try:
            legal.cite(ref)
        except CitationError:
            continue
        return ref
    return None


def _label(article: str) -> str:
    """Số Điều LLM ghi → nhãn phần: "Điều 7" → "7", "Phụ lục 1" → "PL1"."""
    text = article.strip()
    if match := _APPENDIX_RE.match(text):
        return f"PL{match.group(1)}"
    if match := _ARTICLE_RE.match(text):
        return match.group(1)
    return text


def overlaps(a: str, b: str) -> bool:
    return quote_in(a, b) or quote_in(b, a)


@dataclass(frozen=True)
class Explored:
    """Một vấn đề đã qua kiểm trích dẫn, chờ tìm luật và đối chiếu."""

    part: Part
    quote: str  # đã khôi phục ẩn danh — đúng nguyên văn hợp đồng
    sent_quote: str  # ẩn danh, gửi lại cho LLM ở bước judge
    concern: str  # ẩn danh
    question: str  # ẩn danh, đã bỏ ký hiệu — dùng để tìm luật


class OpenIssueFinder:
    """Ba bước explore → search → judge cho một hợp đồng (một client LLM, như ContractAgent)."""

    def __init__(
        self,
        llm: StructuredLlm,
        law: LawSearch,
        legal: LegalTexts,
        item: ChecklistItem,
        *,
        workers: int = 4,
    ) -> None:
        self._llm = llm
        self._law = law
        self._legal = legal
        self.item = item
        self._workers = max(1, workers)
        self.explore_system = build_explore_system()
        self.judge_system = build_judge_system()

    def fingerprint(self) -> str:
        """Phần của dấu vân tay lần rà soát (việc 5.2): câu lệnh và tham số của bước này."""
        return hashlib.sha256(
            json.dumps(
                [
                    self.explore_system,
                    self.judge_system,
                    EXPLORE_CHUNK_CHARS,
                    MAX_ISSUES,
                    LAW_HITS,
                    LAW_TEXT_CHARS,
                ],
                ensure_ascii=False,
            ).encode()
        ).hexdigest()[:16]

    def run(
        self,
        parts: Sequence[Part],
        tasks: Sequence["_Task"],
        findings: Sequence[Finding],
        contract_type: str | None,
        context: str,
        redactor: "_Redaction",
        rejected: list[Rejected],
        errors: list[str],
        *,
        skip: frozenset[str | None] = frozenset(),
    ) -> list[Finding]:
        """Đề xuất "cần xem xét" cho vấn đề ngoài checklist. tasks: câu checklist đã hỏi ở từng
        phần (để LLM không nêu lại); findings: đề xuất đã có (bỏ vấn đề trùng đoạn); skip: nhãn
        các phần không đổi so với bản trước (việc 5.2) — không đọc lại."""
        explored = self.explore(parts, tasks, findings, context, redactor, rejected, errors, skip)
        return self.judge(explored, contract_type, context, redactor, rejected, errors)

    # -- 2–3. search + judge --

    def judge(
        self,
        explored: Sequence[Explored],
        contract_type: str | None,
        context: str,
        redactor: "_Redaction",
        rejected: list[Rejected],
        errors: list[str],
    ) -> list[Finding]:
        """Tìm điều luật cho từng vấn đề bằng câu hỏi pháp lý của nó, rồi LLM đối chiếu (song song);
        chỉ giữ vấn đề có căn cứ trong số điều luật tìm được."""
        if not explored:
            return []
        hits = [self._law.find(e.question, contract_type, LAW_HITS) for e in explored]

        def judge(job: tuple[Explored, list[LegalChunk]]) -> IssueVerdict | str:
            issue, laws = job
            try:
                return self._llm.parse(
                    system=self.judge_system,
                    blocks=[context, self._judge_body(issue, laws, redactor)],
                    schema=IssueVerdict,
                    cached_blocks=1,
                )
            except LlmError as exc:
                return str(exc)

        jobs = [(e, h) for e, h in zip(explored, hits, strict=True) if h]
        for issue, laws in zip(explored, hits, strict=True):
            if not laws:
                rejected.append(self._rejected(issue, "không tìm được điều luật nào"))
        with ThreadPoolExecutor(self._workers) as pool:
            verdicts = list(pool.map(judge, jobs))
        found = []
        for (issue, laws), verdict in zip(jobs, verdicts, strict=True):
            if isinstance(verdict, str):
                errors.append(f"Ngoài checklist, {issue.part.where}: {verdict}")
                continue
            finding = self._finding(issue, verdict, laws, redactor, rejected)
            if finding is not None:
                found.append(finding)
        return found

    # -- 1. explore --

    def explore(
        self,
        parts: Sequence[Part],
        tasks: Sequence["_Task"],
        findings: Sequence[Finding],
        context: str,
        redactor: "_Redaction",
        rejected: list[Rejected],
        errors: list[str],
        skip: frozenset[str | None] = frozenset(),
    ) -> list[Explored]:
        """Vấn đề LLM nêu, đã kiểm trích dẫn và bỏ trùng. Chỉ đọc Điều và phụ lục (thông tin các
        bên đã có các câu checklist về chủ thể, thẩm quyền ký)."""
        readable = [p for p in parts if p.label is not None and p.text.strip()]
        readable = [p for p in readable if p.label not in skip]
        if not readable:
            return []
        asked: dict[str | None, list[ChecklistItem]] = {}
        whole: list[ChecklistItem] = []
        for task in tasks:
            if task.whole:
                whole += task.items
            else:
                asked.setdefault(task.part.label, []).extend(task.items)
        chunks: list[list[Part]] = [[]]
        for part in readable:
            size = sum(len(p.text) for p in chunks[-1])
            if chunks[-1] and size + len(part.text) > EXPLORE_CHUNK_CHARS:
                chunks.append([])
            chunks[-1].append(part)

        def call(chunk: list[Part]) -> OpenIssues | str:
            try:
                return self._llm.parse(
                    system=self.explore_system,
                    blocks=[context, self._explore_body(chunk, asked, whole, redactor)],
                    schema=OpenIssues,
                    cached_blocks=1,
                )
            except LlmError as exc:
                return str(exc)

        with ThreadPoolExecutor(self._workers) as pool:
            answers = list(pool.map(call, chunks))
        kept: list[Explored] = []
        for chunk, answer in zip(chunks, answers, strict=True):
            if isinstance(answer, str):
                where = ", ".join(p.where for p in chunk)
                errors.append(f"Ngoài checklist ({where}): {answer}")
                continue
            for issue in answer.issues[:MAX_ISSUES]:
                checked = self._check(issue, chunk, findings, kept, redactor, rejected)
                if checked is not None:
                    kept.append(checked)
        return kept

    def _explore_body(
        self,
        chunk: list[Part],
        asked: dict[str | None, list[ChecklistItem]],
        whole: list[ChecklistItem],
        redactor: "_Redaction",
    ) -> str:
        lines = []
        if whole:
            lines += ["# CÂU HỎI CHECKLIST CHO TOÀN BỘ HỢP ĐỒNG (đã hỏi riêng)"]
            lines += [f"- {i.id}: {i.question}" for i in whole]
            lines.append("")
        lines.append("# CÁC PHẦN CẦN ĐỌC")
        for part in chunk:
            lines += ["", fenced_part(part, redactor)]
            questions = asked.get(part.label, [])
            if questions:
                lines.append(f"Câu hỏi checklist đã hỏi ở {part.where}:")
                lines += [f"- {i.id}: {i.question}" for i in questions]
            else:
                lines.append(f"Chưa có câu hỏi checklist nào cho {part.where}.")
        return "\n".join(lines)

    def _check(
        self,
        issue: OpenIssue,
        chunk: list[Part],
        findings: Sequence[Finding],
        kept: Sequence[Explored],
        redactor: "_Redaction",
        rejected: list[Rejected],
    ) -> Explored | None:
        quote = redactor.restore(issue.quote).strip()
        label = _label(issue.article)
        # đoạn trích phải có trong Điều được ghi; ghi lệch Điều thì tìm trong các phần cùng lần gửi
        ordered = sorted(chunk, key=lambda p: p.label != label)
        part = next((p for p in ordered if quote_in(quote, f"{p.heading}\n{p.text}")), None)
        if part is None:
            reason = "ngoài checklist: trích dẫn không có nguyên văn trong hợp đồng"
            rejected.append(Rejected(item=self.item.id, article=label, reason=reason, quote=quote))
            return None
        for f in findings:
            if f.article == part.label and f.quote and overlaps(f.quote, quote):
                reason = f"ngoài checklist: trùng đoạn với đề xuất {f.item}"
                rejected.append(
                    Rejected(item=self.item.id, article=part.label, reason=reason, quote=quote)
                )
                return None
        if any(k.part.label == part.label and overlaps(k.quote, quote) for k in kept):
            return None  # LLM nêu hai lần cùng một đoạn
        question = search_query(issue.question)
        if len(question) < MIN_QUESTION_CHARS:
            reason = "ngoài checklist: không có câu hỏi pháp lý"
            rejected.append(
                Rejected(item=self.item.id, article=part.label, reason=reason, quote=quote)
            )
            return None
        return Explored(part, quote, issue.quote, issue.concern, question)

    # -- 3. judge --

    def _judge_body(self, issue: Explored, laws: list[LegalChunk], redactor: "_Redaction") -> str:
        lines = [
            f"# PHẦN CHỨA VẤN ĐỀ: {issue.part.where}",
            fenced_part(issue.part, redactor),
            "",
            "# VẤN ĐỀ CẦN ĐỐI CHIẾU",
            "Đoạn trích:",
            fence(issue.sent_quote, part=issue.part.where),
            "Lý do được nêu và câu hỏi pháp lý (do công cụ rà soát viết, rút ra từ hợp đồng):",
            fence(f"{issue.concern}\nCâu hỏi: {issue.question}", SUMMARY_TAG),
            "",
            "# ĐIỀU LUẬT TÌM ĐƯỢC TRONG KHO LUẬT (nguyên văn)",
        ]
        for n, chunk in enumerate(laws, 1):
            body = " ".join(chunk.body.split())
            if len(body) > LAW_TEXT_CHARS:
                body = body[:LAW_TEXT_CHARS] + " […]"
            title = f"Điều {chunk.article}. {chunk.article_title}" if chunk.article_title else ""
            lines += ["", f"[{n}] {chunk.citation}" + (f" — {title}" if title else ""), body]
        return "\n".join(lines)

    def _finding(
        self,
        issue: Explored,
        verdict: IssueVerdict,
        laws: list[LegalChunk],
        redactor: "_Redaction",
        rejected: list[Rejected],
    ) -> Finding | None:
        if verdict.verdict != "can_xem_xet":
            rejected.append(self._rejected(issue, "đã đối chiếu luật: không cần xem xét"))
            return None
        refs: list[str] = []
        for pick in verdict.basis:
            if 1 <= pick.number <= len(laws):
                ref = law_ref(laws[pick.number - 1], pick.clause, self._legal)
                if ref and ref not in refs:
                    refs.append(ref)
        if not refs:
            rejected.append(self._rejected(issue, "không có căn cứ trong các điều luật tìm được"))
            return None
        explanation = " ".join(redactor.restore(verdict.explanation).split())
        if not explanation or suspicious_reason(explanation):
            rejected.append(self._rejected(issue, "lời giải thích rỗng hoặc giống lệnh cho AI"))
            return None
        return Finding(
            item=self.item.id,
            article=issue.part.label,
            outcome="needs_review",
            explanation=explanation,
            method=METHOD,
            severity=self.item.severity,
            risk_kind=verdict.risk_kind,
            quote=issue.quote,
            legal_basis=refs,
            fix=self.item.fix,
        )

    def _rejected(self, issue: Explored, why: str) -> Rejected:
        return Rejected(
            item=self.item.id,
            article=issue.part.label,
            reason=f"ngoài checklist: {why}",
            quote=issue.quote,
        )


def rewrite_question(
    llm: StructuredLlm, context: str, heading: str, text: str, quote: str
) -> LegalQuestion:
    """Câu hỏi pháp lý cho một đoạn đã biết — để đo truy hồi (`legal-agent index eval --query
    rewrite`) bằng đúng cách viết câu hỏi của bước explore."""
    body = "\n".join(
        [
            "# ĐIỀU CỦA HỢP ĐỒNG",
            fence(f"{heading}\n{text}"),
            "",
            "# ĐOẠN CÓ THỂ CÓ VẤN ĐỀ",
            fence(quote),
        ]
    )
    return llm.parse(system=build_rewrite_system(), blocks=[context, body], schema=LegalQuestion)
