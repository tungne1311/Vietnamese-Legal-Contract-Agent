"""Kho điều khoản mẫu trong Qdrant (việc 2.6) — docs/templates.md.

Qdrant chạy trong bộ nhớ (không cần Docker), mô hình nhúng giả, LLM giả.
"""

import logging

import numpy as np
import pytest
from fake_llm import FakeLegal, FakeLlm
from fake_retrieval import FakeEmbedder
from qdrant_client import QdrantClient

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.retrieval.templates import (
    FileTemplateClauses,
    TemplateClause,
    TemplateIndex,
    point_id,
    template_clauses_from_docs,
)
from legal_agent.review import ClauseClassifier, review_contract
from legal_agent.review.agent import ContractAgent, ItemAnswer, ProposedFix

X_TAX_CODES = ["0100000001", "0100000002", "0100000003", "0100000004"]
# Điều 10 mẫu lao động: quyền và nghĩa vụ của người sử dụng lao động; Điều 9: của người lao động
EMPLOYER = "điều hành, phân công công việc theo Hợp đồng; xử lý kỷ luật lao động"
EMPLOYEE = "được hưởng tiền lương, phụ cấp và các chế độ theo Hợp đồng; được nghỉ"


@pytest.fixture(scope="module")
def clauses() -> list[TemplateClause]:
    return template_clauses_from_docs(load_contracts(REPO_ROOT / "data" / "contracts"))


@pytest.fixture(scope="module")
def index(clauses) -> TemplateIndex:
    embedder = FakeEmbedder()
    index = TemplateIndex(QdrantClient(":memory:"), "template_clauses", embedder)
    index.recreate(embedder.dimension)
    index.upsert(clauses, embedder.embed([c.embedding_text for c in clauses]))
    return index


def test_every_template_article_becomes_a_clause(clauses) -> None:
    assert {c.template_id for c in clauses} == {"MAU-DV", "MAU-LD", "MAU-MB"}
    assert len(clauses) == 56
    assert len({point_id(c) for c in clauses}) == 56  # id không trùng, cố định theo mẫu + Điều
    penalty = next(c for c in clauses if c.template_id == "MAU-MB" and c.article == "9")
    assert penalty.text.startswith("Điều 9. Phạt vi phạm") and penalty.x_party == "A"
    assert penalty.embedding_text == f"{penalty.title}\n{penalty.body}"


def test_index_filters_by_contract_type_and_clause_type(index, clauses) -> None:
    assert index.count() == 56
    for contract_type, code in {(c.contract_type, t) for c in clauses for t in c.clause_types}:
        found = index.find(contract_type, code, "", limit=10)
        expected = [
            c for c in clauses if c.contract_type == contract_type and code in c.clause_types
        ]
        assert found == sorted(expected, key=lambda c: c.order), (contract_type, code)
    assert index.find("dich_vu", "khong_co_loai_nay", "x") == []
    assert index.find("van_chuyen", "phat_vi_pham", "x") == []


class OneHotEmbedder:
    """Mỗi Điều mẫu một chiều riêng; câu hỏi trỏ thẳng tới Điều nó nói về — kiểm phần xếp hạng
    (Qdrant trả vector về, phép tính cosine) mà không phụ thuộc chất lượng mô hình nhúng."""

    fingerprint = "one-hot/v1"

    def __init__(self, clauses: list[TemplateClause], targets: dict[str, tuple[str, str]]):
        self._keys = [(c.template_id, c.article) for c in clauses]
        self._targets = targets  # câu hỏi → (mẫu, số Điều)
        self.dimension = len(clauses)

    def vectors(self) -> np.ndarray:
        return np.eye(self.dimension, dtype=np.float32)

    def embed(self, texts):
        rows = np.zeros((len(texts), self.dimension), dtype=np.float32)
        for row, text in enumerate(texts):
            rows[row, self._keys.index(self._targets[text])] = 1
        return rows


def test_several_matching_articles_are_ranked_by_meaning(clauses) -> None:
    embedder = OneHotEmbedder(clauses, {EMPLOYER: ("MAU-LD", "10"), EMPLOYEE: ("MAU-LD", "9")})
    index = TemplateIndex(QdrantClient(":memory:"), "template_clauses", embedder)
    index.recreate(embedder.dimension)
    index.upsert(clauses, embedder.vectors())

    def articles(found):
        return [c.article for c in found]

    assert articles(index.find("lao_dong", "quyen_nghia_vu", EMPLOYER)) == ["10", "9"]
    assert articles(index.find("lao_dong", "quyen_nghia_vu", EMPLOYEE)) == ["9", "10"]
    assert articles(index.find("lao_dong", "quyen_nghia_vu", EMPLOYER, limit=1)) == ["10"]
    # Không có mô hình nhúng → theo thứ tự Điều trong mẫu
    plain = TemplateIndex(index.client, index.collection)
    assert articles(plain.find("lao_dong", "quyen_nghia_vu", EMPLOYER)) == ["9", "10"]
    # Đọc từ file cho cùng kết quả với Qdrant
    files = FileTemplateClauses(clauses, embedder, embedder.vectors())
    for query in (EMPLOYER, EMPLOYEE):
        assert files.find("lao_dong", "quyen_nghia_vu", query) == index.find(
            "lao_dong", "quyen_nghia_vu", query
        )


