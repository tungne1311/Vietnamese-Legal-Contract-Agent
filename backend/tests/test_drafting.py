"""Soạn dự thảo từ mẫu của X (việc 6.4) — docs/drafting.md. Không LLM, không database.

Đọc giá trị (tiền, số bằng chữ, ngày…), phiếu drafting.yaml chỉ điền ô trống của mẫu, ghép dự
thảo + điều khoản ưa dùng, đọc lại file Word, tự rà soát như hợp đồng mẫu; đọc mô tả bằng lời với
LLM giả (đoạn chép phải có trong mô tả, thông tin riêng được ẩn trước khi gửi).
API: test_drafts_api.py.
"""

import shutil
from types import SimpleNamespace

import pytest

from legal_agent.config import REPO_ROOT, Settings
from legal_agent.contracts.loader import load_contracts
from legal_agent.contracts.render import docx_bytes
from legal_agent.drafting.build import (
    DraftError,
    build_draft,
    count_blanks,
    drafting_problems,
    example_values,
    form_problems,
    missing_required,
    read_values,
    target_article,
    templates_by_id,
)
from legal_agent.drafting.intake import IntakeReply, IntakeValue, check_reply, read_request
from legal_agent.drafting.service import load_kit, make_draft, read_docx, self_check
from legal_agent.drafting.values import (
    ValueProblem,
    number_words,
    parse_date,
    parse_money,
    parse_value,
    render,
)
from legal_agent.knowledge.cited import CitedLawIndex
from legal_agent.knowledge.loader import load_knowledge
from legal_agent.knowledge.models import DraftField, DraftForm, DraftRule
from legal_agent.llm.client import Usage
from legal_agent.llm.redact import NoRedaction, text_redactor
from legal_agent.retrieval.templates import TemplateClause
from legal_agent.review import ClauseClassifier

DATA = REPO_ROOT / "data"
SETTINGS = Settings()


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(DATA / "knowledge")


@pytest.fixture(scope="module")
def templates():
    return templates_by_id(load_contracts(DATA / "contracts"))


@pytest.fixture(scope="module")
def kit():
    return load_kit(DATA / "knowledge", DATA / "contracts")


@pytest.fixture(scope="module")
def toolkit(kb):
    return SimpleNamespace(
        taxonomy=kb.taxonomy,
        items=kb.checklist.items,
        classifier=ClauseClassifier(kb.taxonomy),
        cited_laws=CitedLawIndex(kb.cited_laws, kb.vbpl_status),
    )


def _field(kind: str, **extra) -> DraftField:
    return DraftField(key="x", label="X", kind=kind, **extra)


def _texts(doc) -> list[str]:
    parts = [doc.title, doc.number or "", *doc.preamble, doc.intro or "", doc.lead_in or ""]
    for party in doc.parties:
        parts += [party.label, party.name, party.signer or "", *(v for _, v in party.details)]
    for article in doc.articles:
        parts += [article.title, *article.paragraphs]
    for appendix in doc.appendices:
        parts += [appendix.title, *appendix.paragraphs, *appendix.notes]
        parts += [cell for row in (appendix.table.rows if appendix.table else []) for cell in row]
    return parts


# --- Đọc giá trị ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("number", "words"),
    [
        (0, "Không"),
        (5, "Năm"),
        (10, "Mười"),
        (15, "Mười lăm"),
        (21, "Hai mươi mốt"),
        (24, "Hai mươi tư"),
        (25, "Hai mươi lăm"),
        (105, "Một trăm linh năm"),
        (730_000, "Bảy trăm ba mươi nghìn"),
        (18_000_000, "Mười tám triệu"),
        (1_000_050, "Một triệu không trăm năm mươi"),
        (25_500_000, "Hai mươi lăm triệu năm trăm nghìn"),
        (1_200_000_000, "Một tỷ hai trăm triệu"),
        (1_005_000_000, "Một tỷ không trăm linh năm triệu"),
        (1_000_000_000_000, "Một nghìn tỷ"),
    ],
)
def test_number_words_read_like_a_vietnamese_contract(number: int, words: str) -> None:
    assert number_words(number) == words


@pytest.mark.parametrize(
    "raw",
    [
        "1.200.000.000",
        "1200000000",
        "1 200 000 000",
        "1,2 tỷ",
        "1.2 tỷ",
        "1 tỷ 200 triệu",
        "1 tỷ 2",
        "1.200 triệu",
        "1200tr",
        "1,2 tỷ đồng",
        "1.200.000.000 VNĐ",
    ],
)
def test_money_is_read_in_the_ways_people_write_it(raw: str) -> None:
    assert parse_money(raw) == 1_200_000_000


