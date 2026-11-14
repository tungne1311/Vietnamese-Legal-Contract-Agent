"""Rà soát không cần LLM: Plan, loại điều khoản, rủi ro kiểu "thiếu"."""

import pytest
from fake_retrieval import FakeEmbedder

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contract_reader.models import ParsedArticle, ParsedContract, ParsedParty
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.review import ClauseClassifier, LabelledExample, detect_profile, review_contract
from legal_agent.review.evaluation import score_review, summarize


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def titles(kb):
    classifier = ClauseClassifier(kb.taxonomy)
    return lambda title, contract_type="mua_ban_hang_hoa": classifier.from_title(
        title, contract_type
    )


def _party(role, label, name, *details, is_x=False):
    return ParsedParty(role=role, label=label, name=name, details=list(details), is_x=is_x)


def _contract(title, a, b, articles=()):
    return ParsedContract(
        source="t.docx", source_format="docx", title=title, parties=[a, b], articles=list(articles)
    )


COMPANY = [("Mã số doanh nghiệp", "0109000001"), ("Địa chỉ", "Hà Nội"), ("Người đại diện", "Ông A")]


# --- Plan --------------------------------------------------------------------------


def test_profile_from_title_and_party_labels(kb):
    labour = _contract(
        "HỢP ĐỒNG LAO ĐỘNG",
        _party("A", "NGƯỜI SỬ DỤNG LAO ĐỘNG (Bên A):", "CÔNG TY X", is_x=True),
        _party("B", "NGƯỜI LAO ĐỘNG (Bên B):", "Ông Trần Văn C"),
    )
    assert detect_profile(labour, kb.taxonomy).model_dump(exclude={"reasons"}) == {
        "contract_type": "lao_dong",
        "x_role": "nsdld",
        "condition": None,
    }
    # "CUNG CẤP DỊCH VỤ" là dịch vụ; nhãn "sử dụng dịch vụ tư vấn" → X là bên mua
    service = _contract(
        "HỢP ĐỒNG CUNG CẤP DỊCH VỤ TƯ VẤN",
        _party("A", "BÊN A (Bên tư vấn):", "Bà Nguyễn Thị D", ("Số định danh cá nhân", "0011")),
        _party("B", "BÊN B (Bên sử dụng dịch vụ tư vấn):", "CÔNG TY X", is_x=True),
    )
    profile = detect_profile(service, kb.taxonomy)
    assert (profile.contract_type, profile.x_role, profile.condition) == (
        "dich_vu",
        "ben_mua",
        "dan_su",
    )
    assert any("Bà Nguyễn Thị D là cá nhân" in r for r in profile.reasons)
    sale = _contract(
        "HỢP ĐỒNG MUA BÁN THIẾT BỊ ĐÃ QUA SỬ DỤNG",
        _party("A", "BÊN MUA (Bên A):", "CÔNG TY THU HỒI", *COMPANY),
        _party("B", "BÊN BÁN (Bên B):", "CÔNG TY X", *COMPANY, is_x=True),
    )
    assert detect_profile(sale, kb.taxonomy).x_role == "ben_ban"


def test_unknown_contract_type_is_left_for_a_human(kb):
    odd = _contract(
        "BIÊN BẢN GHI NHỚ", _party("A", "BÊN A:", "CÔNG TY X"), _party("B", "BÊN B:", "Y")
    )
    profile = detect_profile(odd, kb.taxonomy)
    assert profile.contract_type is None and profile.x_role is None
    assert "cần người duyệt chọn" in profile.reasons[0]


# --- loại điều khoản ------------------------------------------------------------------


def test_title_matching_prefers_long_phrases_and_allows_two_types(titles):
    assert titles("Phạt vi phạm và bồi thường thiệt hại") == ["phat_vi_pham", "boi_thuong"]
    assert titles("Giao hàng, chuyển rủi ro và quyền sở hữu") == ["giao_nhan_tien_do"]
    assert titles("Quyền sở hữu trí tuệ") == ["so_huu_tri_tue"]
    assert titles("Chuyển giao nghĩa vụ") == ["chuyen_nhuong"]
    assert titles("Trách nhiệm của Bên A") == ["quyen_nghia_vu"]  # “Bên A” không phải chu_the


def test_title_types_follow_the_contract_type(titles):
    assert titles("Hiệu lực hợp đồng") == ["hieu_luc_gia_han"]
    assert titles("Hiệu lực hợp đồng", "lao_dong") == ["dieu_khoan_cuoi"]
    assert titles("Thời hạn hợp đồng và thử việc", "lao_dong") == [
        "ld_loai_thoi_han",
        "ld_thu_viec",
    ]
    assert titles("Chế độ làm việc", "dich_vu") == []  # tên không nói lên gì → tầng 2


def test_content_tier_learns_from_labelled_articles_of_other_contracts(kb):
    examples = [
        LabelledExample(
            "HD-1", "dich_vu", "Bảo mật\nKhông tiết lộ thông tin mật cho bên thứ ba", ("bao_mat",)
        ),
        LabelledExample(
            "HD-2",
            "dich_vu",
            "Thanh toán\nBên A thanh toán phí dịch vụ hằng tháng",
            ("gia_thanh_toan",),
        ),
    ]
    classifier = ClauseClassifier(kb.taxonomy, examples, FakeEmbedder())
    text = "Bên B không tiết lộ thông tin mật cho bên thứ ba"
    assert classifier.classify("Cam kết khác", text, "dich_vu") == (["bao_mat"], "content")
    # chấm công bằng: không được dùng nhãn của chính hợp đồng đang chấm
    assert classifier.classify("Cam kết khác", text, "dich_vu", exclude_source="HD-1")[0] == [
        "gia_thanh_toan"
    ]


