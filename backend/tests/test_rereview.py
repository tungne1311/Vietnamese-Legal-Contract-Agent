"""Chỉ rà soát lại phần đã đổi (việc 5.2, review/incremental.py) — với LLM giả, không cần CSDL.

Bản 1 được rà soát đầy đủ; bản 2 dựng bằng cách sửa ParsedContract của bản 1, rồi rà soát với
lần rà soát bản 1 làm `previous`. Đếm lời gọi LLM giả để biết phần nào được hỏi lại.
"""

import dataclasses
import re

import pytest
from fake_llm import FakeLegal, FakeLlm

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contract_reader.models import ParsedArticle
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.review import ClauseClassifier, review_contract
from legal_agent.review.agent import ContractAgent, ItemAnswer, ProposedFix
from legal_agent.review.incremental import PreviousReview, plan_reuse

X_TAX_CODES = ["0100000001", "0100000002", "0100000003", "0100000004"]

CH23_CLAUSE = (
    "17.3. Ngoài trường hợp tại khoản 17.2, Bên B có quyền đơn phương chấm dứt Hợp đồng vào bất "
    "kỳ thời điểm nào mà không cần nêu lý do, bằng thông báo bằng văn bản cho Bên A trước 15 ngày."
)
CH23_FIX = ProposedFix(
    item="CH-23",
    kind="thay",
    before=CH23_CLAUSE,
    after=CH23_CLAUSE.replace("Bên B có quyền", "mỗi Bên có quyền").replace(
        "cho Bên A", "cho Bên kia"
    ),
    note="Cân bằng quyền.",
)

WARRANTY = "Bên B bảo hành kết quả dịch vụ trong 06 tháng kể từ ngày nghiệm thu."


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def v1(kb, tmp_path_factory):
    """HD-DV-03 (dịch vụ vệ sinh): CH-23 ở Điều 17, thiếu NB-08."""
    doc = next(d for d in load_contracts(REPO_ROOT / "data" / "contracts") if d.id == "HD-DV-03")
    render_docx(doc, path := tmp_path_factory.mktemp("hd") / "HD-DV-03.docx")
    contract = read_contract(path, x_tax_codes=X_TAX_CODES, x_name_pattern=r"(?<!\w)X(?!\w)")
    ch23 = next(e for e in doc.expected if e.item == "CH-23")
    return contract, ch23


def _plan(kb, contract):
    return review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))


def _agent(kb, llm):
    return ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal())


def _first_review(kb, v1, *, fixes=(CH23_FIX,)):
    """Rà soát đầy đủ bản 1 → (agent, kết quả, previous dựng từ kết quả)."""
    contract, ch23 = v1
    base = _plan(kb, contract)
    answer = ItemAnswer(
        item="CH-23", reasoning="Chỉ Bên B được chấm dứt.", quote=ch23.quote, answer="co"
    )
    agent = _agent(kb, FakeLlm({("17", "CH-23"): answer}, fixes))
    review = agent.review(contract, base)
    previous = PreviousReview(
        run_id=7,
        version_no=1,
        contract=contract,
        profile=base.profile,
        articles=base.articles,
        findings=[(100 + n, f) for n, f in enumerate(review.findings)],
        digest=review.digest,
        rule_checks=review.rule_checks,
        fingerprint=review.fingerprint,
    )
    return agent, review, previous


def _second_review(kb, contract, previous):
    llm = FakeLlm({})
    review = _agent(kb, llm).review(contract, _plan(kb, contract), previous)
    return llm, review


def _asked_parts(llm) -> list[str]:
    """Các phần được hỏi theo từng phần (không gồm câu hỏi toàn bộ hợp đồng)."""
    return sorted(
        {
            m
            for body in llm.sent
            for m in re.findall(
                r"^# PHẦN CẦN RÀ SOÁT: (Điều \S+|Phụ lục \d+|Thông tin.*)$", body, re.M
            )
        }
    )


def _schemas(llm) -> list[str]:
    return sorted({name for name, _ in llm.calls})


def _edit(contract, number, lines):
    return contract.model_copy(
        update={
            "articles": [
                a.model_copy(update={"lines": lines}) if a.number == number else a
                for a in contract.articles
            ]
        }
    )


def _renumbered(article: ParsedArticle, number: str) -> ParsedArticle:
    old = f"{article.number}."
    lines = [
        f"{number}.{line[len(old) :]}" if line.startswith(old) else line for line in article.lines
    ]
    return article.model_copy(update={"number": number, "lines": lines})