def test_money_small_units_and_per_month() -> None:
    assert parse_money("730k") == 730_000
    assert parse_money("730 nghìn") == 730_000
    assert parse_money("18 triệu đồng/tháng") == 18_000_000
    assert parse_money("5 triệu 5") == 5_500_000


@pytest.mark.parametrize("raw", ["", "abc", "triệu", "200 triệu 1 tỷ", "1,2,3 tỷ", "1,5"])
def test_money_that_cannot_be_read_is_refused_not_guessed(raw: str) -> None:
    with pytest.raises(ValueProblem):
        parse_money(raw)


def test_values_are_written_the_way_x_templates_write_them() -> None:
    money = parse_value(_field("money"), "1,2 tỷ")
    assert (money.text, money.parts["chu"]) == ("1.200.000.000", "Một tỷ hai trăm triệu")
    assert parse_value(_field("percent"), "1,5 %").text == "1,5"
    assert parse_value(_field("percent"), "8 phần trăm").text == "8"
    # X viết số nhỏ hơn 10 có số 0 ở trước: "07 ngày"
    assert parse_value(_field("count", unit="ngày"), "7 ngày").text == "07"
    assert parse_value(_field("count"), "365").text == "365"
    assert parse_value(_field("year"), "năm 2026").text == "2026"
    day = parse_value(_field("date"), "ngày 5 tháng 2 năm 2027")
    assert (day.text, day.parts) == ("05/02/2027", {"ngay": "05", "thang": "02", "nam": "2027"})
    name = parse_value(_field("text"), "  Ông   Lê Minh Quân ")
    assert (name.text, name.parts["ten"]) == ("Ông Lê Minh Quân", "Lê Minh Quân")


@pytest.mark.parametrize("raw", ["15/01/2027", "15-1-2027", "15.01.2027", "2027-01-15"])
def test_dates(raw: str) -> None:
    assert f"{parse_date(raw):%d/%m/%Y}" == "15/01/2027"


def test_bad_values_and_limits_are_reported() -> None:
    with pytest.raises(ValueProblem, match="ngày"):
        parse_value(_field("date"), "31/02/2027")
    with pytest.raises(ValueProblem, match="tối đa"):
        parse_value(_field("percent", min=3, max=10), "12")
    with pytest.raises(ValueProblem, match="tối thiểu"):
        parse_value(_field("count", min=1, max=180), "0")
    with pytest.raises(ValueProblem, match="ký tự"):
        parse_value(_field("text"), "Công ty [●]")  # không để người soạn tự viết ô trống
    with pytest.raises(ValueProblem, match="200"):
        parse_value(_field("text"), "a" * 201)


def test_choice_by_code_or_label_and_choice_text_can_use_other_fields() -> None:
    spec = DraftField.model_validate(
        {
            "key": "loai",
            "label": "Loại",
            "kind": "choice",
            "options": [
                {"value": "khong", "label": "Không xác định thời hạn", "text": "không thời hạn"},
                {"value": "co", "label": "Xác định thời hạn", "text": "thời hạn {thang} tháng"},
            ],
        }
    )
    assert parse_value(spec, "co").choice == "co"
    assert parse_value(spec, "xác định thời hạn").choice == "co"
    with pytest.raises(ValueProblem, match="chọn một trong"):
        parse_value(spec, "có thời hạn")
    chosen = {"loai": parse_value(spec, "co")}
    assert render("HĐ {loai}", chosen) == "HĐ thời hạn [●] tháng"
    chosen["thang"] = parse_value(_field("count"), "24")
    assert render("HĐ {loai}", chosen) == "HĐ thời hạn 24 tháng"


# --- Phiếu drafting.yaml với hợp đồng mẫu -----------------------------------------------------


def test_drafting_forms_only_fill_blanks_of_x_templates(kb, templates) -> None:
    assert kb.drafting is not None
    assert set(kb.drafting.forms) == {"dich_vu", "mua_ban_hang_hoa", "lao_dong"}
    assert drafting_problems(kb.drafting, templates, set(kb.taxonomy.contract_types)) == []
    for form in kb.drafting.forms.values():
        assert all(f.example is not None for f in form.fields if f.required)


