"""Rà soát không cần LLM: Plan, loại điều khoản, rủi ro kiểu "thiếu"."""

import pytest
from fake_retrieval import FakeEmbedder

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import read_contract
from legal_agent.contract_reader.models import ParsedArticle, ParsedContract, ParsedParty
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.review import ClauseClassifier, LabelledExample, detect_profile, review_contract
from legal_agent.review.classify import clause_units, paragraph_label, split_clause_examples
from legal_agent.review.evaluation import score_review, summarize
from legal_agent.review.models import ArticleTypes, ClauseTopic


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


def test_transport_of_goods_is_a_service(kb):
    # "HÀNG HOÁ" (bỏ dấu kiểu mới) chỉ là đối tượng được chở; hợp đồng là dịch vụ vận chuyển
    transport = _contract(
        "HỢP ĐỒNG VẬN CHUYỂN HÀNG HOÁ",
        _party("A", "BÊN A (BÊN THUÊ VẬN CHUYỂN)", "CÔNG TY X", *COMPANY, is_x=True),
        _party("B", "BÊN B (BÊN VẬN CHUYỂN)", "CÔNG TY Y", *COMPANY),
    )
    profile = detect_profile(transport, kb.taxonomy)
    assert (profile.contract_type, profile.x_role) == ("dich_vu", "ben_mua")
    carrier = transport.with_x_party("B")
    assert detect_profile(carrier, kb.taxonomy).x_role == "ben_ban"


def test_generic_title_falls_back_to_lead_in_then_subject_article(kb):
    # Hợp đồng theo đấu thầu: tên chung chung, hai bên là "Chủ đầu tư" và "Nhà thầu"
    procurement = _contract(
        "HỢP ĐỒNG KINH TẾ",
        _party("A", "CHỦ ĐẦU TƯ (BÊN A)", "TRƯỜNG TIỂU HỌC Z", *COMPANY, is_x=True),
        _party("B", "NHÀ THẦU (BÊN B)", "CÔNG TY Y", *COMPANY),
        [ParsedArticle(number="1", title="Đối tượng hợp đồng", lines=["Bên B cung cấp vật tư."])],
    )
    profile = detect_profile(procurement, kb.taxonomy)
    assert (profile.contract_type, profile.x_role) == ("mua_ban_hang_hoa", "ben_mua")
    assert "Điều 1 (Đối tượng hợp đồng)" in profile.reasons[0]
    assert detect_profile(procurement.with_x_party("B"), kb.taxonomy).x_role == "ben_ban"
    # câu dẫn có trước Điều đối tượng
    lead_in = procurement.model_copy(
        update={"lead_in": "Hai bên thỏa thuận ký kết hợp đồng dịch vụ vệ sinh như sau:"}
    )
    profile = detect_profile(lead_in, kb.taxonomy)
    assert profile.contract_type == "dich_vu" and "câu dẫn" in profile.reasons[0]
    # Điều đối tượng nằm sau 3 Điều đầu thì không xét ("Phạm vi bảo hành" ở cuối hợp đồng)
    filler = [ParsedArticle(number=str(n), title=f"Điều khoản {n}", lines=["…"]) for n in (1, 2, 3)]
    late = procurement.model_copy(update={"articles": filler + procurement.articles})
    assert detect_profile(late, kb.taxonomy).contract_type is None


