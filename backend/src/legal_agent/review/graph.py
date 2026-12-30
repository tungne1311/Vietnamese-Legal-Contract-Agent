"""Đồ thị rà soát hợp đồng (LangGraph): các bước của Agent nối thành một luồng có rẽ nhánh.

    START ─┬─ có file ───────► read ─► plan ─► prepare ─► digest ─► assign ─► ask ─► verify ─┐
           ├─ có hợp đồng ───────────► plan                                                  │
           └─ đã có Plan ──────────────────► prepare                                         │
                                                                                             │
      ┌───────────────────── có câu cần hỏi lại ◄────────────────────────────────────────────┤
      ▼                                                                                      │
    ask_again ─► verify_again ─► explore ─► propose ─► finalize ─► END                       │
                                    ▲                                                        │
                                    └─────────────────── không có câu cần hỏi lại ──────────┘

| Nút           | Việc                                                                 | Gọi LLM |
|---------------|----------------------------------------------------------------------|---------|
| read          | Đọc file .docx / .pdf / scan thành cấu trúc (các bên, Điều, phụ lục)  | không   |
| plan          | Loại hợp đồng, vai trò của X, loại điều khoản, rủi ro "thiếu", căn cứ | không   |
| prepare       | Bộ ẩn danh, chia hợp đồng thành các phần, tìm câu giống lệnh cho AI  | không   |
| digest        | Tóm tắt + dữ kiện chính; bối cảnh chung (được cache)                 | có      |
| assign        | Phần nào hỏi câu nào trong checklist                                 | không   |
| ask           | Hỏi từng phần, song song                                             | có      |
| verify        | Kiểm trích dẫn nguyên văn, so ngưỡng; gom câu cần hỏi lại            | không   |
| ask_again     | Hỏi lại MỘT lần các câu bị bỏ sót / trích dẫn sai / lần gọi lỗi      | có      |
| verify_again  | Kiểm chứng lần hỏi lại; sai nữa thì ghi lỗi                          | không   |
| explore       | Rủi ro ngoài checklist: câu hỏi pháp lý → tìm luật → đối chiếu (5.5) | có      |
| propose       | Đoạn sửa riêng cho rủi ro đã kết luận; code kiểm nguyên văn, con số  | có      |
| finalize      | Xếp đề xuất theo mức độ; chi phí                                     | không   |

Có `previous` (lần rà soát bản trước — việc 5.2, review/incremental.py): prepare tính phần nào
không đổi và chép đề xuất cũ của các phần đó; assign bỏ câu hỏi cho các phần đó; digest và câu hỏi
toàn bộ hợp đồng chỉ được dùng lại khi không phần nào đổi; explore chỉ đọc các phần đã đổi; propose
không soạn lại đề xuất đã chép.

Logic của từng bước nằm ở ContractAgent (agent.py) và review_contract (__init__.py); file này chỉ
quyết định thứ tự và rẽ nhánh. HITL (Chấp nhận / Từ chối) nằm ở tầng ứng dụng, không dùng
`interrupt` của LangGraph: người duyệt quyết định sau nhiều giờ, qua hai vai trò.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from legal_agent.contract_reader.models import ParsedContract
from legal_agent.knowledge.models import ChecklistItem, Taxonomy
from legal_agent.review.agent import (
    AgentReview,
    ContractAgent,
    Digest,
    Part,
    Rejected,
    RuleCheck,
)
from legal_agent.review.incremental import PreviousReview, Reuse, plan_reuse
from legal_agent.review.models import Finding, ReviewResult

Reader = Callable[[Path], ParsedContract]
# (hợp đồng, exclude_source) → Plan + loại điều khoản + rủi ro "thiếu"
Planner = Callable[[ParsedContract, str], ReviewResult]

NODES = (
    "read",
    "plan",
    "prepare",
    "digest",
    "assign",
    "ask",
    "verify",
    "ask_again",
    "verify_again",
    "explore",
    "propose",
    "finalize",
)


class ReviewState(TypedDict, total=False):
    # đầu vào: file, hoặc hợp đồng đã đọc, hoặc hợp đồng + Plan
    source: Path
    contract: ParsedContract
    base: ReviewResult  # Plan + loại điều khoản + rủi ro "thiếu"
    exclude_source: str  # khi chấm điểm: tầng 2 không được nhìn nhãn của chính hợp đồng
    # lần rà soát bản trước: phần không đổi dùng lại kết quả (việc 5.2, review/incremental.py)
    previous: PreviousReview
    # giữa chừng
    reuse: Reuse
    questions_skipped: int
    questions_asked: int
    usage_before: dict[str, float]
    redactor: Any
    parts: list[Part]
    suspicious: list[Any]  # câu giống lệnh cho AI (review/injection.py)
    digest: Digest
    context: str
    tasks: list[Any]
    asked: list[Any]
    retries: list[Any]
    findings: list[Finding]
    rejected: list[Rejected]
    errors: list[str]
    retried: list[str]
    rule_checks: list[RuleCheck]  # mọi lần so ngưỡng của item `rule`, kể cả khi đạt
    proposals_rejected: list[Rejected]
    # kết quả
    result: AgentReview


def make_planner(
    taxonomy: Taxonomy, items: list[ChecklistItem], classifier: Any, cited_laws: Any = None
) -> Planner:
    """Bước plan dùng review_contract (không cần LLM). cited_laws: CitedLawIndex — kiểm phần
    "Căn cứ" (việc 5.4)."""
    from legal_agent.review import review_contract

    def plan(contract: ParsedContract, exclude_source: str) -> ReviewResult:
        return review_contract(
            contract,
            taxonomy,
            items,
            classifier,
            exclude_source=exclude_source,
            cited_laws=cited_laws,
        )

    return plan


def build_review_graph(
    agent: ContractAgent, *, planner: Planner | None = None, reader: Reader | None = None
):
    """Đồ thị đã compile. Không có reader / planner thì đầu vào phải có sẵn hợp đồng / Plan."""

    def read(state: ReviewState) -> ReviewState:
        if reader is None:
            raise ValueError("Đồ thị không có bộ đọc hợp đồng: truyền `contract` thay cho `source`")
        return {"contract": reader(state["source"])}

    def plan(state: ReviewState) -> ReviewState:
        if planner is None:
            raise ValueError("Đồ thị không có bước plan: truyền `base` cùng `contract`")
        return {"base": planner(state["contract"], state.get("exclude_source", ""))}

    def prepare(state: ReviewState) -> ReviewState:
        redactor, parts, suspicious = agent.prepare(state["contract"])
        findings = list(state["base"].findings)  # rủi ro "thiếu", phần căn cứ của bước plan
        update: ReviewState = {}
        checks = []
        if "previous" in state:
            reuse = plan_reuse(
                state["previous"],
                state["contract"],
                state["base"],
                parts,
                agent.items,
                agent.fingerprint,
            )
            update["reuse"] = reuse
            if reuse.active:
                # rủi ro "thiếu" cũng thiếu ở lần trước, dòng căn cứ có đúng đề xuất cũ: giữ đề
                # xuất cũ (đoạn sửa, quyết định)
                findings = [reuse.carry(f) for f in findings] + reuse.findings
                checks = list(reuse.rule_checks)
        return update | {
            "usage_before": agent.usage_snapshot(),
            "redactor": redactor,
            "parts": parts,
            "suspicious": suspicious,
            "findings": findings,
            "rejected": [],
            "errors": [],
            "retried": [],
            "rule_checks": checks,
        }

    def digest(state: ReviewState) -> ReviewState:
        reuse = state.get("reuse")
        if reuse is not None and reuse.active and reuse.digest is not None:
            summary, context = agent.reuse_summary(
                state["contract"], state["base"], state["parts"], reuse.digest, state["redactor"]
            )
            return {"digest": summary, "context": context}
        errors = list(state["errors"])
        summary, context = agent.summarize(
            state["contract"], state["base"], state["parts"], state["redactor"], errors
        )
        return {"digest": summary, "context": context, "errors": errors}

    def assign(state: ReviewState) -> ReviewState:
        tasks = agent.assign(state["base"], state["parts"])
        reuse = state.get("reuse")
        if reuse is None or not reuse.active:
            return {"tasks": tasks, "questions_asked": sum(len(t.items) for t in tasks)}
        # Phần không đổi: không hỏi lại; câu hỏi toàn bộ hợp đồng chỉ bỏ khi không gì đổi
        kept = [
            task
            for task in tasks
            if not (task.whole and reuse.everything)
            and (task.whole or task.part.label not in reuse.parts)
        ]
        asked = sum(len(t.items) for t in kept)
        return {
            "tasks": kept,
            "questions_asked": asked,
            "questions_skipped": sum(len(t.items) for t in tasks) - asked,
        }

    def ask(state: ReviewState) -> ReviewState:
        asked = agent.ask(state["tasks"], state["context"], state["redactor"], warm_cache=True)
        return {"asked": asked}

    def verify(state: ReviewState) -> ReviewState:
        rejected, errors = list(state["rejected"]), list(state["errors"])
        checks = list(state["rule_checks"])
        found, retries = agent.verify(
            state["asked"],
            state["parts"],
            state["redactor"],
            rejected,
            errors,
            checks,
            can_retry=True,
        )
        return {
            "findings": state["findings"] + found,
            "rejected": rejected,
            "errors": errors,
            "rule_checks": checks,
            "retries": retries,
        }

    def needs_retry(state: ReviewState) -> str:
        return "ask_again" if state["retries"] else "explore"

    def ask_again(state: ReviewState) -> ReviewState:
        retries = state["retries"]
        asked = agent.ask(retries, state["context"], state["redactor"], warm_cache=False)
        retried = [f"{task.part.name}: {item.id}" for task in retries for item in task.items]
        return {"asked": asked, "retried": retried}

    def verify_again(state: ReviewState) -> ReviewState:
        rejected, errors = list(state["rejected"]), list(state["errors"])
        checks = list(state["rule_checks"])
        found, _ = agent.verify(
            state["asked"],
            state["parts"],
            state["redactor"],
            rejected,
            errors,
            checks,
            can_retry=False,
        )
        return {
            "findings": state["findings"] + found,
            "rejected": rejected,
            "errors": errors,
            "rule_checks": checks,
        }

    def explore(state: ReviewState) -> ReviewState:
        rejected, errors = list(state["rejected"]), list(state["errors"])
        reuse = state.get("reuse")
        skip = frozenset(reuse.parts) if reuse is not None and reuse.active else frozenset()
        found = agent.explore(
            state["parts"],
            state["tasks"],
            state["findings"],
            state["base"],
            state["context"],
            state["redactor"],
            rejected,
            errors,
            skip=skip,
        )
        return {"findings": state["findings"] + found, "rejected": rejected, "errors": errors}

    def propose(state: ReviewState) -> ReviewState:
        findings, rejected = agent.propose(
            state["findings"],
            state["parts"],
            state["base"],
            state["context"],
            state["redactor"],
            contract=state["contract"],
        )
        return {"findings": findings, "proposals_rejected": rejected}

    def finalize(state: ReviewState) -> ReviewState:
        result = AgentReview(
            findings=agent.order(state["findings"], state["parts"]),
            rejected=state["rejected"],
            errors=state["errors"],
            digest=state["digest"],
            usage=agent.usage_since(state["usage_before"]),
            retried=state["retried"],
            rule_checks=state["rule_checks"],
            proposals_rejected=state.get("proposals_rejected", []),
            suspicious=state["suspicious"],
            fingerprint=agent.fingerprint,
            reuse=(
                state["reuse"].summary(
                    state.get("questions_skipped", 0), state.get("questions_asked", 0)
                )
                if "reuse" in state
                else None
            ),
        )
        return {"result": result}

    def entry(state: ReviewState) -> str:
        if "contract" not in state:
            return "read"
        return "plan" if "base" not in state else "prepare"

    graph = StateGraph(ReviewState)
    for name, step in (
        ("read", read),
        ("plan", plan),
        ("prepare", prepare),
        ("digest", digest),
        ("assign", assign),
        ("ask", ask),
        ("verify", verify),
        ("ask_again", ask_again),
        ("verify_again", verify_again),
        ("explore", explore),
        ("propose", propose),
        ("finalize", finalize),
    ):
        graph.add_node(name, step)
    graph.add_conditional_edges(START, entry, ["read", "plan", "prepare"])
    for source, target in (
        ("read", "plan"),
        ("plan", "prepare"),
        ("prepare", "digest"),
        ("digest", "assign"),
        ("assign", "ask"),
        ("ask", "verify"),
        ("ask_again", "verify_again"),
        ("verify_again", "explore"),
        ("explore", "propose"),
        ("propose", "finalize"),
        ("finalize", END),
    ):
        graph.add_edge(source, target)
    graph.add_conditional_edges("verify", needs_retry, ["ask_again", "explore"])
    return graph.compile()