def _insert_after(contract, number, title, lines):
    """Chèn một Điều mới sau Điều `number`, đánh số lại các Điều sau (cả số khoản đầu đoạn)."""
    articles, shift = [], 0
    for article in contract.articles:
        articles.append(_renumbered(article, str(int(article.number) + 1)) if shift else article)
        if article.number == number:
            articles.append(ParsedArticle(number=str(int(number) + 1), title=title, lines=lines))
            shift = 1
    return contract.model_copy(update={"articles": articles})


# --- Không đổi gì: không gọi LLM --------------------------------------------------------


def test_unchanged_version_reuses_everything_without_calling_the_llm(kb, v1):
    _, first, previous = _first_review(kb, v1)
    ch23_before = next(f for f in first.findings if f.item == "CH-23")
    assert ch23_before.proposal is not None  # bản 1 có đoạn sửa riêng

    contract, _ = v1
    llm, second = _second_review(kb, contract.model_copy(update={"source": "v2.docx"}), previous)

    assert llm.calls == []  # không tóm tắt, không hỏi phần nào, không soạn đề xuất
    assert second.usage["calls"] == 0
    reuse = second.reuse
    assert reuse["everything"] and reuse["full_reason"] is None
    assert reuse["parts_reused"] == reuse["parts_total"] == len(contract.articles) + 2
    assert reuse["questions_asked"] == 0 and reuse["questions_skipped"] > 0
    assert reuse["base_run_id"] == 7 and reuse["base_version_no"] == 1
    assert second.digest == first.digest

    old_ids = {(f.item, f.article): n for n, f in previous.findings}
    assert [(f.item, f.article) for f in second.findings] == [
        (f.item, f.article) for f in first.findings
    ]
    assert all(f.carried_from == old_ids[(f.item, f.article)] for f in second.findings)
    ch23 = next(f for f in second.findings if f.item == "CH-23")
    assert ch23.proposal == ch23_before.proposal  # giữ đoạn sửa luật sư đã quyết định
    # mọi lần so ngưỡng của bản 1 vẫn còn, để xem lại
    assert second.rule_checks == [c for c in first.rule_checks if c.outcome is not None]


# --- Sửa một Điều: chỉ hỏi lại Điều đó ---------------------------------------------------


def test_only_the_edited_article_is_asked_again(kb, v1):
    _, first, previous = _first_review(kb, v1)
    contract, _ = v1
    nine = next(a for a in contract.articles if a.number == "9")
    edited = _edit(
        contract,
        "9",
        [*nine.lines, "9.5. Nghĩa vụ bảo mật kéo dài 05 năm kể từ ngày Hợp đồng chấm dứt."],
    )
    llm, second = _second_review(kb, edited, previous)

    assert _asked_parts(llm) == ["Điều 9"]
    # tóm tắt và câu hỏi toàn bộ hợp đồng chạy lại (có thể dựa vào Điều đã sửa); không soạn đề
    # xuất mới vì CH-23 và NB-08 giữ đề xuất cũ
    assert _schemas(llm) == ["Digest", "PartAnswers", "WholeAnswers"]
    reuse = second.reuse
    assert not reuse["everything"] and reuse["full_reason"] is None
    assert reuse["parts_reused"] == reuse["parts_total"] - 1
    assert reuse["questions_asked"] > 0 and reuse["questions_skipped"] > 0
    assert reuse["findings_carried"] == 2  # CH-23 (Điều 17) và NB-08 (thiếu)

    old = {f.item: (n, f) for n, f in previous.findings}
    found = {f.item: f for f in second.findings}
    assert found["CH-23"].carried_from == old["CH-23"][0]
    assert found["CH-23"].proposal == old["CH-23"][1].proposal
    assert found["NB-08"].carried_from == old["NB-08"][0]
    assert found["NB-08"].proposal == old["NB-08"][1].proposal
    # thứ tự theo mức độ rồi vị trí trong hợp đồng, như lần rà soát đầy đủ
    assert [f.item for f in second.findings] == [f.item for f in first.findings]


