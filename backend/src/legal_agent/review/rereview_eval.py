"""Đo việc chỉ rà soát lại phần đã đổi (việc 5.2) — `legal-agent review eval-rereview`,
docs/rereview.md.

Với mỗi hợp đồng thử: rà soát đầy đủ bản 1; sinh bản 2 bằng một sửa đổi có sẵn (sửa một Điều, hoặc
chèn một Điều làm các Điều sau đánh số lại); rà soát bản 2 hai cách — chỉ phần đã đổi (dùng lại lần
rà soát bản 1) và toàn bộ — rồi so lời gọi LLM, token, chi phí, thời gian và kết quả.

Kết quả của hai lần rà soát toàn bộ cùng một hợp đồng cũng không trùng hẳn (LLM không tất định):
`v1_vs_full` (bản 1 so với rà soát toàn bộ bản 2, ở phần không đổi) là mức dao động để so với
`incremental_vs_full`.
"""

import time
from collections.abc import Callable
from typing import Literal

from legal_agent.compare import compare
from legal_agent.contract_reader.models import ParsedArticle, ParsedContract
from legal_agent.review.agent import AgentReview, ContractAgent
from legal_agent.review.incremental import PreviousReview
from legal_agent.review.models import Finding, ReviewResult

Edit = Literal["sua_dieu", "them_dieu"]
EDITS: tuple[Edit, ...] = ("sua_dieu", "them_dieu")
EDIT_LABELS: dict[Edit, str] = {
    "sua_dieu": "sửa một Điều",
    "them_dieu": "chèn một Điều, đánh số lại các Điều sau",
}

# Nội dung thêm vào: trung tính, không tạo rủi ro mới theo checklist
_ADDED_CLAUSE = "Các Bên phối hợp, trao đổi thông tin kịp thời để thực hiện nội dung tại Điều này."
_NEW_ARTICLE = (
    "Thông báo",
    "Mọi thông báo theo Hợp đồng được lập thành văn bản và gửi đến địa chỉ của Bên nhận nêu tại "
    "phần đầu Hợp đồng.",
)

Planner = Callable[[ParsedContract], ReviewResult]


