"""Văn bản hết hiệu lực ở phần "Căn cứ" (việc 5.4) — review/legal_bases.py, knowledge/cited.py.

Dùng danh mục thật (data/knowledge/cited_laws.yaml) và tình trạng đã lấy từ vbpl.vn
(cited_laws_vbpl.json); không cần mạng hay kho luật.
"""

import dataclasses
from datetime import date

import pytest
from fake_llm import FakeLegal, FakeLlm

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader.models import ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article
from legal_agent.knowledge import load_knowledge, validate_knowledge
from legal_agent.knowledge.cited import CitedLawIndex, name_key, number_key
from legal_agent.knowledge.models import CitedLaw, CitedLaws, VbplStatus
from legal_agent.knowledge.validation import check_cited_law_texts
from legal_agent.review import ClauseClassifier, review_contract
from legal_agent.review.agent import ContractAgent
from legal_agent.review.apply import Change, apply_changes
from legal_agent.review.incremental import PreviousReview, plan_reuse
from legal_agent.review.legal_bases import check_legal_bases, find_references
from legal_agent.review.models import PREAMBLE, ContractProfile

BLDS2005 = "Căn cứ Bộ luật Dân sự số 33/2005/QH11 ngày 14/6/2005;"
ND44 = (
    "Căn cứ Nghị định số 44/2013/NĐ-CP ngày 14/05/2013 của Chính phủ quy định chi tiết một số "
    "điều của Bộ luật Lao động về hợp đồng lao động;"
)
ND145 = (
    "Căn cứ Nghị định số 145/2020/NĐ-CP ngày 14/12/2020 của Chính phủ quy định chi tiết và hướng "
    "dẫn thi hành một số điều của Bộ luật Lao động về điều kiện lao động và quan hệ lao động;"
)
CURRENT = [
    "Căn cứ Bộ luật Dân sự số 91/2015/QH13 ngày 24 tháng 11 năm 2015;",
    "Căn cứ Luật Thương mại số 36/2005/QH11 và các văn bản hướng dẫn thi hành;",
]


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def index(kb):
    return CitedLawIndex(kb.cited_laws, kb.vbpl_status)


def _refs(line, index):
    return [(r.text, r.status, r.doc.code if r.doc else None) for r in find_references(line, index)]


def _profile(contract_type="lao_dong", x_role="nsdld", condition=None):
    return ContractProfile(contract_type=contract_type, x_role=x_role, condition=condition)


def _contract(preamble, title="HỢP ĐỒNG LAO ĐỘNG"):
    return ParsedContract(
        source="t.docx",
        source_format="docx",
        title=title,
        preamble=list(preamble),
        parties=[
            ParsedParty(role="A", label="BÊN A", name="CÔNG TY X", is_x=True),
            ParsedParty(role="B", label="BÊN B", name="Ông Nguyễn Văn B"),
        ],
        articles=[build_article("1", "Công việc", ["Bên B làm nhân viên kế toán."])],
    )


def _check(kb, index, preamble, profile=None):
    return check_legal_bases(_contract(preamble), profile or _profile(), kb.checklist.items, index)


# --- Khóa so khớp ---------------------------------------------------------------------------


def test_number_and_name_keys_ignore_spacing_case_and_accents():
    assert number_key("145 / 2020 / nđ–cp") == number_key("145/2020/ND-CP") == "145/2020/ND-CP"
    assert name_key("Bộ  Luật dân sự") == name_key("BỘ LUẬT DÂN SỰ") == "bo luat dan su"


def test_index_finds_documents_by_number_other_number_and_name_with_year(index):
    assert index.by_number("33/2005/QH11").code == "BLDS2005"
    # Luật Thương mại 2010 Điều 81.2 ghi Pháp lệnh "03/2003" — số thật là 08/2003
    assert index.by_number("03/2003/PL-UBTVQH11").code == "PLTTTM2003"
    assert index.by_number("08/2003/PL-UBTVQH11").code == "PLTTTM2003"
    assert index.by_name("Bộ luật Lao động", 1994).code == "BLLD1994"
    assert index.by_name("Luật Thương mại", 2005).code == "LTM2005"
    assert index.by_name("Luật Thương mại", 2099) is None
    assert index.duplicates() == []


