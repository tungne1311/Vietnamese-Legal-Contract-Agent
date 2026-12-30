"""Quy ước văn phong (việc 6.3) — review/style.py. Không gọi LLM.

Đọc quy ước từ chính hợp đồng (cách gọi các bên, đánh số khoản, đơn vị tiền), đổi cách gọi các bên
của điều khoản mẫu, bắt tên các bên lạ, chia điều khoản chèn thêm mỗi khoản một dòng; style.yaml
của X phải khớp với hợp đồng mẫu của X.
"""

import dataclasses

import pytest

from legal_agent.config import REPO_ROOT, get_settings
from legal_agent.contract_reader import ParsedContract, ParsedParty, read_contract
from legal_agent.contract_reader.structure import build_article
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.knowledge import load_knowledge
from legal_agent.review.style import (
    NO_STYLE,
    ContractStyle,
    PartyName,
    describe,
    foreign_names,
    layout_insert,
    read_style,
    read_templates,
    rename_parties,
    template_problems,
)

DOCS = load_contracts(REPO_ROOT / "data" / "contracts")
# Đọc tay từng hợp đồng: mọi hợp đồng gọi hai bên là "Bên A" / "Bên B", trừ các hợp đồng dưới
# đây; mọi hợp đồng đánh số khoản "9.2.", trừ các hợp đồng dưới đây.
NAMES = {"HD-LD-10": ("Công ty", "Người lao động")}
NUMBERING = {"HD-DV-05": None, "HD-MB-04": "khoan", "HD-MB-10": "khoan"}  # HD-DV-05: chỉ "a)"


@pytest.fixture(scope="module")
def kb():
    return load_knowledge(REPO_ROOT / "data" / "knowledge")


@pytest.fixture(scope="module")
def parsed(tmp_path_factory):
    """Mọi hợp đồng thử và hợp đồng mẫu, dựng file Word rồi đọc lại như file tải lên."""
    settings = get_settings()
    folder = tmp_path_factory.mktemp("style")
    out = {}
    for doc in DOCS:
        render_docx(doc, path := folder / f"{doc.id}.docx")
        out[doc.id] = read_contract(
            path, x_tax_codes=settings.x_tax_codes, x_name_pattern=settings.x_name_pattern
        )
    return out


def test_read_style_on_every_test_contract_and_template(parsed):
    wrong = []
    for doc in DOCS:
        style = read_style(parsed[doc.id])
        a, b = NAMES.get(doc.id, ("Bên A", "Bên B"))
        expected = (
            (PartyName("A", a, doc.x_party == "A"), PartyName("B", b, doc.x_party == "B")),
            NUMBERING.get(doc.id, "dieu_khoan"),
        )
        if (style.parties, style.numbering) != expected:
            wrong.append((doc.id, style.parties, style.numbering))
    assert wrong == []
    assert len(DOCS) >= 35  # 32 hợp đồng thử + 3 mẫu


def test_currency_ignores_amounts_in_words(parsed):
    assert read_style(parsed["MAU-DV"]).currency == "VNĐ"  # "[●] VNĐ (bằng chữ: [●] đồng)"
    assert read_style(parsed["MAU-LD"]).currency == "đồng"
    assert read_style(parsed["HD-DV-07"]).currency is None  # không ghi số tiền nào


def _contract(labels, body, markers=()):
    lines = [*body, *(f"{m} Nội dung khoản." for m in markers)]
    return ParsedContract(
        source="hd.docx",
        source_format="docx",
        parties=[
            ParsedParty(role=role, label=label, name="CÔNG TY TNHH MINH ANH", is_x=role == "B")
            for role, label in zip("AB", labels, strict=True)
        ],
        articles=[build_article("1", "Phạm vi", lines)],
    )


@pytest.mark.parametrize(
    ("labels", "body", "names"),
    [
        # tên gọi tắt trong ngoặc, có hoặc không có ngoặc kép
        (("BÊN BÁN (gọi tắt là Bên A):", "BÊN MUA (gọi tắt là “Bên B”):"), [], ("Bên A", "Bên B")),
        # nhãn chỉ có vai trò → lấy vai trò, nếu thân hợp đồng dùng
        (("BÊN MUA:", "BÊN BÁN:"), ["Bên mua trả tiền cho Bên bán."], ("Bên mua", "Bên bán")),
        # "BÊN A (BÊN BÁN)": thân hợp đồng gọi "Bên bán" → dùng cách đó
        (
            ("BÊN A (BÊN BÁN):", "BÊN B (BÊN MUA):"),
            ["Bên bán giao cho Bên mua."],
            ("Bên bán", "Bên mua"),
        ),
        (("BÊN A (BÊN BÁN):", "BÊN B (BÊN MUA):"), ["Bên A giao cho Bên B."], ("Bên A", "Bên B")),
        # tên doanh nghiệp không bao giờ là cách gọi
        (
            ('CÔNG TY TNHH MINH ANH (sau đây gọi là "Minh Anh"):', "BÊN B:"),
            ["Minh Anh giao hàng."],
            ("Bên A", "Bên B"),
        ),
    ],
)
def test_party_names_come_from_the_label_and_the_body(labels, body, names):
    style = read_style(_contract(labels, body))
    assert tuple(p.name for p in style.parties) == names
    assert style.x_name == names[1]  # bên B là X


