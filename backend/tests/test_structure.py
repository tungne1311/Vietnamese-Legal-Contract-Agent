from legal_agent.legal_corpus.parsing.structure import parse_structure

SAMPLE = [
    "BỘ LUẬT",
    "LAO ĐỘNG",
    "Bộ luật Lao động số 45/2019/QH14, được sửa đổi, bổ sung bởi:",
    "1. Luật Công nghiệp công nghệ số 71/2025/QH15, có hiệu lực từ ngày 01 tháng 01 năm 2026;",
    "2. Luật Dân số số 113/2025/QH15, có hiệu lực kể từ ngày 01 tháng 7 năm 2026.",
    "Căn cứ Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam;",
    "Chương I",
    "NHỮNG QUY ĐỊNH",
    "CHUNG",
    "Điều 1. Phạm vi điều chỉnh",
    "Bộ luật này quy định tiêu chuẩn lao động.",
    "Điều 2. Đối tượng áp dụng",
    "1. Người lao động.",
    "2. Người sử dụng lao động gồm:",
    "a) Doanh nghiệp;",
    "b) Hợp tác xã.",
    "Chương II",
    "HỢP ĐỒNG LAO ĐỘNG",
    "Mục 1",
    "GIAO KẾT HỢP ĐỒNG",
    "Điều 3. Thử việc",
    # dẫn chiếu, không phải tiêu đề:
    "Theo Điều 2. của Bộ luật này, thời gian thử việc do hai bên thỏa thuận.",
    "Điều 2. Tiêu đề lùi số",  # số nhỏ hơn → không phải tiêu đề mới
    "Chương II",  # lặp lại ở kỳ Công báo sau → bỏ qua
    "HỢP ĐỒNG LAO ĐỘNG",
    "Mục 29 (được bãi bỏ)",  # Mục 2 + số chú thích 9
    "Tiểu mục 1",
    "HỢP ĐỒNG VẬN CHUYỂN HÀNH KHÁCH",
    "Điều 4.19 (được bãi bỏ)",  # Điều 4 + số chú thích 19
    "Điều 5. Tiền lương",
    "1.500 đồng là ví dụ số tiền ở đầu dòng.",  # không phải khoản 1
    "1.36 Mức lương do hai bên thỏa thuận.",  # khoản 1 + số chú thích 36
    "238 Điều 3 của Luật số 36/2009/QH12 sửa đổi, bổ sung một số điều, có hiệu lực như sau:",
    "“Điều 3",
    "Điều 4. Quy định chuyển tiếp",  # trích dẫn trong chú thích
    "Bộ luật này đã được Quốc hội khóa XIV, kỳ họp thứ 8 thông qua ngày 20 tháng 11 năm 2019.",
    "CHỦ TỊCH QUỐC HỘI",
]


def test_preamble_and_amending_documents():
    parsed = parse_structure(SAMPLE)
    assert parsed.preamble[0] == "BỘ LUẬT"
    assert parsed.amended_by == [
        "Luật Công nghiệp công nghệ số 71/2025/QH15, có hiệu lực từ ngày 01 tháng 01 năm 2026",
        "Luật Dân số số 113/2025/QH15, có hiệu lực kể từ ngày 01 tháng 7 năm 2026",
    ]


def test_articles_clauses_points_and_hierarchy():
    parsed = parse_structure(SAMPLE)
    assert [a.number for a in parsed.articles] == ["1", "2", "3", "4", "5"]

    art1, art2, art3, art4, art5 = parsed.articles
    assert art1.chapter == "I"
    assert art1.chapter_title == "NHỮNG QUY ĐỊNH CHUNG"
    assert art1.intro == "Bộ luật này quy định tiêu chuẩn lao động."

    assert [c.label for c in art2.clauses] == ["1", "2"]
    assert [p.label for p in art2.clauses[1].points] == ["a", "b"]

    assert (art3.chapter, art3.section, art3.section_title) == ("II", "1", "GIAO KẾT HỢP ĐỒNG")
    assert "Theo Điều 2. của Bộ luật này" in art3.intro
    assert "Điều 2. Tiêu đề lùi số" in art3.intro

    assert art4.section == "2"
    assert (art4.subsection, art4.subsection_title) == ("1", "HỢP ĐỒNG VẬN CHUYỂN HÀNH KHÁCH")
    assert art4.title == "(được bãi bỏ)"

    assert art5.intro == "1.500 đồng là ví dụ số tiền ở đầu dòng."
    assert [(c.label, c.text) for c in art5.clauses] == [("1", "Mức lương do hai bên thỏa thuận.")]


def test_footnotes_and_closing_are_separated():
    parsed = parse_structure(SAMPLE)
    assert len(parsed.footnotes) == 1
    assert parsed.footnotes[0].startswith("238 Điều 3 của Luật số 36/2009/QH12")
    assert "Điều 4. Quy định chuyển tiếp" in parsed.footnotes[0]
    assert parsed.closing[0].startswith("Bộ luật này đã được Quốc hội")
    assert parsed.closing[-1] == "CHỦ TỊCH QUỐC HỘI"
    assert not any("Điều 4. Quy định chuyển tiếp" in w for w in parsed.warnings)


def test_full_text_renders_article():
    article = parse_structure(SAMPLE).articles[1]
    assert article.full_text() == (
        "Điều 2. Đối tượng áp dụng\n"
        "1. Người lao động.\n"
        "2. Người sử dụng lao động gồm:\n"
        "a) Doanh nghiệp;\n"
        "b) Hợp tác xã."
    )


def test_single_unnumbered_amending_law_and_stop_at_basis():
    parsed = parse_structure(
        [
            "Luật Trọng tài thương mại số 54/2010/QH12, được sửa đổi, bổ sung bởi:",
            "Luật số 81/2025/QH15 ngày 24 tháng 6 năm 2025 của Quốc hội, có hiệu lực từ 01/7/2025.",
            "Căn cứ Hiến pháp được sửa đổi theo Nghị quyết số 51/2001/QH10;",
            "Điều 1. Phạm vi điều chỉnh",
        ]
    )
    assert parsed.amended_by == [
        "Luật số 81/2025/QH15 ngày 24 tháng 6 năm 2025 của Quốc hội, có hiệu lực từ 01/7/2025"
    ]
