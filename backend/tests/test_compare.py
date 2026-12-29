"""So sánh hai phiên bản của một hợp đồng (việc 5.1) — docs/versions.md. Không cần database."""

from legal_agent.compare import compare
from legal_agent.contract_reader import ParsedAppendix, ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article

ARTICLES = {
    "Hàng hóa": ["Bên B bán cho Bên A 100 tấn gạo tẻ loại 1, đóng bao 50 kg."],
    "Giá và thanh toán": [
        "Giá 1.000.000.000 đồng, đã gồm thuế giá trị gia tăng.",
        "Bên A thanh toán trong 30 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
    ],
    "Giao hàng": ["Bên B giao hàng tại kho của Bên A ở Hà Nội trong 15 ngày kể từ ngày ký."],
    "Phạt vi phạm": ["Bên vi phạm nghĩa vụ chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm."],
    "Điều khoản chung": ["Hợp đồng có hiệu lực từ ngày ký và được lập thành 02 bản."],
}


def _contract(
    titles: list[str],
    *,
    edits: dict[str, list[str]] | None = None,
    parties: list[ParsedParty] | None = None,
    appendices: list[ParsedAppendix] | None = None,
) -> ParsedContract:
    """Hợp đồng gồm các Điều theo tên, đánh số 1, 2, 3… và số khoản theo số Điều ("2.1.")."""
    articles = []
    for number, title in enumerate(titles, start=1):
        body = (edits or {}).get(title, ARTICLES.get(title, ["Nội dung khác."]))
        lines = [f"{number}.{k}. {line}" for k, line in enumerate(body, start=1)]
        articles.append(build_article(str(number), title, lines))
    return ParsedContract(
        source="hd.docx",
        source_format="docx",
        title="HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        parties=parties
        or [
            ParsedParty(
                role="A", label="BÊN A:", name="CÔNG TY X", details=[("Địa chỉ", "Hà Nội")]
            ),
            ParsedParty(role="B", label="BÊN B:", name="CÔNG TY Y", details=[("Địa chỉ", "Huế")]),
        ],
        articles=articles,
        appendices=appendices or [],
        signature=["ĐẠI DIỆN BÊN A", "ĐẠI DIỆN BÊN B"],
    )


BASE = list(ARTICLES)


def _articles(result):
    return [
        (s.status, s.base_number, s.number, s.renumbered)
        for s in result.sections
        if s.kind == "dieu"
    ]


def test_same_contract_has_no_changes() -> None:
    result = compare(_contract(BASE), _contract(BASE))
    assert result.summary == ["Nội dung hai phiên bản giống nhau."]
    assert all(s.status == "giu_nguyen" for s in result.sections)
    # Phần giữ nguyên vẫn kèm các đoạn, đều là "giu" (để giao diện hiện khi cần)
    articles = [s for s in result.sections if s.kind == "dieu"]
    assert all(s.lines and {line.kind for line in s.lines} == {"giu"} for s in articles)
    assert [s.kind for s in result.sections] == ["mo_dau", *["dieu"] * 5, "ky_ten"]
    assert result.warning is None


def test_inserted_article_renumbers_the_rest_without_changing_them() -> None:
    # Chèn Điều 2 mới: Điều 2–5 cũ thành 3–6, số khoản "2.1." thành "3.1." — không phải sửa nội dung
    new = _contract([BASE[0], "Bảo hiểm", *BASE[1:]], edits={"Bảo hiểm": ["Bên B mua bảo hiểm."]})
    result = compare(_contract(BASE), new)
    assert _articles(result) == [
        ("giu_nguyen", "1", "1", False),
        ("them", None, "2", False),
        ("giu_nguyen", "2", "3", True),
        ("giu_nguyen", "3", "4", True),
        ("giu_nguyen", "4", "5", True),
        ("giu_nguyen", "5", "6", True),
    ]
    assert result.summary == [
        "Thêm 1 Điều: Điều 2 (Bảo hiểm).",
        "Đánh số lại 4 Điều: 2–5 → 3–6.",
    ]
    added = result.sections[2]
    assert [(line.kind, line.after) for line in added.lines] == [
        ("them", "2.1. Bên B mua bảo hiểm.")
    ]
    assert result.number_map() == {"1": "1", "2": "3", "3": "4", "4": "5", "5": "6"}


def test_changed_clause_is_one_edited_line_and_the_rest_is_kept() -> None:
    edits = {
        "Giá và thanh toán": [
            ARTICLES["Giá và thanh toán"][0],
            "Bên A thanh toán trong 60 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
        ]
    }
    result = compare(_contract(BASE), _contract(BASE, edits=edits))
    section = result.sections[2]
    assert (section.status, section.number, section.renumbered) == ("sua", "2", False)
    assert 0.8 < section.similarity < 1
    assert [(line.kind, line.before, line.after) for line in section.lines] == [
        (
            "giu",
            "2.1. Giá 1.000.000.000 đồng, đã gồm thuế giá trị gia tăng.",
            "2.1. Giá 1.000.000.000 đồng, đã gồm thuế giá trị gia tăng.",
        ),
        (
            "sua",
            "2.2. Bên A thanh toán trong 30 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
            "2.2. Bên A thanh toán trong 60 ngày kể từ ngày nhận hàng và hóa đơn hợp lệ.",
        ),
    ]
    assert result.summary == ["Sửa 1 Điều: Điều 2."]


