"""Rủi ro ngoài checklist (việc 5.5): explore → tìm luật bằng câu hỏi pháp lý → judge.

LLM giả trả lời theo kịch bản; kho luật giả trả các chunk cho trước. Không gọi API, không cần mô
hình nhúng hay Qdrant.
"""

import pytest
from fake_llm import LAW, FakeLaw, FakeLegal, OpenLlm
from fake_llm import make_verdict as _verdict
from fake_retrieval import CHUNKS, FakeEmbedder

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.legal_corpus.citations import CitationError
from legal_agent.llm import Redactor
from legal_agent.retrieval import LegalRetriever, SearchHit, memory_index
from legal_agent.review import ClauseClassifier, review_contract
from legal_agent.review.agent import ContractAgent, ItemAnswer, contract_parts
from legal_agent.review.models import Finding
from legal_agent.review.open_eval import hidden_items, score_open, summarize_open
from legal_agent.review.open_issues import (
    Explored,
    OpenIssue,
    RetrieverLawSearch,
    law_ref,
    search_query,
)

X_TAX_CODES = ["0100000001", "0100000002", "0100000003", "0100000004"]


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def hd_dv_03(kb, tmp_path_factory):
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path_factory.mktemp("hd") / "HD-DV-03.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    base = review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))
    return doc, contract, base


def _plain_line(contract, skip: str | None = None) -> tuple[str, str]:
    """(số Điều, một dòng dài mà bộ ẩn danh không đổi chữ nào) — làm đoạn trích của vấn đề."""
    redactor = Redactor(contract.parties, contract.signature)
    for article in contract.articles:
        if article.number == skip:
            continue
        for line in article.text.splitlines():
            if len(line) > 40 and redactor.redact(line) == line:
                return article.number, line.strip()
    raise AssertionError("không có dòng phù hợp")


def _issue(article, quote, question="Bên cung ứng dịch vụ [BÊN_B_TÊN] có được tự sửa đổi không?"):
    return OpenIssue(article=article, quote=quote, concern="Bất lợi cho X.", question=question)


def _open(review):
    return [f for f in review.findings if f.method == "ngoai_checklist"]


def test_open_issue_becomes_a_needs_review_finding_with_a_law_basis(kb, hd_dv_03):
    _, contract, base = hd_dv_03
    article, line = _plain_line(contract)
    llm = OpenLlm([_issue(f"Điều {article}", line)])
    law = FakeLaw()
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=law)
    review = agent.review(contract, base)

    [found] = _open(review)
    item = next(i for i in kb.checklist.items if i.check_method == "ngoai_checklist")
    assert (found.item, found.article, found.outcome) == (item.id, article, "needs_review")
    assert found.quote == line
    assert found.legal_basis == ["BLDS2015#D421.2"]  # khoản LLM chọn, có trong kho
    assert (found.severity, found.risk_kind) == (item.severity, "trai_luat")  # mức độ từ checklist
    assert found.proposal is None and found.fix == item.fix
    # tìm luật bằng câu hỏi pháp lý, không có ký hiệu ẩn danh; lọc theo loại hợp đồng
    [(query, contract_type)] = law.queries
    assert "[" not in query and "tự sửa đổi" in query
    assert contract_type == base.profile.contract_type
    # explore thấy câu checklist đã hỏi ở từng phần; judge thấy nguyên văn điều luật
    assert any("Câu hỏi checklist đã hỏi ở Điều" in body for body in llm.explore_bodies)
    [judge] = llm.judge_bodies
    assert f"[1] {LAW.citation}" in judge and "Các bên thỏa thuận sửa đổi" in judge
    # nội dung gửi đi vẫn được ẩn danh
    sent = "\n".join(llm.sent)
    assert all(p.name not in sent for p in contract.parties if len(p.name) > 5)


@pytest.mark.parametrize(
    ("quote_ok", "verdict", "reason"),
    [
        (False, _verdict(), "không có nguyên văn"),
        (True, _verdict("khong", basis=()), "không cần xem xét"),
        (True, _verdict(basis=((9, None),)), "không có căn cứ"),
    ],
)
def test_open_issue_without_a_verbatim_quote_or_a_basis_is_dropped(
    kb, hd_dv_03, quote_ok, verdict, reason
):
    _, contract, base = hd_dv_03
    article, line = _plain_line(contract)
    quote = line if quote_ok else line + " và Bên A từ bỏ mọi quyền khiếu nại"
    llm = OpenLlm([_issue(article, quote)], verdict)
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=FakeLaw())
    review = agent.review(contract, base)

    assert _open(review) == []
    assert any(r.item == "NC-01" and reason in r.reason for r in review.rejected)


def test_open_issue_repeating_a_checklist_finding_is_dropped(kb, hd_dv_03):
    doc, contract, base = hd_dv_03
    ch23 = next(e for e in doc.expected if e.item == "CH-23")
    answer = ItemAnswer(item="CH-23", reasoning="Chỉ Bên B.", quote=ch23.quote, answer="co")
    llm = OpenLlm([_issue(ch23.article, ch23.quote)], answers={(ch23.article, "CH-23"): answer})
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=FakeLaw())
    review = agent.review(contract, base)

    assert any(f.item == "CH-23" for f in review.findings)
    assert _open(review) == []
    assert any("trùng đoạn với đề xuất CH-23" in r.reason for r in review.rejected)
    assert llm.judge_bodies == []  # không tra luật cho vấn đề đã bị bỏ