def test_qdrant_outage_does_not_break_the_review(caplog) -> None:
    class Down:
        def scroll(self, *args, **kwargs):
            raise ConnectionError("Qdrant không trả lời")

    with caplog.at_level(logging.WARNING):
        assert TemplateIndex(Down(), "template_clauses").find("dich_vu", "phat_vi_pham", "x") == []
    assert "ConnectionError" in caplog.text


# --- Agent: điều khoản mẫu vào câu hỏi đề xuất sửa và nguồn con số ----------------------

CH23_CLAUSE = (
    "17.3. Ngoài trường hợp tại khoản 17.2, Bên B có quyền đơn phương chấm dứt Hợp đồng vào bất "
    "kỳ thời điểm nào mà không cần nêu lý do, bằng thông báo bằng văn bản cho Bên A trước 15 ngày."
)
FIRST = "Điều 15. Chấm dứt Hợp đồng\n15.1. Mỗi Bên có quyền chấm dứt khi Bên kia vi phạm."
SECOND = "Điều 16. Thông báo chấm dứt\n16.1. Bên muốn chấm dứt thông báo trước 47 ngày."


class StubTemplates:
    def __init__(self, clauses: list[TemplateClause]) -> None:
        self.clauses = clauses
        self.calls: list[tuple[str, str, str, int]] = []

    def find(self, contract_type, clause_type, query, limit=2):
        self.calls.append((contract_type, clause_type, query, limit))
        return self.clauses[:limit]


def _clause(text: str, order: int) -> TemplateClause:
    heading, body = text.split("\n", 1)
    number, title = heading.removeprefix("Điều ").split(". ", 1)
    return TemplateClause("MAU-DV", "dich_vu", "A", number, title, ("cham_dut",), body, order)


@pytest.fixture(scope="module")
def hd_dv_03(tmp_path_factory):
    kb = load_knowledge(REPO_ROOT / "data" / "knowledge")
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path_factory.mktemp("hd") / "HD-DV-03.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    base = review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))
    return kb, contract, base, next(e for e in doc.expected if e.item == "CH-23")


def _review(hd_dv_03, templates: StubTemplates):
    kb, contract, base, ch23 = hd_dv_03
    answer = ItemAnswer(item="CH-23", reasoning="Chỉ Bên B.", quote=ch23.quote, answer="co")
    after = CH23_CLAUSE.replace("Bên B có quyền", "mỗi Bên có quyền").replace("15 ngày", "47 ngày")
    fix = ProposedFix(item="CH-23", kind="thay", before=CH23_CLAUSE, after=after, note="Cân bằng.")
    llm = FakeLlm({(ch23.article, "CH-23"): answer}, [fix])
    agent = ContractAgent(
        llm, kb.taxonomy, kb.checklist.items, FakeLegal(), template_clauses=templates
    )
    review = agent.review(contract, base)
    return llm, next(f for f in review.findings if f.item == "CH-23"), review, ch23


def test_both_matching_template_articles_reach_the_llm(hd_dv_03) -> None:
    templates = StubTemplates([_clause(FIRST, 0), _clause(SECOND, 1)])
    llm, finding, _, ch23 = _review(hd_dv_03, templates)
    sent = "\n".join(llm.sent)
    assert FIRST.split("\n")[1] in sent and SECOND.split("\n")[1] in sent
    # Con số 47 chỉ có trong Điều mẫu thứ hai → vẫn là con số có nguồn, đề xuất được giữ
    assert finding.proposal is not None and "47 ngày" in finding.proposal.after
    # Tra một lần cho mỗi đề xuất (soạn câu hỏi và kiểm tra con số dùng chung kết quả)
    item_calls = [c for c in templates.calls if c[2] == ch23.quote]
    assert len(item_calls) == 1 and item_calls[0][3] == 2


def test_a_number_from_no_template_is_still_rejected(hd_dv_03) -> None:
    llm, finding, review, _ = _review(hd_dv_03, StubTemplates([_clause(FIRST, 0)]))
    assert finding.proposal is None
    rejected = next(r for r in review.proposals_rejected if r.item == "CH-23")
    assert "47" in rejected.reason


# --- Chọn nguồn theo cấu hình --------------------------------------------------------


def test_template_source_files_needs_no_qdrant(tmp_path) -> None:
    from legal_agent.config import Settings
    from legal_agent.review.service import template_clauses_for

    docs = load_contracts(REPO_ROOT / "data" / "contracts")
    store = template_clauses_for(
        Settings(template_source="files", qdrant_url="http://127.0.0.1:1"), docs
    )
    assert isinstance(store, FileTemplateClauses)
    assert [c.article for c in store.find("lao_dong", "quyen_nghia_vu", EMPLOYER)] == ["9", "10"]


def test_template_source_qdrant_reports_a_missing_server() -> None:
    from legal_agent.config import Settings
    from legal_agent.retrieval import QdrantUnavailableError
    from legal_agent.review.service import template_clauses_for

    with pytest.raises(QdrantUnavailableError):
        template_clauses_for(Settings(qdrant_url="http://127.0.0.1:1"), [])