def test_expired_follows_vbpl_or_a_verbatim_repeal(index):
    # vbpl.vn chậm cập nhật: vẫn ghi "Còn hiệu lực" nhưng Điều 114 NĐ 145/2020 đã bãi bỏ
    nd44 = index.by_number("44/2013/NĐ-CP")
    assert nd44.vbpl.legal_force == "InForce" and nd44.law.ended_by and nd44.expired
    # chỉ vbpl.vn ghi hết hiệu lực (kho chưa có văn bản bãi bỏ)
    ltm1997 = index.docs["LTM1997"]
    assert ltm1997.law.ended_by is None and ltm1997.vbpl_expired and ltm1997.expired
    assert not index.docs["BLDS2015"].expired


def test_labels_and_citation_form(index):
    assert index.docs["BLDS2005"].label == "Bộ luật Dân sự số 33/2005/QH11"
    assert index.docs["BLLD1994"].label == "Bộ luật Lao động năm 1994"  # văn bản không số
    assert index.docs["BLDS2015"].cite_as == "Bộ luật Dân sự số 91/2015/QH13"
    nd145 = index.docs["ND145_2020"].cite_as
    assert nd145.startswith("Nghị định số 145/2020/NĐ-CP ngày 14/12/2020 của Chính phủ quy định")


# --- Tìm văn bản trong một dòng căn cứ ------------------------------------------------------


def test_reference_by_number_spans_up_to_the_next_document(index):
    line = "Căn cứ Bộ luật Lao động số 10/2012/QH13 và Bộ luật Lao động số 45/2019/QH14;"
    assert _refs(line, index) == [
        ("Bộ luật Lao động số 10/2012/QH13", "het_hieu_luc", "BLLD2012"),
        ("Bộ luật Lao động số 45/2019/QH14", "het_hieu_luc_mot_phan", "BLLD2019"),
    ]
    found = find_references(line, index)[0]
    assert line[found.start : found.end] == found.text


def test_law_named_inside_a_decree_title_is_not_a_second_reference(index):
    # "… của Bộ luật Lao động" trong trích yếu của Nghị định
    assert _refs(ND44, index) == [
        (ND44.removeprefix("Căn cứ ").rstrip(";"), "het_hieu_luc", "ND44_2013")
    ]


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "Căn cứ Luật Thương mại năm 1997 và Bộ luật Dân sự năm 2015;",
            [
                ("Luật Thương mại năm 1997", "het_hieu_luc", "LTM1997"),
                ("Bộ luật Dân sự năm 2015", "con_hieu_luc", "BLDS2015"),
            ],
        ),
        (
            "- Căn cứ Bộ luật Dân sự ngày 14 tháng 6 năm 2005 của Quốc hội;",
            [("Bộ luật Dân sự ngày 14 tháng 6 năm 2005 của Quốc hội", "het_hieu_luc", "BLDS2005")],
        ),
        (
            "Căn cứ Nghị định số 145/2020/ND-CP;",  # không dấu
            [("Nghị định số 145/2020/ND-CP", "het_hieu_luc_mot_phan", "ND145_2020")],
        ),
        (
            "Căn cứ Luật Doanh nghiệp số 59/2020/QH14 và các văn bản sửa đổi, bổ sung;",
            [("Luật Doanh nghiệp số 59/2020/QH14", "het_hieu_luc_mot_phan", "LDN2020")],
        ),
        # số hiệu của văn bản khác tên
        (
            "Căn cứ Bộ luật Dân sự số 45/2019/QH14;",
            [("Bộ luật Dân sự số 45/2019/QH14", "sai_so_hieu", "BLLD2019")],
        ),
        # văn bản nhà nước chưa có trong danh mục; không ghi số, năm
        ("Căn cứ Nghị định số 99/2026/NĐ-CP;", [("Nghị định số 99/2026/NĐ-CP", "chua_co", None)]),
        (
            "Căn cứ Luật Doanh nghiệp hiện hành;",
            [("Luật Doanh nghiệp hiện hành", "khong_ro", None)],
        ),
        # văn bản nội bộ, nhu cầu của hai bên: không phải văn bản pháp luật
        ("Căn cứ Nghị quyết số 12/2026/NQ-HĐQT của Hội đồng quản trị Công ty X;", []),
        ("Căn cứ nhu cầu và khả năng của hai bên;", []),
        ("Căn cứ quy định của pháp luật hiện hành;", []),
    ],
)
def test_reference_forms(index, line, expected):
    assert _refs(line, index) == expected