def test_non_profit_party_is_commercial_only_when_the_contract_chooses_commercial_law(kb):
    # Điều 1.3 LTM: đơn vị không nhằm mục đích sinh lợi chỉ theo Luật Thương mại khi chọn áp dụng
    school = _contract(
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        _party("A", "BÊN MUA (BÊN A)", "Trường Tiểu học Z", *COMPANY, is_x=True),
        _party("B", "BÊN BÁN (BÊN B)", "CÔNG TY Y", *COMPANY),
    )

    def condition(*preamble, articles=()):
        update = {"preamble": list(preamble)}
        if articles:
            update["articles"] = list(articles)
        profile = detect_profile(school.model_copy(update=update), kb.taxonomy)
        return profile.condition, profile.reasons[-1]

    civil, reason = condition("Căn cứ Bộ luật Dân sự ngày 24 tháng 11 năm 2015;")
    assert civil == "dan_su" and "Trường Tiểu học Z (Bên A)" in reason and "Điều 1.3" in reason
    chosen, _ = condition(
        "Căn cứ Bộ luật Dân sự ngày 24 tháng 11 năm 2015;",
        "Căn cứ Luật Thương mại ngày 14 tháng 6 năm 2005;",
    )
    assert chosen == "thuong_mai"
    # chọn Luật Thương mại ở điều khoản áp dụng luật cũng tính
    in_body, _ = condition(
        "Căn cứ Bộ luật Dân sự năm 2015;",
        articles=[
            ParsedArticle(
                number="9",
                title="Luật áp dụng",
                lines=["Hợp đồng này được điều chỉnh bởi Luật Thương mại."],
            )
        ],
    )
    assert in_body == "thuong_mai"
    # không viện dẫn luật nào: giữ thương mại nhưng nhắc người duyệt
    unknown, reason = condition()
    assert unknown == "thuong_mai" and "cần người duyệt kiểm tra" in reason
    # trường tư thục sinh lợi như doanh nghiệp
    private = school.model_copy(deep=True)
    private.parties[0].name = "TRƯỜNG MẦM NON TƯ THỤC HOA SEN"
    private.preamble = ["Căn cứ Bộ luật Dân sự năm 2015;"]
    assert detect_profile(private, kb.taxonomy).condition == "thuong_mai"


def test_staff_mentioned_in_the_subject_article_is_not_a_labour_contract(kb):
    guards = _contract(
        "HỢP ĐỒNG",
        _party("A", "BÊN A", "CÔNG TY X", *COMPANY, is_x=True),
        _party("B", "BÊN B", "CÔNG TY Y", *COMPANY),
        [
            ParsedArticle(
                number="1",
                title="Nội dung công việc",
                lines=["Bên B bố trí người lao động bảo vệ tòa nhà của Bên A."],
            )
        ],
    )
    assert detect_profile(guards, kb.taxonomy).contract_type is None


def test_fold_moves_new_style_tones_only_at_the_end_of_a_syllable():
    from legal_agent.review.profile import _fold

    assert _fold("hàng  hoá") == "HÀNG HÓA"
    assert _fold("thuỷ sản") == "THỦY SẢN"
    assert _fold("khoản") == "KHOẢN"  # dấu đã ở đúng chỗ khi có phụ âm cuối
    assert _fold("quý") == "QUÝ"  # "qu" là phụ âm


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


# --- chủ đề theo từng đoạn ------------------------------------------------------------


@pytest.mark.parametrize(
    ("line", "label"),
    [
        (
            "- Chế độ nâng lương (ghi rõ thời gian, điều kiện nếu có):..........",
            "Chế độ nâng lương",
        ),
        ("2.2 Tiến độ thanh toán :", "Tiến độ thanh toán"),
        ("- Hỗ trợ học nghề, học văn hóa (nếu có)...............", "Hỗ trợ học nghề, học văn hóa"),
        ("15.1 Hợp đồng này có hiệu lực kể từ ngày ký.", None),  # câu văn, không phải nhãn
        ("1.3. “Biên bản bàn giao”: là biên bản do hai Bên ký.", None),  # định nghĩa
    ],
)
def test_paragraph_label(line, label):
    assert paragraph_label(line) == label


