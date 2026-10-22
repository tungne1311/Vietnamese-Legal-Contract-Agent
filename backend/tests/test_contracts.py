"""Hợp đồng mẫu / hợp đồng thử: kiểm tra nhãn khớp nội dung, sinh .docx, bộ đề tìm kiếm."""

import pytest
from docx import Document

from legal_agent.config import REPO_ROOT
from legal_agent.contracts import (
    ContractFileError,
    ExpectedFinding,
    load_contract,
    load_contracts,
    render_docx,
    validate_contracts,
)
from legal_agent.contracts.models import ContractDoc, NotExpected
from legal_agent.knowledge import load_knowledge
from legal_agent.retrieval.evaluation import build_contract_cases

CONTRACTS_DIR = REPO_ROOT / "data" / "contracts"
PENALTY_12 = "9.2. Bên vi phạm các nghĩa vụ khác của Hợp đồng chịu phạt 12% giá trị hợp đồng."


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def template() -> ContractDoc:
    return load_contract(CONTRACTS_DIR / "templates" / "MAU-MB.yaml")


def _as_test(template: ContractDoc, **update) -> ContractDoc:
    """Biến mẫu thành hợp đồng thử (chưa cài rủi ro nào)."""
    fields = {"id": "HD-T", "kind": "test", "scenario": "sua_mau_x"} | update
    return template.model_copy(update=fields)


def _with_penalty_12(template: ContractDoc) -> ContractDoc:
    articles = [
        a.model_copy(
            update={
                "paragraphs": [p if not p.startswith("9.2.") else PENALTY_12 for p in a.paragraphs]
            }
        )
        for a in template.articles
    ]
    return _as_test(template, articles=articles)


def _without(template: ContractDoc, clause_type: str) -> list:
    return [a for a in template.articles if clause_type not in a.clause_types]


def _errors(docs, kb) -> list[str]:
    return validate_contracts(docs, kb)[0].errors


def test_templates_are_consistent_with_taxonomy_and_checklist(kb):
    templates = [load_contract(p) for p in sorted((CONTRACTS_DIR / "templates").glob("*.yaml"))]
    assert {d.contract_type for d in templates} == {"mua_ban_hang_hoa", "dich_vu", "lao_dong"}
    assert _errors(templates, kb) == []


def test_real_contract_dataset_is_consistent(kb):
    docs = load_contracts(CONTRACTS_DIR)
    assert _errors(docs, kb) == []
    assert all(d.kind == "template" or d.id.startswith("HD-") for d in docs)


def test_template_missing_a_mandatory_clause_is_rejected(template, kb):
    broken = template.model_copy(update={"articles": _without(template, "bat_kha_khang")})
    assert "MAU-MB: mẫu thiếu loại điều khoản bắt buộc 'bat_kha_khang'" in _errors([broken], kb)


def test_planted_risk_with_matching_quote_passes(template, kb):
    doc = _with_penalty_12(template).model_copy(
        update={
            "expected": [
                ExpectedFinding(
                    item="CH-13", article="9", quote="phạt 12% giá trị", note="12% > 8%"
                )
            ]
        }
    )
    report, coverage = validate_contracts([doc], kb)
    assert report.errors == []
    assert coverage.positives["CH-13"] == 1


def test_quote_must_be_verbatim_from_the_labelled_article(template, kb):
    doc = _with_penalty_12(template).model_copy(
        update={
            "expected": [
                ExpectedFinding(item="CH-13", article="10", quote="phạt 12%", note="sai Điều")
            ]
        }
    )
    assert "HD-T: expected #1 (CH-13): quote không có trong Điều 10" in _errors([doc], kb)


def test_item_must_apply_to_the_contract(template, kb):
    # CH-06 chỉ cho hợp đồng dân sự; CH-12 chỉ khi X là bên mua
    civil_only = ExpectedFinding(item="CH-06", article="3", quote="lãi suất", note="…")
    buyer_only = ExpectedFinding(item="CH-12", note="…")
    assert any(
        "CH-06): item không áp dụng" in e
        for e in _errors([_as_test(template, expected=[civil_only])], kb)
    )
    seller = _as_test(template, x_role="ben_ban", expected=[buyer_only])
    assert any("CH-12): item không áp dụng" in e for e in _errors([seller], kb))