# --- Đề xuất ---------------------------------------------------------------------------------


def test_current_laws_give_no_finding_but_are_listed(kb, index):
    findings, bases = _check(kb, index, CURRENT, _profile("mua_ban_hang_hoa", "ben_mua"))
    assert findings == []
    # vbpl.vn: Luật Thương mại 2005 đã bị sửa / bãi bỏ một số điều — vẫn là văn bản đang áp dụng
    assert [(b.code, b.status) for b in bases] == [
        ("BLDS2015", "con_hieu_luc"),
        ("LTM2005", "het_hieu_luc_mot_phan"),
    ]


def test_expired_law_is_a_finding_with_the_repeal_as_legal_basis_and_a_replacement(kb, index):
    findings, bases = _check(kb, index, [BLDS2005])
    (finding,) = findings
    assert (finding.item, finding.article, finding.method, finding.outcome) == (
        "CC-01",
        PREAMBLE,
        "can_cu",
        "finding",
    )
    assert finding.quote == BLDS2005
    assert finding.legal_basis == ["BLDS2015#D689"]
    assert "đã hết hiệu lực từ ngày 01/01/2017 (Điều 689 Bộ luật Dân sự số 91/2015/QH13)" in (
        finding.explanation
    )
    assert finding.proposal.kind == "thay" and finding.proposal.before == BLDS2005
    assert finding.proposal.after == "Căn cứ Bộ luật Dân sự số 91/2015/QH13;"
    assert bases[0].replaced_by == "Bộ luật Dân sự số 91/2015/QH13"


def test_decree_replacement_is_cited_with_date_issuer_and_title(kb, index):
    (finding,) = _check(kb, index, [ND44])[0]
    assert finding.legal_basis == ["ND145_2020#D114.2.b"]
    assert "vbpl.vn (30/12/2026) vẫn ghi “Còn hiệu lực” — chưa cập nhật" in finding.explanation
    assert finding.proposal.after == ND145


def test_law_expired_only_on_vbpl_has_no_legal_basis_but_says_where_it_comes_from(kb, index):
    line = "Căn cứ Luật Thương mại năm 1997;"
    (finding,) = _check(kb, index, [line], _profile("mua_ban_hang_hoa", "ben_mua"))[0]
    assert finding.legal_basis == []
    assert "vbpl.vn, 30/12/2026: “Hết hiệu lực toàn bộ”" in finding.explanation
    assert finding.proposal.after == "Căn cứ Luật Thương mại số 36/2005/QH11;"


def test_explanation_uses_the_date_each_document_was_checked(kb):
    """`corpus status --only` lấy lại một văn bản: lời giải thích ghi ngày của chính văn bản đó."""
    statuses = dict(kb.vbpl_status.documents)
    statuses["LTM1997"] = statuses["LTM1997"].model_copy(update={"checked": date(2027, 1, 5)})
    index = CitedLawIndex(kb.cited_laws, kb.vbpl_status.model_copy(update={"documents": statuses}))
    line = "Căn cứ Luật Thương mại năm 1997 và Nghị định số 44/2013/NĐ-CP;"
    (finding,) = _check(kb, index, [line], _profile("mua_ban_hang_hoa", "ben_mua"))[0]
    assert "vbpl.vn, 05/01/2027: “Hết hiệu lực toàn bộ”" in finding.explanation
    assert "vbpl.vn (30/12/2026) vẫn ghi “Còn hiệu lực”" in finding.explanation