def test_without_law_search_the_step_is_skipped(kb, hd_dv_03):
    from legal_agent.review.graph import build_review_graph

    _, contract, base = hd_dv_03
    llm = OpenLlm()
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal())
    assert agent.open_issues is None
    nodes = [
        name
        for chunk in build_review_graph(agent).stream({"contract": contract, "base": base})
        for name in chunk
    ]
    assert "explore" in nodes and nodes[-2:] == ["propose", "finalize"]
    assert llm.explore_bodies == []
    # bật bước này thì dấu vân tay đổi: kết quả cũ không được dùng lại cho phần không đổi
    with_law = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=FakeLaw())
    assert with_law.fingerprint != agent.fingerprint


def test_explore_skips_unchanged_parts(kb, hd_dv_03):
    _, contract, base = hd_dv_03
    article, line = _plain_line(contract)
    llm = OpenLlm([_issue(article, line)])
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=FakeLaw())
    redactor, parts, _ = agent.prepare(contract)
    rejected, errors = [], []
    every = frozenset(p.label for p in parts)
    found = agent.explore(parts, [], [], base, "bối cảnh", redactor, rejected, errors, skip=every)
    assert found == [] and llm.calls == []
    found = agent.explore(parts, [], [], base, "bối cảnh", redactor, rejected, errors)
    assert [f.article for f in found] == [article]


def test_explore_body_has_no_party_part_and_lists_questions_per_part(kb, hd_dv_03):
    _, contract, base = hd_dv_03
    llm = OpenLlm()
    agent = ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal(), law=FakeLaw())
    redactor, parts, _ = agent.prepare(contract)
    tasks = agent.assign(base, parts)
    agent.open_issues.explore(parts, tasks, [], "bối cảnh", redactor, [], [])
    bodies = "\n".join(llm.explore_bodies)
    assert 'phan="Thông tin các bên"' not in bodies
    asked = next(t for t in tasks if not t.whole and t.part.label)
    assert f"- {asked.items[0].id}: {asked.items[0].question}" in bodies
    labels = [p.label for p in contract_parts(contract) if p.label]
    assert all(f'phan="Điều {label}"' in bodies for label in labels if not label.startswith("PL"))


class StrictLegal:
    def __init__(self, known):
        self.known = set(known)

    def cite(self, ref_text):
        if ref_text not in self.known:
            raise CitationError(ref_text)
        return "nguyên văn"


def test_law_ref_takes_the_clause_only_when_the_chunk_and_the_corpus_have_it():
    legal = StrictLegal({"BLLD#D21", "BLLD#D21.2", "BLDS2015#D421", "BLDS2015#D421.2"})
    partial = next(c for c in CHUNKS if c.id == "BLLD#D21.1-2")  # khoản 1–2 của Điều 21
    assert law_ref(partial, "khoản 2", legal) == "BLLD#D21.2"
    assert law_ref(partial, "5", legal) == "BLLD#D21"  # khoản không nằm trong chunk
    assert law_ref(LAW, "2.", legal) == "BLDS2015#D421.2"
    assert law_ref(LAW, "7", legal) == "BLDS2015#D421"  # kho không có khoản 7
    assert law_ref(LAW, None, StrictLegal(set())) is None


def test_search_query_drops_redaction_marks():
    assert search_query("Bên [BÊN_A_TÊN] có được  phạt [SỐ_1] không?") == (
        "Bên có được phạt không?"
    )


class FakeRetriever:
    def __init__(self, hits):
        self.hits = hits
        self.calls = []

    def search(self, query, *, mode, limit, contract_types):
        self.calls.append((query, mode, limit, contract_types))
        return self.hits


def test_retriever_law_search_keeps_only_articles():
    appendix = CHUNKS[0].model_copy(update={"id": "ND#PL~1", "kind": "phu_luc", "article": None})
    retriever = FakeRetriever([SearchHit(appendix, 1.0), *(SearchHit(c, 0.5) for c in CHUNKS)])
    found = RetrieverLawSearch(retriever).find("phạt vi phạm", "mua_ban", 2)
    assert [c.id for c in found] == [CHUNKS[0].id, CHUNKS[1].id]
    assert retriever.calls == [("phạt vi phạm", "hybrid", 4, ["mua_ban"])]


def test_memory_index_searches_like_the_server_index():
    embedder = FakeEmbedder()
    index = memory_index(CHUNKS, embedder.embed([c.text for c in CHUNKS]))
    retriever = LegalRetriever(index, embedder)
    hits = retriever.search("mức phạt vi phạm hợp đồng", contract_types=["mua_ban"], limit=3)
    assert hits[0].chunk.id == "LTM#D301"
    assert {h.chunk.id for h in hits} <= {"LTM#D301", "LTM#D302"}  # lọc theo loại hợp đồng


def test_eval_open_hides_answer_items_and_scores_by_article(kb, hd_dv_03):
    doc, contract, _ = hd_dv_03
    assert {e.item for e in doc.expected} <= hidden_items(doc)
    by_id = {i.id: i for i in kb.checklist.items}
    target = next(
        e
        for e in doc.expected
        if e.article and e.quote and by_id[e.item].check_method in ("rule", "llm")
    )
    part = next(p for p in contract_parts(contract) if p.label == target.article)
    explored = [Explored(part, target.quote, target.quote, "lý do", "câu hỏi")]
    item = by_id[target.item]
    finding = Finding(
        item="NC-01",
        article=target.article,
        outcome="needs_review",
        explanation="cần xem xét",
        method="ngoai_checklist",
        quote=target.quote,
        legal_basis=list(item.legal_basis[:1]),
    )
    elsewhere = finding.model_copy(update={"article": "99", "quote": "đoạn khác"})
    score = score_open(doc, kb.checklist.items, explored, [finding, elsewhere])
    key = f"{target.article}:{target.item}"
    assert key in score.explored_quote and key in score.kept_quote
    assert (key in score.basis_ok) == bool(item.legal_basis)
    assert score.outside == 1
    summary = summarize_open([score])
    assert summary["findings"] == 2 and summary["outside_tests"] == 1