def test_scope_change_of_an_unchanged_article_is_asked_again(kb, v1):
    """Xếp loại điều khoản khác (vd checklist đổi cách xếp) → câu hỏi khác → hỏi lại."""
    contract, _ = v1
    base = _plan(kb, contract)
    _, _, previous = _first_review(kb, v1)
    articles = [
        a.model_copy(update={"also": ["du_lieu_ca_nhan"]}) if a.article == "9" else a
        for a in previous.articles
    ]
    reuse = plan_reuse(
        dataclasses.replace(previous, articles=articles),
        contract,
        base,
        _agent(kb, FakeLlm({})).prepare(contract)[1],
        kb.checklist.items,
        previous.fingerprint,
    )
    assert reuse.active and "9" not in reuse.parts and "10" in reuse.parts


# --- Đánh số lại ------------------------------------------------------------------------


def test_renumbered_articles_are_reused_under_their_new_number(kb, v1):
    _, first, previous = _first_review(kb, v1, fixes=())
    assert next(f for f in first.findings if f.item == "CH-23").proposal is None
    contract, ch23 = v1
    inserted = _insert_after(contract, "2", "Bảo hành", [WARRANTY])
    llm, second = _second_review(kb, inserted, previous)

    assert _asked_parts(llm) == ["Điều 3"]  # chỉ Điều mới chèn
    found = {f.item: f for f in second.findings}
    old = {f.item: n for n, f in previous.findings}
    # CH-23: Điều 17 cũ, nay là Điều 18; câu trích không có số khoản nên vẫn nguyên văn
    assert (found["CH-23"].article, found["CH-23"].carried_from) == ("18", old["CH-23"])
    assert found["CH-23"].quote == ch23.quote
    assert second.reuse["parts_reused"] == second.reuse["parts_total"] - 1
    # lần so ngưỡng cũng mang số Điều mới
    shifted = {
        (c.item, str(int(c.article) + 1) if c.article and int(c.article) > 2 else c.article)
        for c in first.rule_checks
        if c.outcome is not None and c.article and c.article.isdigit()
    }
    assert shifted <= {(c.item, c.article) for c in second.rule_checks}


def test_old_proposal_that_no_longer_matches_verbatim_is_asked_again(kb, v1):
    """Đoạn sửa cũ thay "17.3. …" — ở bản mới câu đó là "18.3. …": duyệt sẽ không tìm thấy câu
    cần thay → không dùng lại, hỏi lại Điều 18."""
    _, _, previous = _first_review(kb, v1)
    contract, _ = v1
    inserted = _insert_after(contract, "2", "Bảo hành", [WARRANTY])
    llm, second = _second_review(kb, inserted, previous)
    assert _asked_parts(llm) == ["Điều 18", "Điều 3"]
    assert second.reuse["parts_reused"] == second.reuse["parts_total"] - 2
    assert "CH-23" not in {f.item for f in second.findings}  # LLM giả bản 2 trả lời "khong"


def test_old_quote_that_is_not_verbatim_any_more_is_asked_again(kb, v1):
    contract, _ = v1
    _, _, previous = _first_review(kb, v1, fixes=())
    findings = [
        (n, f.model_copy(update={"quote": "Bên B được chấm dứt vào bất cứ lúc nào"}))
        if f.item == "CH-23"
        else (n, f)
        for n, f in previous.findings
    ]
    llm, second = _second_review(kb, contract, dataclasses.replace(previous, findings=findings))
    assert _asked_parts(llm) == ["Điều 17"]
    assert not second.reuse["everything"]


# --- Rà soát cả hợp đồng ------------------------------------------------------------------


def _full_review_calls(kb, contract):
    llm = FakeLlm({})
    _agent(kb, llm).review(contract, _plan(kb, contract))
    return _asked_parts(llm)


def test_removed_article_means_a_full_review(kb, v1):
    _, _, previous = _first_review(kb, v1)
    contract, _ = v1
    removed = contract.model_copy(
        update={"articles": [a for a in contract.articles if a.number != "15"]}
    )
    llm, second = _second_review(kb, removed, previous)

    assert second.reuse["full_reason"] == "bo_phan"
    assert second.reuse["full_parts"] == ["Điều 15"]
    assert "bỏ Điều 15 so với phiên bản 1" in second.reuse["message"]
    assert second.reuse["parts_reused"] == 0 and second.reuse["findings_carried"] == 0
    assert _asked_parts(llm) == _full_review_calls(kb, removed)
    assert all(f.carried_from is None for f in second.findings)