def test_replacement_already_cited_means_no_rewrite(kb, index):
    line = "Căn cứ Bộ luật Lao động số 10/2012/QH13 và Bộ luật Lao động số 45/2019/QH14;"
    (finding,) = _check(kb, index, [line])[0]
    assert finding.proposal is None
    assert "Phần căn cứ đã có Bộ luật Lao động số 45/2019/QH14: nên bỏ văn bản cũ." in (
        finding.explanation
    )


def test_wrong_number_needs_review_without_a_proposal(kb, index):
    (finding,) = _check(kb, index, ["Căn cứ Bộ luật Dân sự số 45/2019/QH14;"])[0]
    assert finding.outcome == "needs_review" and finding.proposal is None
    assert "Số hiệu 45/2019/QH14 là của Bộ luật Lao động số 45/2019/QH14" in finding.explanation


def test_one_finding_per_line_and_bases_listed_once(kb, index):
    two = "Căn cứ Bộ luật Dân sự số 33/2005/QH11 và Luật Thương mại năm 1997;"
    ldn = "Căn cứ Luật Doanh nghiệp số 59/2020/QH14;"
    findings, bases = _check(kb, index, [two, ldn, ldn], _profile("dich_vu", "ben_mua"))
    (finding,) = findings
    assert finding.proposal.after == (
        "Căn cứ Bộ luật Dân sự số 91/2015/QH13 và Luật Thương mại số 36/2005/QH11;"
    )
    assert [b.code for b in bases] == ["BLDS2005", "LTM1997", "LDN2020"]


def test_no_catalogue_or_no_applicable_item_means_no_finding(kb, index):
    empty = CitedLawIndex(CitedLaws(documents={}), kb.vbpl_status)
    assert _check(kb, empty, [BLDS2005]) == ([], [])
    others = [i for i in kb.checklist.items if i.check_method != "can_cu"]
    findings, bases = check_legal_bases(_contract([BLDS2005]), _profile(), others, index)
    assert findings == [] and [b.status for b in bases] == ["het_hieu_luc"]


def test_preamble_findings_come_from_the_plan_step(kb, index):
    contract = _contract([BLDS2005, *CURRENT[1:]])
    plain = review_contract(
        contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy)
    )
    assert not any(f.method == "can_cu" for f in plain.findings) and plain.legal_bases == []

    base = review_contract(
        contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy), cited_laws=index
    )
    assert [f.item for f in base.findings if f.method == "can_cu"] == ["CC-01"]
    assert [b.code for b in base.legal_bases] == ["BLDS2005", "LTM2005"]


# --- Agent, duyệt, rà soát lại ------------------------------------------------------------


def _agent(kb, llm):
    return ContractAgent(llm, kb.taxonomy, kb.checklist.items, FakeLegal())


def _plan(kb, index, contract):
    return review_contract(
        contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy), cited_laws=index
    )


def test_agent_keeps_the_code_written_proposal(kb, index):
    contract = _contract([BLDS2005])
    llm = FakeLlm({})
    review = _agent(kb, llm).review(contract, _plan(kb, index, contract))
    (finding,) = [f for f in review.findings if f.method == "can_cu"]
    assert finding.proposal.after == "Căn cứ Bộ luật Dân sự số 91/2015/QH13;"
    # không lần gọi LLM viết đoạn sửa nào nhận rủi ro của phần căn cứ
    assert "Proposals" in {name for name, _ in llm.calls}  # có viết đoạn chèn cho rủi ro "thiếu"
    assert not any("CC-01" in body for body in llm.sent)