# --- rủi ro “thiếu” -------------------------------------------------------------------


def _review(kb, contract):
    return review_contract(contract, kb.taxonomy, kb.checklist.items, ClauseClassifier(kb.taxonomy))


def test_missing_clauses_and_party_details_are_reported(kb):
    contract = _contract(
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        _party("A", "BÊN MUA (Bên A):", "CÔNG TY X", *COMPANY, is_x=True),
        _party("B", "BÊN BÁN (Bên B):", "CÔNG TY Y", ("Địa chỉ", "Hà Nội")),
        [ParsedArticle(number="1", title="Phạt vi phạm", lines=["Phạt 8%."])],
    )
    findings = {f.item: f for f in _review(kb, contract).findings}
    assert "CH-12" not in findings  # có Điều phạt vi phạm
    assert "CH-20" in findings and "bất khả kháng" in findings["CH-20"].explanation.lower()
    assert "mã số doanh nghiệp" in findings["CH-01"].explanation  # Bên B thiếu MST, đại diện
    assert (
        "người đại diện" in findings["CH-01"].explanation
        and "Bên B" in findings["CH-01"].explanation
    )


def test_buyer_only_items_are_skipped_when_x_sells(kb):
    contract = _contract(
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        _party("A", "BÊN MUA (Bên A):", "CÔNG TY Y", *COMPANY),
        _party("B", "BÊN BÁN (Bên B):", "CÔNG TY X", *COMPANY, is_x=True),
    )
    items = {f.item for f in _review(kb, contract).findings}
    assert "CH-12" not in items  # thiếu phạt vi phạm chỉ là rủi ro khi X là bên mua
    assert "CH-20" in items


def test_labour_contract_checks_employee_details(kb):
    contract = _contract(
        "HỢP ĐỒNG LAO ĐỘNG",
        _party(
            "A",
            "NGƯỜI SỬ DỤNG LAO ĐỘNG:",
            "CÔNG TY X",
            ("Địa chỉ", "Hà Nội"),
            ("Người giao kết", "Bà B – Chức danh: Giám đốc"),
            is_x=True,
        ),
        _party("B", "NGƯỜI LAO ĐỘNG:", "Ông Trần Văn C", ("Nơi cư trú", "Hà Nội")),
    )
    ld01 = next(f for f in _review(kb, contract).findings if f.item == "LD-01")
    assert "ngày sinh" in ld01.explanation and "Bên A" not in ld01.explanation


# --- chấm điểm + chạy trên bộ hợp đồng thử ----------------------------------------------


def test_every_test_contract_is_profiled_and_no_missing_risk_is_skipped(kb, tmp_path):
    docs = load_contracts(REPO_ROOT / "data" / "contracts")
    classifier = ClauseClassifier(kb.taxonomy)
    scores = []
    for doc in docs:
        render_docx(doc, path := tmp_path / f"{doc.id}.docx")
        parsed = read_contract(
            path,
            x_tax_codes=["0100000001", "0100000002", "0100000003", "0100000004"],
            x_name_pattern=r"(?<!\w)X(?!\w)",
        )
        result = review_contract(parsed, kb.taxonomy, kb.checklist.items, classifier)
        scores.append(score_review(result, doc, kb.checklist.items))
    s = summarize(scores)
    assert (s["contract_type"], s["x_role"], s["condition"]) == (1.0, 1.0, 1.0)
    assert s["missing_recall"] == 1.0  # không bỏ sót rủi ro “thiếu” nào
    assert s["missing_false"] <= 3  # chỉ tầng 1 (tên Điều); có tầng 2 còn 1
    assert s["precision"] >= 0.97


def test_household_employer_and_sinh_ngay_in_labour_contracts(kb):
    """Hợp đồng thật: NSDLĐ là hộ gia đình (chỉ cần tên, địa chỉ); "Sinh ngày:" = ngày sinh."""
    from legal_agent.review.checks import _party_gaps

    household = _party(
        "A",
        "BÊN A: NGƯỜI SỬ DỤNG LAO ĐỘNG",
        "Lê Văn Hùng",
        ("Địa chỉ nơi cư trú", "xã An Bình"),
        ("Số thẻ Căn cước công dân", "0011"),
        is_x=True,
    )
    worker = _party(
        "B",
        "BÊN B: NGƯỜI LAO ĐỘNG",
        "Trần Thị Mai",
        ("Địa chỉ nơi cư trú", "xã An Bình"),
        ("Số thẻ Căn cước công dân", "0012"),
    )
    assert _party_gaps([household, worker], labour=True) == [
        "ngày sinh, giới tính của Bên B (Trần Thị Mai)"
    ]
    worker.details += [("Sinh ngày", "01/01/2000"), ("Giới tính", "Nữ")]
    assert _party_gaps([household, worker], labour=True) == []