def _form(**fill) -> DraftForm:
    return DraftForm.model_validate(
        {
            "template": "MAU-DV",
            "fields": [{"key": "dich_vu", "label": "Dịch vụ", "kind": "text"}],
            "fill": [
                {"anchor": "cho Bên A dịch vụ [●] với", "text": "cho Bên A dịch vụ {dich_vu} với"}
            ]
            + fill.get("extra", []),
        }
    )


def test_form_checks_catch_rules_that_would_change_the_template(templates) -> None:
    assert form_problems("dich_vu", _form(), templates) == []
    wrong = [
        # sửa chữ của mẫu ngoài ô trống
        {"anchor": "Thời hạn hoàn thành toàn bộ Dịch vụ là [●] ngày", "text": "Thời hạn {dich_vu}"},
        # đoạn không có trong mẫu / có nhiều lần
        {"anchor": "không có trong mẫu [●]", "text": "{dich_vu}"},
        {"anchor": "[●]", "text": "{dich_vu}"},
        # thông tin không có trên phiếu, phần không có với kiểu
        {"anchor": "Địa điểm thực hiện Dịch vụ: [●]", "text": "Địa điểm thực hiện Dịch vụ: {noi}"},
        {"party": "B", "detail": "Điện thoại", "text": "{dich_vu.chu}"},
        {"party": "B", "detail": "Không có mục này", "text": "{dich_vu}"},
        {"cell": {"appendix": 1, "row": 9, "column": "Hạng mục"}, "text": "{dich_vu}"},
    ]
    problems = form_problems("dich_vu", _form(extra=wrong), templates)
    assert len(problems) == len(wrong), problems
    assert form_problems("lao_dong", _form(), templates)  # mẫu MAU-DV không phải HĐ lao động
    unused = DraftForm.model_validate(
        {
            **_form().model_dump(),
            "fields": [
                *_form().model_dump()["fields"],
                {"key": "thua", "label": "T", "kind": "text"},
            ],
        }
    )
    assert any("thua" in p for p in form_problems("dich_vu", unused, templates))


def test_rule_has_exactly_one_target() -> None:
    with pytest.raises(ValueError, match="đúng một đích"):
        DraftRule(anchor="a", party="B", part="name", text="{x}")
    with pytest.raises(ValueError, match="đúng một đích"):
        DraftRule(party="B", text="{x}")


# --- Ghép dự thảo -----------------------------------------------------------------------------


def test_with_nothing_given_the_draft_is_the_template(kit) -> None:
    for contract_type, form in kit.drafting.forms.items():
        template = kit.template(contract_type)
        draft = build_draft(contract_type, form, template, {})
        assert _texts(draft.doc) == _texts(template)
        assert draft.filled == [] and draft.blanks_after == draft.blanks_before > 0


def test_example_values_fill_the_service_template(kit) -> None:
    form = kit.form("dich_vu")
    draft = build_draft("dich_vu", form, kit.template("dich_vu"), example_values(form))
    doc = draft.doc
    other = doc.party("B")
    assert other.name == "Công ty TNHH Dịch vụ Sạch Việt"
    assert other.signer == "Lê Minh Quân"  # khối ký tên: họ tên, không có "Ông"
    assert dict(other.details)["Người đại diện"] == "Ông Lê Minh Quân – Chức vụ: Giám đốc"
    assert doc.intro and doc.intro.startswith("Hôm nay, ngày 15 tháng 01 năm 2027,")
    price = next(p for p in doc.article("4").paragraphs if p.startswith("4.1."))
    assert (
        "1.200.000.000 VNĐ (bằng chữ: Một tỷ hai trăm triệu đồng), đã bao gồm thuế GTGT 8%" in price
    )
    assert doc.appendices[0].table.rows[1][-1] == "1.200.000.000"  # dòng Tổng cộng
    assert draft.filled == sorted(f.key for f in form.fields)
    # Ô còn trống là việc của luật sư / văn thư: số hợp đồng, giấy ủy quyền, chi tiết phụ lục
    assert draft.blanks_after < draft.blanks_before
    assert doc.number == kit.template("dich_vu").number
    assert doc.party("A") == kit.template("dich_vu").party("A")  # thông tin của X không đổi


def test_missing_information_stays_a_blank_in_the_same_sentence(kit) -> None:
    form = kit.form("dich_vu")
    values, problems = read_values(form, {"doi_tac_so_tk": "1903 4567 8901", "gia_tri": ""})
    assert problems == {}
    draft = build_draft("dich_vu", form, kit.template("dich_vu"), values)
    assert dict(draft.doc.party("B").details)["Tài khoản số"] == "1903 4567 8901 tại Ngân hàng [●]"
    assert draft.filled == ["doi_tac_so_tk"]
    assert missing_required(form, values) == ["doi_tac", "dich_vu", "gia_tri"]
    _, bad = read_values(form, {"gia_tri": "sáu trăm", "khong_co": "1"})
    assert set(bad) == {"gia_tri", "khong_co"}


