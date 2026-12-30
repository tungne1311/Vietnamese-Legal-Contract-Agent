"""Áp dụng đề xuất đã chấp nhận thành bản mới (việc 4.3) — review/apply.py. Không cần database.

Nguyên tắc FR-34: không có Chấp nhận thì nội dung không đổi.
"""

from legal_agent.contract_reader import ParsedAppendix, ParsedContract, ParsedParty
from legal_agent.contract_reader.structure import build_article
from legal_agent.review.apply import Change, apply_changes, insert_after


def _contract() -> ParsedContract:
    return ParsedContract(
        source="hd.docx",
        source_format="docx",
        title="HỢP ĐỒNG DỊCH VỤ",
        parties=[
            ParsedParty(
                role="A",
                label="BÊN A",
                name="CÔNG TY X",
                details=[("Người đại diện", "Ông Nguyễn Văn A"), ("Chức vụ", "Phó Giám đốc")],
            ),
            ParsedParty(role="B", label="BÊN B", name="CÔNG TY Y"),
        ],
        articles=[
            build_article("1", "Phạm vi", ["Bên B cung cấp dịch vụ vệ sinh."]),
            build_article(
                "2",
                "Phạt vi phạm",
                [
                    "2.1. Bên vi phạm chịu phạt 12% giá trị “phần nghĩa vụ”",
                    "bị vi phạm.",
                    "2.2. Mức phạt 12% áp dụng cho mọi vi phạm.",
                ],
            ),
            build_article("3", "Hiệu lực", ["Hợp đồng có hiệu lực từ ngày ký."]),
        ],
        appendices=[ParsedAppendix(title="PHỤ LỤC 1", lines=["Đơn giá: 10.000.000 đồng/tháng"])],
        signature=["ĐẠI DIỆN BÊN A", "ĐẠI DIỆN BÊN B", "Phó Giám đốc", "Giám đốc"],
    )


def _change(position: int, kind: str = "thay", **fields) -> Change:
    defaults = {
        "finding_id": 100 + position,
        "item": f"CH-{position:02d}",
        "position": position,
        "kind": kind,
        "article": "2" if kind == "thay" else None,
        "target": None,
        "text": None,
    }
    return Change(**(defaults | fields))  # type: ignore[arg-type]


def test_nothing_accepted_changes_nothing() -> None:
    """FR-34: không có thay đổi nào được chấp nhận → bản mới y hệt bản gốc."""
    contract = _contract()
    updated, results = apply_changes(contract, [])
    assert updated == contract and results == []
    # Chấp nhận mà không có đoạn sửa: vẫn không đổi, báo rõ để luật sư biết
    updated, [result] = apply_changes(contract, [_change(1, target="phạt 12%")])
    assert updated == contract
    assert not result.applied and "không có đoạn sửa" in (result.note or "")


def test_replaces_the_original_sentence_across_lines_and_quote_styles() -> None:
    contract = _contract()
    change = _change(
        1,
        # ngoặc thẳng thay cho ngoặc cong, dấu cách thay cho chỗ xuống dòng
        target='phạt 12% giá trị "phần nghĩa vụ" bị vi phạm.',
        text="phạt 8% giá trị phần nghĩa vụ bị vi phạm.",
    )
    updated, [result] = apply_changes(contract, [change])
    assert result.applied and result.article == "2"
    article = updated.article("2")
    assert article is not None
    assert article.lines == [
        "2.1. Bên vi phạm chịu phạt 8% giá trị phần nghĩa vụ bị vi phạm.",
        "2.2. Mức phạt 12% áp dụng cho mọi vi phạm.",
    ]
    assert [c.label for c in article.clauses] == ["1", "2"]  # khoản / điểm xếp lại
    assert updated.article("1") == contract.article("1")
    assert contract.article("2").lines[1] == "bị vi phạm."  # type: ignore[union-attr]  # bản gốc không đổi


def test_target_including_the_article_heading() -> None:
    heading = "Điều 3. Hiệu lực"
    kept, changed = apply_changes(
        _contract(),
        [
            _change(
                1,
                article="3",
                target=f"{heading} Hợp đồng có hiệu lực từ ngày ký.",
                text=f"{heading}\nHợp đồng có hiệu lực từ ngày ký đến hết 31/12/2027.",
            )
        ],
    )
    assert changed[0].applied
    assert kept.article("3").lines == ["Hợp đồng có hiệu lực từ ngày ký đến hết 31/12/2027."]  # type: ignore[union-attr]
    # Đoạn sửa đổi cả tên Điều thì không tự áp dụng
    _, [result] = apply_changes(
        _contract(),
        [_change(1, article="3", target=f"{heading} Hợp đồng", text="Điều 3. Thời hạn Hợp đồng")],
    )
    assert not result.applied and "tiêu đề" in (result.note or "")


def test_overlapping_ambiguous_or_missing_targets_are_left_for_manual_edit() -> None:
    contract = _contract()
    first = _change(
        1, target="2.1. Bên vi phạm chịu phạt 12%", text="2.1. Bên vi phạm chịu phạt 8%"
    )
    overlap = _change(2, target="chịu phạt 12% giá trị", text="chịu phạt 5% giá trị")
    twice = _change(3, target="12%", text="8%")  # có ở cả 2.1 và 2.2
    gone = _change(4, target="phạt 20%", text="phạt 8%")
    cut = _change(5, target="Bên vi phạm … mọi vi phạm", text="x")
    updated, results = apply_changes(contract, [cut, gone, twice, overlap, first])
    assert [r.finding_id for r in results] == [101, 102, 103, 104, 105]  # theo thứ tự đề xuất
    assert [r.applied for r in results] == [True, False, False, False, False]
    assert "CH-01" in (results[1].note or "")
    assert "2 lần" in (results[2].note or "")
    assert "Không còn tìm thấy" in (results[3].note or "")
    assert "lược bớt" in (results[4].note or "")
    assert updated.article("2").lines[0].startswith("2.1. Bên vi phạm chịu phạt 8% giá trị")  # type: ignore[union-attr]
    # Điều không có trong hợp đồng
    _, [result] = apply_changes(contract, [_change(1, article="9", target="x", text="y")])
    assert not result.applied and "Điều 9" in (result.note or "")