def test_topics_labelled_inside_an_article_are_found_without_embeddings(kb):
    classifier = ClauseClassifier(kb.taxonomy)
    lines = [
        "- Mức lương:........................... đồng/tháng",
        "- Khoản tiền bằng mức đóng bảo hiểm y tế, bảo hiểm xã hội thuộc trách nhiệm của người "
        "sử dụng lao động trả cho người lao động cùng kỳ trả lương:.............. đồng.",
        "- Chế độ nâng lương (ghi rõ thời gian, điều kiện nếu có):....................",
        "- Hỗ trợ học nghề, học văn hóa (nếu có)......................................",
    ]
    confident, mentioned = classifier.paragraph_topics(lines, "lao_dong")
    assert confident == ["ld_tien_luong", "ld_nang_luong", "ld_bao_hiem", "ld_dao_tao"]
    assert mentioned == []


# khá giống Điều mẫu về thanh toán (0,72 với FakeEmbedder) nhưng chưa tới mức "chắc chắn"
PAYMENT_SENTENCE = (
    "Ngay sau khi ký, Bên A thanh toán đầy đủ phí dịch vụ hằng tháng cho Bên B theo gói đã đăng ký"
)


def _payment_classifier(kb):
    examples = [
        LabelledExample(
            "HD-1", "dich_vu", "Bên A thanh toán phí dịch vụ hằng tháng", ("gia_thanh_toan",)
        ),
        LabelledExample("HD-2", "dich_vu", "Không tiết lộ thông tin mật", ("bao_mat",)),
    ]
    return ClauseClassifier(kb.taxonomy, examples, FakeEmbedder())


def test_topic_mentioned_in_a_paragraph_needs_both_a_phrase_and_a_similar_example(kb):
    classifier = _payment_classifier(kb)

    def topics(line):
        return classifier.paragraph_topics([line], "dich_vu")

    # gần như trùng một Điều mẫu → chắc chắn
    assert topics("Bên A thanh toán phí dịch vụ hằng tháng") == (["gia_thanh_toan"], [])
    # có cụm "thanh toán" và khá giống Điều mẫu về thanh toán → có nhắc tới
    assert topics(PAYMENT_SENTENCE) == (
        [],
        ["gia_thanh_toan"],
    )
    # có cụm "thanh toán" nhưng đoạn nói chuyện khác → không tính
    assert topics("Tranh chấp về thanh toán do Tòa án có thẩm quyền giải quyết") == ([], [])


def test_sub_topics_stop_false_missing_clauses_and_add_questions(kb):
    payment = f"2.3. {PAYMENT_SENTENCE}"
    contract = _contract(
        "HỢP ĐỒNG DỊCH VỤ",
        _party("A", "BÊN A (Bên sử dụng dịch vụ):", "CÔNG TY X", *COMPANY, is_x=True),
        _party("B", "BÊN B (Bên cung cấp dịch vụ):", "CÔNG TY Y", *COMPANY),
        [
            ParsedArticle(number="1", title="Bảo mật", lines=[payment]),
            ParsedArticle(number="2", title="Điều khoản thi hành", lines=[payment]),
        ],
    )
    result = review_contract(contract, kb.taxonomy, kb.checklist.items, _payment_classifier(kb))
    by_number = {a.article: a for a in result.articles}
    # Điều có tên rõ chủ đề: chỉ ghi nhận "có nhắc tới"; Điều "chứa đủ thứ": đem ra hỏi luôn
    assert (by_number["1"].also, by_number["1"].mentioned) == ([], ["gia_thanh_toan"])
    assert by_number["2"].asked_types == ["dieu_khoan_cuoi", "gia_thanh_toan"]
    assert "CH-04" not in {f.item for f in result.findings}  # không báo thiếu "Giá và thanh toán"


# --- chủ đề theo từng khoản (tầng 4, việc 5.6) ----------------------------------------


