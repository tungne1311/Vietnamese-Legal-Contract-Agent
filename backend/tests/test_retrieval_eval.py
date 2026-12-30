"""Đánh giá truy hồi bằng căn cứ trong checklist."""

import pytest
from fake_retrieval import CHUNKS

from legal_agent.knowledge.models import Approval, ChecklistItem
from legal_agent.retrieval.evaluation import EvalCase, build_cases, evaluate

D301, D302, D21 = CHUNKS


def _item(item_id: str, legal_basis: list[str], **extra) -> ChecklistItem:
    return ChecklistItem(
        id=item_id,
        clause_type="phat_vi_pham",
        contract_types=["mua_ban"],
        risk_kind="trai_luat",
        check_method="llm",
        severity="cao",
        question=f"Câu hỏi {item_id}?",
        legal_basis=legal_basis,
        fix="...",
        verified=bool(legal_basis),
        **extra,
    )


def test_cases_come_from_items_with_legal_basis_only():
    approval = Approval(by="Pháp chế", date="2026-10-20", rationale="chính sách")
    items = [
        _item("A", ["LTM#D301", "LBVDLCN#?"]),
        _item("B", [], approval=approval),  # chính sách — không có căn cứ để tìm
        _item("C", ["LBVDLCN#?"]),  # chưa xác định Điều
    ]
    assert build_cases(items) == [EvalCase("A", "Câu hỏi A?", ("LTM#D301",), ("mua_ban",))]


def test_ranks_and_metrics():
    cases = [
        EvalCase("A", "q", ("LTM#D301", "LTM#D999"), ("mua_ban",)),  # D301 ở hạng 2
        EvalCase("B", "q", ("BLLD#D21.2",), ("lao_dong",)),  # khoản 2 nằm trong chunk D21.1-2
        EvalCase("C", "q", ("BLLD#D21.3",), ("lao_dong",)),  # khoản 3 không có trong chunk nào
    ]
    retrieved = {"A": [D302, D301], "B": [D21], "C": [D21, D301]}
    report = evaluate(cases, lambda case: retrieved[case.item_id])

    a, b, c = report.results
    assert a.ranks == {"LTM#D301": 2, "LTM#D999": None}
    assert b.first_rank == 1 and c.first_rank is None
    assert a.retrieved == ("LTM#D302", "LTM#D301")

    assert report.recall_at(1) == pytest.approx(1 / 4)  # 4 căn cứ, chỉ D21.2 đứng đầu
    assert report.recall_at(5) == pytest.approx(2 / 4)
    assert report.hit_at(1) == pytest.approx(1 / 3)
    assert report.hit_at(5) == pytest.approx(2 / 3)
    assert report.mrr() == pytest.approx((1 / 2 + 1 + 0) / 3)
    assert [r.case.item_id for r in report.misses(1)] == ["A", "C"]


def test_contract_cases_have_one_query_per_risk_in_every_style():
    from legal_agent.config import REPO_ROOT
    from legal_agent.contracts import load_contracts
    from legal_agent.knowledge import load_knowledge
    from legal_agent.retrieval.evaluation import build_contract_cases, contract_risks

    items = load_knowledge(REPO_ROOT / "data" / "knowledge").checklist.items
    docs = load_contracts(REPO_ROOT / "data" / "contracts")
    risks = contract_risks(docs, items)
    assert risks and all(r.doc.kind == "test" and r.refs for r in risks)
    risk = risks[0]
    rewrites = {r.id: f"câu hỏi pháp lý {r.id}" for r in risks}
    by_style = {
        style: {c.item_id: c for c in build_contract_cases(docs, items, style, rewrites)}
        for style in ("article", "quote", "checklist", "rewrite", "rewrite_quote")
    }
    assert all(len(cases) == len(risks) for cases in by_style.values())
    assert by_style["article"][risk.id].query == f"{risk.article.title}\n{risk.article.text}"
    assert by_style["quote"][risk.id].query == f"{risk.article.title}\n{risk.quote}"
    assert by_style["checklist"][risk.id].query == f"{risk.quote}\n{risk.item.question}"
    assert by_style["rewrite"][risk.id].query == rewrites[risk.id]
    assert by_style["rewrite_quote"][risk.id].query == f"{rewrites[risk.id]}\n{risk.quote}"
    with pytest.raises(ValueError, match="rewrites"):
        build_contract_cases(docs, items, "rewrite")