def test_removed_article_stays_where_it_was() -> None:
    result = compare(_contract(BASE), _contract([BASE[0], BASE[1], BASE[3], BASE[4]]))
    assert _articles(result) == [
        ("giu_nguyen", "1", "1", False),
        ("giu_nguyen", "2", "2", False),
        ("bo", "3", None, False),
        ("giu_nguyen", "4", "3", True),
        ("giu_nguyen", "5", "4", True),
    ]
    removed = result.sections[3]
    assert [(line.kind, line.after) for line in removed.lines] == [
        ("bo", None),
    ]
    assert result.summary == [
        "Bỏ 1 Điều của bản cũ: Điều 3 (Giao hàng).",
        "Đánh số lại 2 Điều: 4–5 → 3–4.",
    ]
    assert result.number_map()["3"] is None


def test_rewritten_article_with_the_same_title_is_an_edit() -> None:
    edits = {
        "Phạt vi phạm": ["Các Bên không áp dụng phạt vi phạm; chỉ bồi thường thiệt hại thực tế."]
    }
    result = compare(_contract(BASE), _contract(BASE, edits=edits))
    assert _articles(result)[3] == ("sua", "4", "4", False)


def test_renamed_article_with_the_same_text_is_an_edit_of_the_title() -> None:
    new = _contract(
        [*BASE[:3], "Phạt hợp đồng", BASE[4]], edits={"Phạt hợp đồng": ARTICLES["Phạt vi phạm"]}
    )
    result = compare(_contract(BASE), new)
    section = result.sections[4]
    assert (section.status, section.base_title, section.title) == (
        "sua",
        "Phạt vi phạm",
        "Phạt hợp đồng",
    )
    assert [line.kind for line in section.lines] == ["giu"]


def test_moved_articles_are_matched_by_content() -> None:
    result = compare(_contract(BASE), _contract([BASE[0], BASE[2], BASE[1], BASE[3], BASE[4]]))
    assert _articles(result)[1:3] == [
        ("giu_nguyen", "3", "2", True),
        ("giu_nguyen", "2", "3", True),
    ]
    assert result.summary == ["Đánh số lại 2 Điều: 3 → 2 và 2 → 3."]


def test_edit_plus_new_line_in_one_place() -> None:
    edits = {
        "Giao hàng": [
            "Bên B giao hàng tại kho của Bên A ở Hải Phòng trong 15 ngày kể từ ngày ký.",
            "Bên B chịu chi phí bốc dỡ.",
        ]
    }
    section = compare(_contract(BASE), _contract(BASE, edits=edits)).sections[3]
    assert [line.kind for line in section.lines] == ["sua", "them"]


def test_parties_and_appendix_changes() -> None:
    parties = [
        ParsedParty(role="A", label="BÊN A:", name="CÔNG TY X", details=[("Địa chỉ", "Hà Nội")]),
        ParsedParty(role="B", label="BÊN B:", name="CÔNG TY Z", details=[("Địa chỉ", "Huế")]),
    ]
    table = [["STT", "Hàng", "Đơn giá"], ["1", "Gạo", "10.000"]]
    base = _contract(BASE, appendices=[ParsedAppendix(title="PHỤ LỤC 01: ĐƠN GIÁ", tables=[table])])
    changed = [["STT", "Hàng", "Đơn giá"], ["1", "Gạo", "12.000"]]
    new = _contract(
        BASE,
        parties=parties,
        appendices=[ParsedAppendix(title="PHỤ LỤC 01: ĐƠN GIÁ", tables=[changed])],
    )
    result = compare(base, new)
    opening = result.sections[0]
    assert opening.kind == "mo_dau" and opening.status == "sua"
    assert [
        (line.kind, line.before, line.after) for line in opening.lines if line.kind != "giu"
    ] == [("sua", "BÊN B: CÔNG TY Y", "BÊN B: CÔNG TY Z")]
    appendix = next(s for s in result.sections if s.kind == "phu_luc")
    assert (appendix.status, appendix.base_number, appendix.number) == ("sua", "PL1", "PL1")
    assert [(line.kind, line.after) for line in appendix.lines] == [
        ("giu", "STT | Hàng | Đơn giá"),
        ("sua", "1 | Gạo | 12.000"),
    ]
    assert result.summary == [
        "Sửa phần mở đầu (căn cứ, tên hợp đồng, thông tin các bên).",
        "Sửa 1 phụ lục: PHỤ LỤC 01: ĐƠN GIÁ.",
    ]


def test_unrelated_contracts_get_a_warning() -> None:
    other = _contract([f"Điều khoản riêng {n}" for n in range(1, 6)])
    other = other.model_copy(
        update={
            "articles": [
                build_article(a.number, a.title, [f"Nội dung riêng số {a.number} về lao động."])
                for a in other.articles
            ]
        }
    )
    result = compare(_contract(BASE), other)
    assert result.warning is not None and "0/5 Điều" in result.warning