def test_clause_units_follow_the_contract_reader():
    lines = [
        "1. Bên A thanh toán trong 30 ngày.",
        "Khoản tiền chậm trả chịu lãi.",
        "2. Bên B có nghĩa vụ:",
        "a) giao hàng đúng hạn;",
        "b) bảo hành 12 tháng.",
        "Hai Bên cam kết thực hiện đúng Hợp đồng.",
    ]
    assert [(u.label, u.marker, u.text) for u in clause_units(lines)] == [
        ("1", "1.", "Bên A thanh toán trong 30 ngày.\nKhoản tiền chậm trả chịu lãi."),
        ("2", "2.", "Bên B có nghĩa vụ:\na) giao hàng đúng hạn;\nb) bảo hành 12 tháng."),
        (None, None, "Hai Bên cam kết thực hiện đúng Hợp đồng."),  # đoạn sau danh sách điểm
    ]


def test_clause_examples_keep_only_the_named_type_in_a_mixed_article(kb):
    penalty = LabelledExample(
        "HD-1",
        "mua_ban_hang_hoa",
        "Phạt vi phạm và bồi thường thiệt hại",
        ("phat_vi_pham", "boi_thuong"),
        (
            "1. Bên vi phạm chịu phạt vi phạm 8% giá trị phần nghĩa vụ bị vi phạm.",
            "2. Bên vi phạm bồi thường thiệt hại thực tế phát sinh cho bên bị vi phạm.",
            "3. Hai Bên thực hiện đúng các cam kết đã thỏa thuận tại đây.",  # không biết loại nào
        ),
    )
    secrecy = LabelledExample(
        "HD-2",
        "mua_ban_hang_hoa",
        "Bảo mật",
        ("bao_mat",),
        ("1. Không tiết lộ thông tin mật cho bất kỳ bên thứ ba nào.", "2. Quá ngắn."),
    )
    found = split_clause_examples(kb.taxonomy, [penalty, secrecy])
    assert [(e.source, e.clause_types) for e in found] == [
        ("HD-1", ("phat_vi_pham",)),
        ("HD-1", ("boi_thuong",)),
        ("HD-2", ("bao_mat",)),  # Điều một loại: khoản đủ dài mang loại của Điều
    ]
    assert found[0].text.startswith("Bên vi phạm chịu phạt")  # bỏ số khoản


PAYMENT_CLAUSE = "Bên A thanh toán phí dịch vụ hằng tháng bằng chuyển khoản trong vòng 30 ngày"
SECRET_CLAUSE = "Bên B không tiết lộ thông tin mật của Bên A cho bất kỳ bên thứ ba nào"


def _clause_classifier(kb):
    clauses = [
        LabelledExample("HD-1", "dich_vu", PAYMENT_CLAUSE, ("gia_thanh_toan",)),
        LabelledExample("HD-2", "dich_vu", SECRET_CLAUSE, ("bao_mat",)),
    ]
    return ClauseClassifier(kb.taxonomy, embedder=FakeEmbedder(), clause_examples=clauses)


def test_a_clause_on_another_topic_adds_that_topic(kb):
    classifier = _clause_classifier(kb)
    lines = [
        "1. Bên B giữ bí mật mọi thông tin mật của Bên A.",
        "2. Bên A thanh toán phí dịch vụ hằng tháng bằng chuyển khoản trong 15 ngày.",  # 0,92
        "3. Tranh chấp giải quyết tại Tòa án nhân dân có thẩm quyền.",  # không giống khoản nào
        "4. Không áp dụng.",  # quá ngắn để xếp loại
    ]
    assert classifier.clause_topics(lines, ["bao_mat"], "dich_vu") == [
        ClauseTopic(marker="2.", types=["gia_thanh_toan"])
    ]
    # khoản thanh toán ở chính Điều thanh toán: không thêm gì
    assert classifier.clause_topics(lines[1:2], ["gia_thanh_toan"], "dich_vu") == []
    # chấm công bằng: không dùng khoản mẫu của chính hợp đồng đang chấm
    assert classifier.clause_topics(lines, ["bao_mat"], "dich_vu", exclude_source="HD-1") == []