def test_labour_contract_choice_and_unused_value(kit) -> None:
    form = kit.form("lao_dong")
    template = kit.template("lao_dong")
    values, _ = read_values(form, {"nguoi_lao_dong": "Bà Nguyễn Thị Lan", "loai_hd": "xac_dinh"})
    doc = build_draft("lao_dong", form, template, values).doc
    assert doc.party("B").name == "Ông/Bà Nguyễn Thị Lan"
    assert doc.party("B").signer == "Nguyễn Thị Lan"
    term = doc.article("2").paragraphs[0]
    assert "hợp đồng lao động xác định thời hạn [●] tháng. Ngày bắt đầu làm việc: [●]." in term
    values, _ = read_values(form, {"loai_hd": "khong_xac_dinh", "thoi_han_thang": "12"})
    draft = build_draft("lao_dong", form, template, values)
    assert "hợp đồng lao động không xác định thời hạn." in draft.doc.article("2").paragraphs[0]
    assert draft.unused == ["thoi_han_thang"]  # đã đưa nhưng không có chỗ điền


def _clause(id_: int, clause_type: str, body: str, *, x_party: str = "A", contract_type="dich_vu"):
    return TemplateClause(
        template_id="KHO",
        contract_type=contract_type,
        x_party=x_party,
        article="",
        title="Điều khoản ưa dùng",
        clause_types=(clause_type,),
        body=body,
        order=id_,
        preferred=True,
    )


def test_preferred_clauses_join_the_first_article_of_their_type(kit) -> None:
    template = kit.template("dich_vu")
    number = target_article(template, "phat_vi_pham")
    assert number is not None
    article = template.article(number)
    last = len(article.paragraphs)
    clauses = [
        # X là Bên B trong câu chữ của điều khoản: đổi lại theo mẫu (X là Bên A)
        _clause(7, "phat_vi_pham", "1. Bên A chịu phạt 8% nếu Bên B chậm […].", x_party="B"),
        _clause(
            8,
            "phat_vi_pham",
            "Điều 9A. Bồi thường\n9A.1. Bên B bồi thường.\na) thiệt hại trực tiếp",
        ),
        _clause(9, "phat_vi_pham", "Khác loại.", contract_type="lao_dong"),
        _clause(10, "ld_thu_viec", "Mẫu dịch vụ không có Điều này."),
    ]
    draft = build_draft("dich_vu", kit.form("dich_vu"), template, {}, clauses)
    added = draft.doc.article(number).paragraphs[last:]
    assert added == [
        f"{number}.{last + 1}. Bên B chịu phạt 8% nếu Bên A chậm [●].",
        f"{number}.{last + 2}. Bên B bồi thường.",
        "a) thiệt hại trực tiếp",
    ]
    assert [(c.id, c.article) for c in draft.inserted] == [(7, number), (8, number)]
    assert [c.id for c in draft.skipped] == [9, 10]
    assert draft.blanks_after == draft.blanks_before + 1  # "[…]" của kho thành ô trống [●]


def test_blanks_are_counted_per_placeholder(kit) -> None:
    assert count_blanks(kit.template("lao_dong")) == 24


# --- Đọc lại file Word, tự rà soát --------------------------------------------------------------


@pytest.mark.parametrize("contract_type", ["dich_vu", "mua_ban_hang_hoa", "lao_dong"])
def test_drafts_pass_the_self_check_like_the_template(kit, toolkit, contract_type) -> None:
    template = kit.template(contract_type)
    baseline = self_check(read_docx(docx_bytes(template), SETTINGS, template.x_party), toolkit)
    made = make_draft(
        kit, contract_type, example_values(kit.form(contract_type)), (), toolkit, SETTINGS
    )
    assert made.parsed.x_party == template.x_party
    assert len(made.parsed.articles) == len(template.articles)
    assert made.parsed.parties[1].name == made.draft.doc.parties[1].name
    assert made.info.self_check == baseline
    assert made.info.self_check.findings == []  # việc 6.4: dự thảo không còn rủi ro nào