def test_same_name_for_both_parties_is_not_used():
    style = read_style(_contract(("BÊN A:", "BÊN A:"), []))
    assert style.parties == () and not style.x_known
    assert "Cách gọi các bên" not in describe(style)


@pytest.mark.parametrize(
    ("markers", "numbering"),
    [
        (["1.1.", "1.2.", "1.3."], "dieu_khoan"),
        (["1.", "2.", "3."], "khoan"),
        (["(1)", "(2)"], "ngoac"),
        (["1.1.", "2.", "(3)"], None),  # không thống nhất
        (["1."], None),  # một khoản chưa đủ để gọi là quy ước
    ],
)
def test_numbering_is_the_style_most_clauses_use(markers, numbering):
    assert read_style(_contract(("BÊN A:", "BÊN B:"), [], markers)).numbering == numbering


def test_describe_falls_back_to_x_numbering_and_says_so(kb):
    style = ContractStyle(parties=(PartyName("A", "Bên A", False), PartyName("B", "Bên B", True)))
    text = describe(style, kb.style)
    assert 'X là "Bên B", bên kia là "Bên A"' in text
    assert "theo quy ước của X" in text and '"9.1.", "9.2."' in text
    assert describe(NO_STYLE) == "" and describe(NO_STYLE, kb.style) == ""  # không có hợp đồng


# --- Đổi cách gọi các bên của điều khoản mẫu -----------------------------------------------

X_IS_B = ContractStyle(parties=(PartyName("A", "Bên A", False), PartyName("B", "Bên B", True)))
LABOUR = ContractStyle(
    parties=(PartyName("A", "Công ty", True), PartyName("B", "Người lao động", False))
)


def test_rename_swaps_the_parties_when_x_sits_on_the_other_side():
    text = "Bên A có quyền yêu cầu Bên B bồi thường; ĐẠI DIỆN BÊN A; hai Bên; Bên Bán"
    assert rename_parties(text, "A", X_IS_B) == (
        "Bên B có quyền yêu cầu Bên A bồi thường; ĐẠI DIỆN BÊN B; hai Bên; Bên Bán"
    )
    assert rename_parties(text, "B", X_IS_B) == text  # cùng phía → không đổi
    assert rename_parties(text, "A", NO_STYLE) == text  # không biết X là bên nào → không đổi


def test_rename_uses_the_names_the_contract_gives():
    assert rename_parties("Bên A trả lương cho Bên B.", "A", LABOUR) == (
        "Công ty trả lương cho Người lao động."
    )


# --- Tên các bên lạ ------------------------------------------------------------------------


def test_foreign_names_are_party_names_the_contract_never_uses():
    style = ContractStyle(
        parties=LABOUR.parties,
        text="người sử dụng lao động (sau đây gọi là “công ty”): ... bên mua ...",
    )
    after = "Bên A báo cho Bên B; Bên cho thuê bàn giao; Bên mua nhận; bên kia; Bên vi phạm."
    assert foreign_names(after, style) == ["Bên A", "Bên B", "Bên cho thuê"]
    assert foreign_names(after, NO_STYLE) == []  # không đọc được hợp đồng → không kiểm


# --- Chia điều khoản chèn thêm -------------------------------------------------------------


def test_one_line_insert_is_split_into_title_and_clauses():
    text = (
        "Điều 9A. Phạt vi phạm 9A.1. Bên B chịu phạt 8% theo khoản 9A.2. 9A.2. Tổng mức phạt không "
        "vượt quá 8%."
    )
    assert layout_insert(text).split("\n") == [
        "Điều 9A. Phạt vi phạm",
        "9A.1. Bên B chịu phạt 8% theo khoản 9A.2.",
        "9A.2. Tổng mức phạt không vượt quá 8%.",
    ]
    # hợp đồng đánh số "1.", "2." → đánh lại, cả chỗ dẫn chiếu trong chính Điều đó
    assert layout_insert(text, "khoan").split("\n")[1:] == [
        "1. Bên B chịu phạt 8% theo khoản 2 Điều 9A.",
        "2. Tổng mức phạt không vượt quá 8%.",
    ]