def test_a_clause_closer_to_its_own_article_topic_adds_nothing(kb):
    classifier = _clause_classifier(kb)
    # giống khoản thanh toán (0,47) nhưng giống khoản bảo mật hơn → vẫn là chủ đề của Điều
    assert classifier.clause_topics([f"1. {SECRET_CLAUSE}"], ["bao_mat"], "dich_vu") == []
    # không có loại nào của Điều trong khoản mẫu → khoản giống nhất quyết định
    assert classifier.clause_topics([f"1. {SECRET_CLAUSE}"], ["dieu_khoan_cuoi"], "dich_vu") == [
        ClauseTopic(marker="1.", types=["bao_mat"])
    ]
    # không có embedding: tầng 4 tắt
    assert ClauseClassifier(kb.taxonomy).clause_topics([PAYMENT_CLAUSE], [], "dich_vu") == []


def test_clause_topics_add_questions_but_not_presence(kb):
    contract = _contract(
        "HỢP ĐỒNG DỊCH VỤ",
        _party("A", "BÊN A (Bên sử dụng dịch vụ):", "CÔNG TY X", *COMPANY, is_x=True),
        _party("B", "BÊN B (Bên cung cấp dịch vụ):", "CÔNG TY Y", *COMPANY),
        [
            ParsedArticle(
                number="9",
                title="Bảo mật",
                lines=[f"9.1. {SECRET_CLAUSE}.", f"9.2. {PAYMENT_CLAUSE}."],
            )
        ],
    )
    result = review_contract(contract, kb.taxonomy, kb.checklist.items, _clause_classifier(kb))
    (article,) = result.articles
    assert article.clauses == [ClauseTopic(marker="9.2.", types=["gia_thanh_toan"])]
    assert article.asked_types == ["bao_mat", "gia_thanh_toan"]
    # ngưỡng tầng 4 chọn để hỏi thêm, không để kết luận "có điều khoản": rủi ro "thiếu" giữ nguyên
    assert "gia_thanh_toan" not in result.present_types


def test_asked_types_merge_every_tier_once():
    article = ArticleTypes(
        article="9",
        title="Bảo mật",
        clause_types=["bao_mat"],
        method="title",
        also=["du_lieu_ca_nhan"],
        clauses=[ClauseTopic(marker="9.4.", types=["du_lieu_ca_nhan", "gia_thanh_toan"])],
    )
    assert article.asked_types == ["bao_mat", "du_lieu_ca_nhan", "gia_thanh_toan"]
    # lần rà soát lưu trước việc 5.6 không có `clauses`
    old = ArticleTypes.model_validate(
        {"article": "9", "title": "Bảo mật", "clause_types": ["bao_mat"], "method": "title"}
    )
    assert old.clauses == [] and old.asked_types == ["bao_mat"]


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


def test_blank_individual_fields_of_a_template_do_not_make_the_contract_civil(kb):
    blank_person = [("Ngày sinh", "[ ]"), ("CCCD / CMND", "……… Ngày cấp:…/…/…… Nơi cấp:………")]
    template = _contract(
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        _party("A", "BÊN A (BÊN MUA):", "CÔNG TY [ ]", ("Mã số thuế", "[ ]"), is_x=True),
        _party("B", "BÊN B (BÊN BÁN):", "CÔNG TY [ ]", ("Mã số thuế", "[ ]"), *blank_person),
    )
    assert detect_profile(template, kb.taxonomy).condition == "thuong_mai"
    # ô cá nhân đã điền thật → bên đó là cá nhân
    filled = template.model_copy(deep=True)
    filled.parties[1].details[-1] = ("CCCD / CMND", "001190012345 Ngày cấp: 01/02/2021")
    assert detect_profile(filled, kb.taxonomy).condition == "dan_su"
    # chỉ có ô cá nhân (kể cả còn trống) → vẫn là cá nhân
    person = template.model_copy(deep=True)
    person.parties[1] = _party("B", "BÊN B (BÊN BÁN):", "………", *blank_person)
    assert detect_profile(person, kb.taxonomy).condition == "dan_su"