def test_parties_signature_and_appendix() -> None:
    changes = [
        _change(1, article=None, target="Phó Giám đốc", text="Giám đốc"),  # có ở 2 dòng → bỏ
        _change(2, article=None, target="Chức vụ: Phó Giám đốc", text="Chức vụ: Giám đốc"),
        _change(3, article="PL1", target="10.000.000 đồng/tháng", text="9.000.000 đồng/tháng"),
        _change(4, article="PL2", target="x", text="y"),
    ]
    updated, results = apply_changes(_contract(), changes)
    assert [r.applied for r in results] == [False, True, True, False]
    assert updated.parties[0].details[1] == ("Chức vụ", "Giám đốc")
    assert updated.signature[2] == "Phó Giám đốc"  # chỉ sửa đúng chỗ đề xuất nói tới
    assert updated.appendices[0].lines == ["Đơn giá: 9.000.000 đồng/tháng"]
    assert "Phụ lục 2" in (results[3].note or "")


def test_insertions_keep_the_numbers_of_later_articles() -> None:
    contract = _contract()  # Điều 1, 2, 3
    changes = [
        _change(1, "chen", text="Điều 4. Bảo mật\n4.1. Không tiết lộ.\n4.2. Trả lại tài liệu."),
        _change(
            2, "chen", text="Điều 3. Bảo hành\n3.1. Bảo hành 12 tháng."
        ),  # số đã có → sau Điều 2
        _change(3, "chen", text="ĐIỀU 2A: NGHIỆM THU\nNghiệm thu hằng tháng."),
        _change(
            4,
            "chen",
            text="Các bên giải quyết tranh chấp tại Tòa án.",
            title="Giải quyết tranh chấp",
        ),
        _change(5, "chen", text="Điều 9. Bất khả kháng\nTheo quy định của pháp luật."),
    ]
    updated, results = apply_changes(contract, changes)
    assert all(r.applied for r in results)
    assert [a.number for a in updated.articles] == ["1", "2", "2a", "2b", "3", "4", "5", "6"]
    assert {r.item: r.article for r in results} == {
        "CH-01": "4",
        "CH-02": "2b",
        "CH-03": "2a",
        "CH-04": "6",
        "CH-05": "5",
    }
    warranty = updated.article("2b")
    assert warranty is not None and warranty.title == "Bảo hành"
    assert warranty.lines == ["2b.1. Bảo hành 12 tháng."]  # khoản đánh số theo Điều mới
    assert updated.article("2a").title == "NGHIỆM THU"  # type: ignore[union-attr]
    assert updated.article("6").title == "Giải quyết tranh chấp"  # type: ignore[union-attr]
    assert updated.article("3") == contract.article("3")


_SECRECY = "Bên B bảo mật mọi thông tin, tài liệu, dữ liệu, bí quyết kinh doanh mà Bên B nhận được."


def test_one_line_insert_becomes_an_article_with_clauses() -> None:
    """Đoạn chèn viết liền một dòng (việc 6.3): trước đây cả đoạn thành tên Điều, Điều không có
    khoản nào; "Điều [●]" (chưa đánh số) nhận số Điều khi chèn."""
    contract = _contract()  # Điều 1, 2, 3
    changes = [
        _change(
            1,
            "chen",
            text="Điều 2A. Phạt vi phạm 2A.1. Bên B chịu phạt 8%. 2A.2. Tổng mức phạt ≤ 8%.",
        ),
        _change(2, "chen", text="Điều [●]. BẢO HIỂM [●].1. Hai Bên tham gia. [●].2. Bên A đóng."),
        _change(3, "chen", text=f"Điều 4. {_SECRECY}"),
    ]
    updated, results = apply_changes(contract, changes)
    assert all(r.applied for r in results)
    penalty = updated.article("2a")
    assert penalty is not None and penalty.title == "Phạt vi phạm"
    assert penalty.lines == ["2a.1. Bên B chịu phạt 8%.", "2a.2. Tổng mức phạt ≤ 8%."]
    assert [c.label for c in penalty.clauses] == ["1", "2"]
    insurance = updated.article("5")
    assert insurance is not None and insurance.title == "BẢO HIỂM"
    assert insurance.lines == ["5.1. Hai Bên tham gia.", "5.2. Bên A đóng."]
    secrecy = updated.article("4")  # một dòng dài, không tách được tên Điều → nội dung
    assert secrecy is not None and secrecy.title == "Điều khoản bổ sung"
    assert secrecy.lines == [_SECRECY]


def test_insert_after_matches_the_review_screen() -> None:
    numbers = ["1", "2", "3"]
    assert insert_after("Điều 4. Bảo mật", numbers) == "3"
    assert insert_after("Điều 2A. Nghiệm thu", numbers) == "2"
    assert insert_after("Điều 3. Bảo hành", numbers) == "2"
    assert insert_after("Điều 15. Khác", numbers) == "3"
    assert insert_after("Không đánh số", numbers) == "3"
    assert insert_after("Điều 1. X", []) is None