def test_kit_refuses_a_form_that_does_not_match(tmp_path) -> None:
    knowledge = tmp_path / "knowledge"
    shutil.copytree(DATA / "knowledge", knowledge)
    path = knowledge / "drafting.yaml"
    text = path.read_text(encoding="utf-8")
    old = 'text: "Hôm nay, ngày {ngay_ky.ngay} tháng {ngay_ky.thang} năm {ngay_ky.nam},"'
    assert old in text
    path.write_text(text.replace(old, 'text: "Ngày {ngay_ky},"'), encoding="utf-8")
    with pytest.raises(DraftError, match="chỉ được điền ô trống"):
        load_kit(knowledge, DATA / "contracts")


# --- Đọc mô tả bằng lời (LLM giả) -------------------------------------------------------------


class IntakeLlm:
    model = "gia"

    def __init__(self, reply: IntakeReply) -> None:
        self.reply = reply
        self.usage = Usage()
        self.blocks: list[str] = []

    def parse(self, *, system, blocks, schema, cached_blocks=0):
        assert schema is IntakeReply and cached_blocks == 1
        self.blocks = list(blocks)
        return self.reply


REQUEST = (
    "Soạn hợp đồng thuê dịch vụ vệ sinh công nghiệp cho tòa nhà X Tower trong 12 tháng, X là bên "
    "thuê. Đối tác: Công ty TNHH Sạch Việt, đại diện Ông Lê Minh Quân, điện thoại 0912 345 678. "
    "Giá 600 triệu, ký ngày 15/1/2027."
)


def _reply(*values: tuple[str, str], contract_type="dich_vu", x_matches=True) -> IntakeReply:
    return IntakeReply(
        contract_type=contract_type,
        x_matches=x_matches,
        values=[IntakeValue(key=k, value=v) for k, v in values],
    )


def test_intake_keeps_only_what_is_copied_from_the_request(kb, kit) -> None:
    reply = _reply(
        ("doi_tac", "Công ty TNHH Sạch Việt"),
        ("gia_tri", "600 triệu"),
        ("ngay_ky", "15/1/2027"),
        ("dich_vu", "vệ sinh công nghiệp cho tòa nhà X Tower"),
        ("thue_gtgt", "10"),  # không có trong mô tả: LLM tự thêm → bỏ
        ("bao_lanh", "năm phần trăm"),  # cũng không có
        ("khong_co_ma_nay", "12 tháng"),
        ("thoi_han_ngay", "12 tháng"),  # chép đúng nhưng không đọc được theo kiểu (đơn vị ngày)
    )
    intake = check_reply(reply, REQUEST, kit.drafting, kb.taxonomy, kit.templates, NoRedaction())
    assert intake.contract_type == "dich_vu" and intake.x_note is None
    assert set(intake.values) == {"doi_tac", "gia_tri", "ngay_ky", "dich_vu", "thoi_han_ngay"}
    assert set(intake.problems) == {"thoi_han_ngay"}
    assert intake.dropped == 3


def test_intake_choice_codes_type_and_role(kb, kit) -> None:
    check = lambda reply: check_reply(  # noqa: E731
        reply, "HĐ lao động 24 tháng", kit.drafting, kb.taxonomy, kit.templates, NoRedaction()
    )
    labour = check(_reply(("loai_hd", "xac_dinh"), ("gioi_tinh", "khác"), contract_type="lao_dong"))
    assert labour.values == {"loai_hd": "xac_dinh"} and labour.dropped == 1
    assert check(_reply(("doi_tac", "HĐ"), contract_type="thue_nha")).contract_type is None
    wrong_side = check(_reply(x_matches=False))
    assert wrong_side.x_note and "bên sử dụng dịch vụ" in wrong_side.x_note


def test_intake_hides_names_and_phones_before_sending(kb, kit) -> None:
    redactor = text_redactor(REQUEST)
    hidden = redactor.redact(REQUEST)
    assert "Lê Minh Quân" not in hidden and "0912 345 678" not in hidden
    person = next(m for m, original in redactor.found(REQUEST) if original == "Lê Minh Quân")
    llm = IntakeLlm(_reply(("doi_tac_dai_dien", f"Ông {person}")))
    intake = read_request(llm, REQUEST, kit.drafting, kb.taxonomy, kit.templates)
    sent = "\n".join(llm.blocks)
    assert "Lê Minh Quân" not in sent and "0912 345 678" not in sent
    assert "<mo_ta>" in sent and "doi_tac_dai_dien (text)" in sent
    assert intake.values == {"doi_tac_dai_dien": "Ông Lê Minh Quân"}  # khôi phục, có trong mô tả