@pytest.mark.parametrize("fingerprint", [None, "khac"])
def test_changed_checklist_or_prompt_means_a_full_review(kb, v1, fingerprint):
    _, _, previous = _first_review(kb, v1)
    contract, _ = v1
    llm, second = _second_review(
        kb, contract, dataclasses.replace(previous, fingerprint=fingerprint)
    )
    assert second.reuse["full_reason"] == "checklist"
    assert (
        second.reuse["message"] == "Checklist hoặc cách hỏi LLM đã đổi từ lần rà soát phiên bản 1"
    )
    assert "Digest" in _schemas(llm) and _asked_parts(llm) == _full_review_calls(kb, contract)


def test_different_profile_means_a_full_review(kb, v1):
    _, _, previous = _first_review(kb, v1)
    contract, _ = v1
    profile = previous.profile.model_copy(update={"x_role": "ben_ban"})
    _, second = _second_review(kb, contract, dataclasses.replace(previous, profile=profile))
    assert second.reuse["full_reason"] == "ho_so"
    assert all(f.carried_from is None for f in second.findings)


def test_fingerprint_follows_checklist_and_model(kb):
    items = kb.checklist.items
    same = _agent(kb, FakeLlm({})).fingerprint
    assert same == _agent(kb, FakeLlm({})).fingerprint
    edited = [
        i.model_copy(update={"question": i.question + " "}) if n == 0 else i
        for n, i in enumerate(items)
    ]
    other = ContractAgent(FakeLlm({}), kb.taxonomy, edited, FakeLegal()).fingerprint
    assert other != same

    class OtherModel(FakeLlm):
        model = "fake-2"

    assert _agent(kb, OtherModel({})).fingerprint != same
    no_proposals = ContractAgent(FakeLlm({}), kb.taxonomy, items, FakeLegal(), propose=False)
    assert no_proposals.fingerprint != same


# --- Rủi ro "thiếu" -----------------------------------------------------------------------


def test_missing_finding_is_carried_only_while_still_missing(kb, v1):
    contract, _ = v1
    base = _plan(kb, contract)
    _, _, previous = _first_review(kb, v1)
    parts = _agent(kb, FakeLlm({})).prepare(contract)[1]

    still = plan_reuse(previous, contract, base, parts, kb.checklist.items, previous.fingerprint)
    assert set(still.missing) == {"NB-08"}

    # bản mới đã có điều khoản NB-08 đòi (bước plan không còn báo thiếu)
    added = base.model_copy(update={"findings": [f for f in base.findings if f.item != "NB-08"]})
    gone = plan_reuse(previous, contract, added, parts, kb.checklist.items, previous.fingerprint)
    assert gone.missing == {}


# --- Đo (legal-agent review eval-rereview) ------------------------------------------------


def test_measurement_compares_incremental_with_a_full_review(kb, v1):
    from legal_agent.review.rereview_eval import edited, measure, timed_review

    contract, ch23 = v1
    answer = ItemAnswer(item="CH-23", reasoning="…", quote=ch23.quote, answer="co")
    agent = _agent(kb, FakeLlm({("17", "CH-23"): answer}))

    def plan(c):
        return _plan(kb, c)

    base = plan(contract)
    first, cost = timed_review(agent, contract, base)
    assert cost["calls"] > 0 and cost["input_tokens"] == 1000 * cost["calls"]

    row = measure(agent, plan, contract, first, base, "sua_dieu")
    assert row["description"] == "Điều 11: thêm 1 khoản"
    assert row["parts_reused"] == row["parts_total"] - 1 and row["full_reason"] is None
    assert row["incremental"]["calls"] < row["full"]["calls"]
    assert 0 < row["saving"]["calls"] < 1 and row["saving"]["cost_usd"] == row["saving"]["calls"]
    # LLM giả trả lời như nhau mỗi lần: hai cách cho cùng kết quả
    assert row["incremental_vs_full"] == {
        "same": 1,
        "only_first": [],
        "only_second": [],
        "jaccard": 1.0,
    }
    assert row["v1_vs_full"]["jaccard"] == 1.0

    v2, description = edited(contract, "them_dieu")
    assert description == "chèn Điều 12, Điều 12–20 cũ thành 13–21"
    assert [a.number for a in v2.articles] == [str(n) for n in range(1, 22)]
    assert v2.articles[17].lines[0].startswith("18.1. ")  # Điều 17 cũ, số khoản đổi theo
    row = measure(agent, plan, contract, first, base, "them_dieu")
    assert row["full_reason"] is None and row["parts_reused"] >= row["parts_total"] - 2
    assert row["incremental"]["calls"] < row["full"]["calls"]
