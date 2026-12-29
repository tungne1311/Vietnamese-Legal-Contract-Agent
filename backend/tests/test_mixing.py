"""Bộ "trộn khoản" (việc 5.6) và bộ nhớ vector trong bộ nhớ dùng cho lệnh chấm."""

import numpy as np
import pytest
from fake_retrieval import FakeEmbedder

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contract_reader.structure import build_article
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.retrieval import MemoEmbedder
from legal_agent.review.mixing import CATCH_ALL, clause_line_groups, mixed_cases, renumbered


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def doc():
    return next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-02")


@pytest.fixture(scope="module")
def contract(doc, tmp_path_factory):
    render_docx(doc, path := tmp_path_factory.mktemp("mix") / "HD-DV-02.docx")
    return read_contract(path, x_tax_codes=["0100000001"], x_name_pattern=r"(?<!\w)X(?!\w)")


def test_clause_line_groups_follow_the_contract_reader():
    lines = ["1. Bên A có nghĩa vụ:", "a) thanh toán;", "b) nghiệm thu.", "2. Bên B giao hàng."]
    assert clause_line_groups(lines) == [[0, 1, 2], [3]]


def test_moved_clause_is_numbered_like_the_host_article():
    dotted = build_article("21", "Điều khoản chung", ["21.1. Một.", "21.2. Hai."])
    assert renumbered(dotted, ["4.3. Tạm ứng 50%.", "a) trong 5 ngày;"]) == [
        "21.3. Tạm ứng 50%.",
        "a) trong 5 ngày;",
    ]
    plain = build_article("5", "Nghiệm thu", ["1. Một."])
    assert renumbered(plain, ["4.3. Tạm ứng 50%."]) == ["2. Tạm ứng 50%."]
    unnumbered = build_article("15", "Chuyển giao", ["Không được chuyển giao."])
    assert renumbered(unnumbered, ["4.3. Tạm ứng 50%."]) == ["Tạm ứng 50%."]


def test_each_risk_clause_moves_into_a_general_and_an_unrelated_article(kb, doc, contract):
    cases, skipped = mixed_cases(doc, contract, kb.checklist.items)
    assert len(cases) == 14 and not skipped
    labels = {a.number: set(a.clause_types) for a in doc.articles}
    original = {a.number: a for a in contract.articles}
    for case in cases:
        articles = {a.number: a for a in case.contract.articles}
        source, host = articles[case.source_article], articles[case.host_article]
        moved = [line for line in original[case.source_article].lines if line not in source.lines]
        assert moved and len(source.lines) < len(original[case.source_article].lines)
        assert host.lines[: len(original[case.host_article].lines)] == (
            original[case.host_article].lines
        )
        assert len(host.lines) == len(original[case.host_article].lines) + len(moved)
        if case.scenario == "chung":
            assert case.host_article == "21"  # "Điều khoản chung" trước "Quyền và nghĩa vụ"
        else:
            assert not labels[case.host_article] & ({case.clause_type, "dinh_nghia"} | CATCH_ALL)
    # chọn Điều nhận theo SHA-256: chạy lại ra đúng như cũ
    again, _ = mixed_cases(doc, contract, kb.checklist.items)
    assert [(c.item, c.host_article) for c in again] == [(c.item, c.host_article) for c in cases]


def test_a_clause_that_is_the_whole_article_is_skipped(kb, doc, contract):
    ip = next(e for e in doc.expected if e.item == "CH-26")
    whole = build_article("11", "Quyền sở hữu trí tuệ", [f"11.1. {ip.quote}"])
    single = contract.model_copy(
        update={"articles": [whole if a.number == "11" else a for a in contract.articles]}
    )
    cases, skipped = mixed_cases(doc, single, kb.checklist.items)
    assert "CH-26" not in {c.item for c in cases}
    assert skipped["khoản là cả Điều"] >= 1


def test_memo_embedder_embeds_each_text_once_and_keeps_order():
    inner = FakeEmbedder()
    memo = MemoEmbedder(inner)
    first = memo.embed(["a b", "c d", "a b"])
    second = memo.embed(["c d", "e f"])
    assert inner.calls == [["a b", "c d"], ["e f"]]
    assert np.allclose(first[0], first[2]) and np.allclose(first[1], second[0])
    assert memo.embed([]).shape == (0, inner.dimension)
    assert memo.fingerprint == inner.fingerprint