def test_accepted_proposal_is_applied_to_the_preamble():
    contract = _contract([BLDS2005, CURRENT[1]])
    change = Change(
        finding_id=1,
        item="CC-01",
        position=0,
        kind="thay",
        article=PREAMBLE,
        target=BLDS2005,
        text="Căn cứ Bộ luật Dân sự số 91/2015/QH13;",
    )
    updated, (result,) = apply_changes(contract, [change])
    assert result.applied and result.article == PREAMBLE
    assert updated.preamble == ["Căn cứ Bộ luật Dân sự số 91/2015/QH13;", CURRENT[1]]
    assert updated.articles == contract.articles

    missing = dataclasses.replace(change, target="Căn cứ Bộ luật Dân sự số 99/1999/QH10;")
    _, (result,) = apply_changes(contract, [missing])
    assert not result.applied and "phần căn cứ" in result.note


def _previous(kb, index, contract):
    agent = _agent(kb, FakeLlm({}))
    review = agent.review(contract, _plan(kb, index, contract))
    base = _plan(kb, index, contract)
    return agent, PreviousReview(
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


def test_preamble_finding_is_carried_only_while_identical(kb, index):
    v1 = _contract([BLDS2005, ND44])
    agent, previous = _previous(kb, index, v1)
    old_ids = {f.quote: n for n, f in previous.findings if f.method == "can_cu"}
    parts = agent.prepare(v1)[1]

    same = plan_reuse(previous, v1, _plan(kb, index, v1), parts, agent.items, agent.fingerprint)
    assert {line: f.carried_from for line, f in same.preamble.items()} == old_ids
    assert same.summary()["findings_carried"] >= 2

    # dòng ND 44 sửa thành ND 145: chỉ còn đề xuất cho dòng Bộ luật Dân sự 2005
    v2 = v1.model_copy(update={"preamble": [BLDS2005, ND145]})
    changed = plan_reuse(previous, v2, _plan(kb, index, v2), parts, agent.items, agent.fingerprint)
    assert set(changed.preamble) == {BLDS2005}

    review = _agent(kb, FakeLlm({})).review(v2, _plan(kb, index, v2), previous)
    (carried,) = [f for f in review.findings if f.method == "can_cu"]
    assert carried.carried_from == old_ids[BLDS2005]


# --- Kiểm tra danh mục -------------------------------------------------------------------


def _with_laws(kb, **changes):
    documents = dict(kb.cited_laws.documents)
    for code, law in changes.items():
        documents[code] = law
    return dataclasses.replace(kb, cited_laws=CitedLaws(documents=documents))


def test_real_catalogue_is_consistent(kb):
    report = validate_knowledge(kb)
    assert [e for e in report.errors if e.startswith("cited_laws")] == []
    # ND 123/2020: vbpl.vn ghi hết hiệu lực, chưa rõ văn bản thay thế
    assert "cited_laws ND123_2020: đã hết hiệu lực, chưa ghi văn bản thay thế" in report.todos


def test_catalogue_mistakes_are_reported(kb):
    blds = kb.cited_laws.documents["BLDS2005"]
    broken = _with_laws(
        kb,
        BLDS2005=blds.model_copy(update={"replaced_by": "KHONG_CO", "ended_on": date(2017, 1, 2)}),
        BLDS2015=kb.cited_laws.documents["BLDS2015"].model_copy(update={"number": "91/2016/QH13"}),
        LTM2005=kb.cited_laws.documents["LTM2005"].model_copy(update={"replaced_by": "BLDS2015"}),
        MOI=CitedLaw(number="33/2005/QH11", doc_type="Luật", name="Luật Mới", vbpl="https://x"),
    )
    errors = validate_knowledge(broken).errors
    expected = [
        "cited_laws BLDS2005: replaced_by 'KHONG_CO' không có trong danh mục",
        "cited_laws BLDS2005: ended_on 2017-01-02 khác ngày có hiệu lực của BLDS2015 (2017-01-01)",
        "cited_laws BLDS2015: số hiệu '91/2016/QH13', vbpl.vn ghi '91/2015/QH13'",
        "cited_laws BLDS2015: số hiệu / loại khác legal_sources.yaml (91/2015/QH13)",
        "cited_laws MOI: chưa có tình trạng trên vbpl.vn — chạy `legal-agent corpus status`",
        "cited_laws: MOI trùng '33/2005/QH11' với BLDS2005",
    ]
    for message in expected:
        assert message in errors
    assert any(
        e.startswith("cited_laws LTM2005: có replaced_by nhưng chưa hết hiệu lực") for e in errors
    )


def test_vbpl_status_must_match_the_catalogue(kb):
    statuses = dict(kb.vbpl_status.documents)
    statuses["LDN2020"] = statuses["LDN2020"].model_copy(update={"doc_type": "Nghị định"})
    statuses.pop("LGDDT2023")
    broken = dataclasses.replace(
        kb, vbpl_status=kb.vbpl_status.model_copy(update={"documents": statuses})
    )
    errors = validate_knowledge(broken).errors
    assert "cited_laws LDN2020: loại 'Luật', vbpl.vn ghi 'Nghị định'" in errors
    assert any(
        e.startswith("cited_laws LGDDT2023: chưa có tình trạng trên vbpl.vn") for e in errors
    )


def test_repeal_text_must_name_the_document_and_say_it_ended(kb):
    def cite(ref):
        if ref == "BLDS2015#D689":
            return "Bộ luật dân sự số 33/2005/QH11 hết hiệu lực kể từ ngày Bộ luật này có hiệu lực."
        if ref.startswith("LTTTM2010"):  # số hiệu khác (03/2003) cũng được
            return "Pháp lệnh trọng tài thương mại số 03/2003/PL-UBTVQH11 hết hiệu lực."
        if ref.startswith("BLLD2019"):
            return "Bộ luật này có hiệu lực thi hành từ ngày 01 tháng 01 năm 2021."
        raise KeyError(ref)

    errors = check_cited_law_texts(kb, cite)
    assert not any(e.startswith(("cited_laws BLDS2005", "cited_laws PLTTTM2003")) for e in errors)
    assert (
        "cited_laws BLLD2012: nguyên văn BLLD2019#D220.1 không ghi '10/2012/QH13' hết hiệu lực"
        in (errors)
    )
    assert any(e.startswith("cited_laws LDN2014: không đọc được LDN2020#D217.2") for e in errors)


def test_vbpl_status_fields(kb):
    status = kb.vbpl_status.documents["BLDS2005"]
    assert isinstance(status, VbplStatus)
    assert (status.number, status.doc_type, status.legal_force) == (
        "33/2005/QH11",
        "Bộ luật",
        "NotInForce",
    )
    assert kb.vbpl_status.checked == date(2026, 12, 30)


def test_preamble_item_is_not_a_company_policy(kb):
    item = next(i for i in kb.checklist.items if i.id == "CC-01")
    assert item.check_method == "can_cu" and item.legal_basis == []
    assert not item.is_policy and item.is_settled


def test_basis_line_misread_by_ocr_is_still_checked(index):
    """Bản scan mờ: OCR đọc "Căn cứ" thành "Cân cử", sai dấu trong tên luật (việc 7.3)."""
    assert _refs("Cân cử Bộ luật Lao động số 10/2012/QH13;", index) == [
        ("Bộ luật Lao động số 10/2012/QH13", "het_hieu_luc", "BLLD2012")
    ]
    assert _refs("Cần cử Bộ luật Lao đông số 45/2019/QH14:", index) == [
        ("Bộ luật Lao đông số 45/2019/QH14", "het_hieu_luc_mot_phan", "BLLD2019")
    ]