@pytest.mark.parametrize(
    ("text", "lines"),
    [
        # tên Điều có dấu chấm, khoản đánh số trơn
        (
            "Điều 18. Chấm dứt. 1. Chấm dứt khi hết hạn. 2. Mỗi Bên báo trước.",
            ["Điều 18. Chấm dứt", "1. Chấm dứt khi hết hạn.", "2. Mỗi Bên báo trước."],
        ),
        # không có khoản: tách tên Điều khỏi nội dung
        (
            "Điều 7A. Trang bị bảo hộ lao động. Bên B được Bên A trang bị phương tiện bảo vệ.",
            ["Điều 7A. Trang bị bảo hộ lao động", "Bên B được Bên A trang bị phương tiện bảo vệ."],
        ),
        # chưa đánh số Điều
        (
            "Điều [●]. BẢO HIỂM [●].1. Hai Bên tham gia. [●].2. Bên A đóng phần của mình.",
            ["Điều [●]. BẢO HIỂM", "[●].1. Hai Bên tham gia.", "[●].2. Bên A đóng phần của mình."],
        ),
        # đã chia dòng sẵn, có đoạn dẫn và điểm
        (
            "Điều 17. Chấm dứt\nCác bên thỏa thuận:\n17.1. Chấm dứt khi:\na) hết hạn;\n17.2. Khác.",
            ["Điều 17. Chấm dứt", "Các bên thỏa thuận:", "17.1. Chấm dứt khi:", "a) hết hạn;"]
            + ["17.2. Khác."],
        ),
    ],
)
def test_layout_insert(text, lines):
    assert layout_insert(text).split("\n") == lines


@pytest.mark.parametrize(
    "text",
    [
        "Khoản bổ sung vào Điều 4: Bên B được nâng lương mỗi năm.",  # không phải một Điều
        "Điều 7. Trang bị bảo hộ\n\nBên B được trang bị phương tiện bảo vệ.",  # đã chia dòng
        "Điều 3. " + "Bên B " * 30,  # một dòng dài, không tách được tên Điều
    ],
)
def test_layout_insert_leaves_what_it_cannot_split(text):
    assert layout_insert(text) == text


# --- Quy ước của X (style.yaml) ------------------------------------------------------------


def test_x_style_matches_the_x_templates(kb):
    settings = get_settings()
    templates = read_templates(
        DOCS, x_tax_codes=settings.x_tax_codes, x_name_pattern=settings.x_name_pattern
    )
    assert {code for code, _, _ in templates} == {"MAU-DV", "MAU-LD", "MAU-MB"}
    assert template_problems(kb.style, templates) == []


def test_template_problems_reports_each_mismatch(kb):
    settings = get_settings()
    templates = read_templates(
        DOCS, x_tax_codes=settings.x_tax_codes, x_name_pattern=settings.x_name_pattern
    )
    types = dict(kb.style.contract_types)
    types["dich_vu"] = types["dich_vu"].model_copy(
        update={"x": "Bên B", "x_label": "Bên thuê", "currency": "đồng"}
    )
    wrong = kb.style.model_copy(
        update={"numbering": "khoan", "points": "a)", "blank": "[…]", "contract_types": types}
    )
    problems = "\n".join(template_problems(wrong, templates))
    assert 'MAU-DV: cách gọi X là "Bên A", style.yaml ghi "Bên B"' in problems
    assert 'MAU-DV: nhãn của X "BÊN SỬ DỤNG DỊCH VỤ' in problems
    assert 'MAU-DV: đơn vị tiền "VNĐ", style.yaml ghi "đồng"' in problems
    assert 'MAU-MB: đánh số khoản kiểu "dieu_khoan", style.yaml ghi "khoan"' in problems
    assert 'MAU-LD: không có ô để trống "[…]"' in problems
    assert 'MAU-MB: có điểm đánh kiểu "(a)", style.yaml ghi "a)"' in problems


def test_style_contract_types_must_be_in_the_taxonomy(kb):
    from legal_agent.knowledge.validation import validate_knowledge

    assert validate_knowledge(kb).ok
    types = dict(kb.style.contract_types) | {"thue_nha": kb.style.contract_types["dich_vu"]}
    broken = dataclasses.replace(kb, style=kb.style.model_copy(update={"contract_types": types}))
    assert any("thue_nha" in e for e in validate_knowledge(broken).errors)