def test_missing_clause_must_be_labelled_and_label_needs_no_article(template, kb):
    without_fm = _as_test(template, articles=_without(template, "bat_kha_khang"))
    assert "HD-T: không có điều khoản 'bat_kha_khang' nhưng thiếu nhãn CH-20" in _errors(
        [without_fm], kb
    )
    labelled = without_fm.model_copy(
        update={"expected": [ExpectedFinding(item="CH-20", note="Thiếu điều khoản bất khả kháng")]}
    )
    assert _errors([labelled], kb) == []
    with_article = labelled.model_copy(
        update={"expected": [ExpectedFinding(item="CH-20", article="12", note="…")]}
    )
    assert any("article phải bỏ trống" in e for e in _errors([with_article], kb))


def test_missing_label_on_a_clause_that_exists_is_rejected(template, kb):
    doc = _as_test(template, expected=[ExpectedFinding(item="CH-20", note="…")])
    assert any("nhãn 'thiếu bat_kha_khang' nhưng hợp đồng có" in e for e in _errors([doc], kb))


def test_accept_also_must_name_another_applicable_item(template, kb):
    def doc(*others: str) -> ContractDoc:
        finding = ExpectedFinding(
            item="CH-13", article="9", quote="phạt 12%", note="…", accept_also=list(others)
        )
        return _with_penalty_12(template).model_copy(update={"expected": [finding]})

    assert _errors([doc("CH-14")], kb) == []
    errors = _errors([doc("CH-13", "KHONG-CO", "CH-06")], kb)
    assert any("accept_also 'CH-13' không hợp lệ" in e for e in errors)
    assert any("accept_also 'KHONG-CO' không hợp lệ" in e for e in errors)
    assert any("accept_also 'CH-06' không áp dụng" in e for e in errors)  # CH-06: dân sự


def test_trap_cannot_also_be_a_planted_risk(template, kb):
    doc = _with_penalty_12(template).model_copy(
        update={
            "expected": [ExpectedFinding(item="CH-13", article="9", quote="phạt 12%", note="…")],
            "not_expected": [NotExpected(item="CH-13", reason="…")],
        }
    )
    assert any("vừa là rủi ro vừa là bẫy" in e for e in _errors([doc], kb))


def test_id_must_match_file_name(tmp_path):
    source = (CONTRACTS_DIR / "templates" / "MAU-MB.yaml").read_text(encoding="utf-8")
    (tmp_path / "SAI-TEN.yaml").write_text(source, encoding="utf-8")
    with pytest.raises(ContractFileError, match="phải trùng tên file"):
        load_contract(tmp_path / "SAI-TEN.yaml")


def test_render_docx_contains_headings_parties_and_appendix_table(template, tmp_path):
    path = tmp_path / "MAU-MB.docx"
    render_docx(template.model_copy(update={"heading_style": "dieu_colon_upper"}), path)
    document = Document(str(path))
    texts = [p.text for p in document.paragraphs]
    assert "HỢP ĐỒNG MUA BÁN HÀNG HÓA" in texts
    assert "CÔNG TY CỔ PHẦN TẬP ĐOÀN X" in texts
    assert "ĐIỀU 9: PHẠT VI PHẠM VÀ BỒI THƯỜNG THIỆT HẠI" in texts
    assert PENALTY_12 not in texts and template.article("9").paragraphs[1] in texts
    header = [c.text for c in document.tables[-1].rows[0].cells]
    assert header[:2] == ["STT", "Tên hàng hóa"]  # bảng danh mục hàng hóa ở Phụ lục 01


def test_contract_eval_cases_use_the_article_text_as_query(template, kb):
    doc = _with_penalty_12(template).model_copy(
        update={
            "articles": _without(_with_penalty_12(template), "bat_kha_khang"),
            "expected": [
                ExpectedFinding(item="CH-13", article="9", quote="phạt 12%", note="…"),
                ExpectedFinding(item="CH-20", note="thiếu — không có Điều để tìm"),
                ExpectedFinding(item="CH-16", article="9", quote="phạt 12%", note="chính sách"),
            ],
        }
    )
    cases = build_contract_cases([doc], kb.checklist.items)
    assert [c.item_id for c in cases] == ["HD-T:CH-13"]  # CH-16 không có căn cứ luật
    assert cases[0].query.startswith("Phạt vi phạm và bồi thường thiệt hại\n9.1.")
    assert cases[0].refs == ("LTM2005#D301", "LTM2005#D266")
    assert cases[0].contract_types == ("mua_ban_hang_hoa",)