def edited(contract: ParsedContract, edit: Edit) -> tuple[ParsedContract, str]:
    """Bản 2 sinh từ bản 1, kèm mô tả ngắn. Sửa ở Điều giữa hợp đồng.

    them_dieu: số khoản đầu đoạn của các Điều sau cũng đổi theo ("12.1." → "13.1."); tham chiếu
    trong câu ("khoản 12.2") giữ nguyên — đủ để đo, không phải mô phỏng đầy đủ việc soạn lại."""
    articles = list(contract.articles)
    middle = articles[len(articles) // 2]
    if edit == "sua_dieu":
        number = f"{middle.number}.{len(middle.clauses) + 1}." if middle.clauses else ""
        line = f"{number} {_ADDED_CLAUSE}".strip()
        changed = middle.model_copy(update={"lines": [*middle.lines, line]})
        out = [changed if a is middle else a for a in articles]
        return contract.model_copy(update={"articles": out}), f"Điều {middle.number}: thêm 1 khoản"
    if not middle.number.isdigit() or not all(a.number.isdigit() for a in articles):
        raise ValueError("Chỉ chèn Điều được khi mọi Điều đánh số bằng số")
    title, text = _NEW_ARTICLE
    new_number = str(int(middle.number) + 1)
    out: list[ParsedArticle] = []
    for article in articles:
        later = int(article.number) > int(middle.number)
        out.append(_renumbered(article, str(int(article.number) + 1)) if later else article)
        if article is middle:
            out.append(
                ParsedArticle(number=new_number, title=title, lines=[f"{new_number}.1. {text}"])
            )
    return (
        contract.model_copy(update={"articles": out}),
        f"chèn Điều {new_number}, Điều {new_number}–{len(articles)} cũ thành "
        f"{int(new_number) + 1}–{len(articles) + 1}",
    )


def _renumbered(article: ParsedArticle, number: str) -> ParsedArticle:
    old = f"{article.number}."
    lines = [
        f"{number}.{line[len(old) :]}" if line.startswith(old) else line for line in article.lines
    ]
    return article.model_copy(update={"number": number, "lines": lines})


def previous_from(
    review: AgentReview, contract: ParsedContract, base: ReviewResult, *, version_no: int = 1
) -> PreviousReview:
    """Lần rà soát trong bộ nhớ thành `previous` (mã đề xuất = thứ tự)."""
    return PreviousReview(
        run_id=0,
        version_no=version_no,
        contract=contract,
        profile=base.profile,
        articles=base.articles,
        findings=list(enumerate(review.findings)),
        digest=review.digest,
        rule_checks=review.rule_checks,
        fingerprint=review.fingerprint,
    )


def timed_review(
    agent: ContractAgent,
    contract: ParsedContract,
    base: ReviewResult,
    previous: PreviousReview | None = None,
) -> tuple[AgentReview, dict[str, float]]:
    t0 = time.monotonic()
    review = agent.review(contract, base, previous)
    return review, cost_of(review, time.monotonic() - t0)


def cost_of(review: AgentReview, seconds: float) -> dict[str, float]:
    usage = review.usage
    return {
        "calls": int(usage.get("calls", 0)),
        # mọi token đầu vào, kể cả phần đọc / ghi cache
        "input_tokens": int(
            usage.get("input_tokens", 0)
            + usage.get("cache_read_tokens", 0)
            + usage.get("cache_write_tokens", 0)
        ),
        "output_tokens": int(usage.get("output_tokens", 0)),
        "cost_usd": round(usage.get("cost_usd", 0.0), 6),
        "seconds": round(seconds, 1),
    }


def _llm(review: AgentReview) -> list[Finding]:
    """Rủi ro do LLM tìm — rủi ro "thiếu" do code tính, luôn như nhau nên không đưa vào so."""
    return [f for f in review.findings if f.method != "missing"]


def _key(finding: Finding, article: str | None = None) -> tuple[str, str | None, str]:
    return (finding.item, article if article is not None else finding.article, finding.outcome)


def agreement(a: set, b: set) -> dict:
    union = a | b
    return {
        "same": len(a & b),
        "only_first": sorted(map(_show, a - b)),
        "only_second": sorted(map(_show, b - a)),
        "jaccard": round(len(a & b) / len(union), 3) if union else 1.0,
    }


def _show(key: tuple[str, str | None, str]) -> str:
    item, article, outcome = key
    where = "thiếu" if article is None else article
    return f"{item}@{where}" + ("" if outcome == "finding" else f" ({outcome})")


def measure(
    agent: ContractAgent,
    plan: Planner,
    contract: ParsedContract,
    first: AgentReview,
    first_base: ReviewResult,
    edit: Edit,
) -> dict:
    """Một dòng báo cáo: bản 2 (theo `edit`) rà soát chỉ phần đã đổi và rà soát toàn bộ."""
    v2, description = edited(contract, edit)
    base = plan(v2)
    previous = previous_from(first, contract, first_base)
    incremental, inc_cost = timed_review(agent, v2, base, previous)
    full, full_cost = timed_review(agent, v2, base)
    reuse = incremental.reuse or {}

    # Số Điều ở bản 2 của từng Điều bản 1 (đánh số lại), để so kết quả bản 1 với bản 2
    moved = {
        s.base_number: s.number
        for s in compare(contract, v2).sections
        if s.kind in ("dieu", "phu_luc") and s.base_number and s.number
    }
    reused = set(reuse.get("reused_parts", []))
    old = {_key(f, moved.get(f.article, f.article) if f.article else None) for f in _llm(first)}
    full_keys = {_key(f) for f in _llm(full)}
    return {
        "edit": edit,
        "description": description,
        "parts_total": reuse.get("parts_total"),
        "parts_reused": reuse.get("parts_reused"),
        "full_reason": reuse.get("full_reason"),
        "questions_asked": reuse.get("questions_asked"),
        "questions_skipped": reuse.get("questions_skipped"),
        "findings_carried": reuse.get("findings_carried"),
        "incremental": inc_cost,
        "full": full_cost,
        "saving": {
            key: round(1 - inc_cost[key] / full_cost[key], 3) if full_cost[key] else None
            for key in ("calls", "input_tokens", "output_tokens", "cost_usd", "seconds")
        },
        "incremental_vs_full": agreement({_key(f) for f in _llm(incremental)}, full_keys),
        # mức dao động giữa hai lần rà soát toàn bộ, chỉ ở các phần không đổi
        "v1_vs_full": agreement(
            {k for k in old if k[1] in reused}, {k for k in full_keys if k[1] in reused}
        ),
        "errors": {"incremental": incremental.errors, "full": full.errors},
    }
