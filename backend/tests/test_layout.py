"""Làm sạch bố cục PDF Công báo: đầu trang, trang xuất bản, chú thích, nối dòng."""

from legal_agent.legal_corpus.parsing.layout import (
    cut_at_imprint,
    dominant_size,
    group_footnotes,
    reflow,
    split_footnotes,
    split_footnotes_by_size,
    strip_gazette_noise,
)
from legal_agent.legal_corpus.parsing.readers import PdfLine


def test_strip_gazette_noise_removes_headers_page_numbers_and_issue_links():
    lines = [
        "CÔNG BÁO/Số 1293 + 1294/Ngày 11-9-2025 3",
        "2 CÔNG BÁO/Số 1245 + 1246/Ngày 28-12-2015",
        "(Tiếp theo Công báo số 1243 + 1244)",
        "(Xem tiếp Công báo số 1107 + 1108)",
        "PHẦN VĂN BẢN QUY PHẠM PHÁP LUẬT",
        "17",
        "",
        "Điều 1. Phạm vi điều chỉnh",
    ]
    assert strip_gazette_noise(lines) == ["Điều 1. Phạm vi điều chỉnh"]


def test_cut_at_imprint_drops_publisher_page():
    lines = [
        "Điều 136. Trả cổ tức",
        "Nội dung.",
        "VĂN PHÒNG CHÍNH PHỦ XUẤT BẢN",
        "Email: congbao@chinhphu.vn",
    ]
    assert cut_at_imprint(lines) == ["Điều 136. Trả cổ tức", "Nội dung."]


def test_reflow_joins_wrapped_lines_but_keeps_structure():
    lines = [
        "Điều 25. Thời gian thử việc của người",
        "lao động",  # tiêu đề Điều bị xuống dòng
        "Thời gian thử việc do hai bên thỏa thuận căn cứ vào tính chất",
        "và mức độ phức tạp của công việc:",
        "1. Không quá 180 ngày đối với công việc của người quản lý",
        "doanh nghiệp;",
        "a) Điểm a;",
        "CHƯƠNG MỚI",
        "Chương IV",
    ]
    assert reflow(lines) == [
        "Điều 25. Thời gian thử việc của người lao động",
        "Thời gian thử việc do hai bên thỏa thuận căn cứ vào tính chất"
        " và mức độ phức tạp của công việc:",
        "1. Không quá 180 ngày đối với công việc của người quản lý doanh nghiệp;",
        "a) Điểm a;",
        "CHƯƠNG MỚI",
        "Chương IV",
    ]


def test_split_footnotes_takes_bottom_of_page():
    page = [
        "CÔNG BÁO/Số 1/Ngày 1-1-2025 5",
        "Điều 31.6 (được bãi bỏ)",
        "Điều 32. Nội dung",
        "Nội dung điều 32 còn tiếp",
        "6",
        "Điều này được bãi bỏ theo quy định tại khoản 3 Điều 112 của Luật Quản lý ngoại thương",
        "số 05/2017/QH14.",
    ]
    body, notes = split_footnotes(page)
    assert body == page[:4]
    assert group_footnotes(notes) == [
        "6 Điều này được bãi bỏ theo quy định tại khoản 3 Điều 112 của Luật Quản lý ngoại thương"
        " số 05/2017/QH14."
    ]


def test_split_footnotes_ignores_pages_without_notes():
    page = ["Điều 1. A", "1. Khoản một;", "2. Khoản hai."]
    assert split_footnotes(page) == (page, [])


BODY, NOTE = 14.0, 12.0


def test_dominant_size_is_weighted_by_characters():
    pages = [[PdfLine("Nội dung chính rất dài của văn bản", BODY), PdfLine("1 Chú thích", NOTE)]]
    assert dominant_size(pages) == BODY


def test_trailing_small_text_is_footnote_even_without_number():
    # chú thích tràn từ trang trước: không bắt đầu bằng số thứ tự, có cả dòng "4. ..." trích dẫn
    page = [
        PdfLine("62 CÔNG BÁO/Số 1107 + 1108/Ngày 31-8-2025", BODY),
        PdfLine("Điều 215. Trách nhiệm các cơ quan quản lý nhà nước", BODY),
        PdfLine("3.49 Ủy ban nhân dân cấp tỉnh thực hiện quản lý nhà nước.", BODY),
        PdfLine("", None),
        PdfLine("bổ sung một số điều theo Luật số 72/2020/QH14 thì tiếp tục thực hiện.", NOTE),
        PdfLine("4. Đối với hồ sơ hợp lệ đề nghị chấp thuận chủ trương đầu tư...", NOTE),
        PdfLine(
            "49 Khoản này được sửa đổi, bổ sung theo quy định tại điểm a khoản 25 Điều 1", NOTE
        ),
    ]
    body, notes = split_footnotes_by_size(page, BODY)
    assert body[-1] == ""
    assert body[2].startswith("3.49 Ủy ban")
    assert notes[0].startswith("bổ sung một số điều")
    assert notes[-1].startswith("49 Khoản này")


def test_small_text_in_the_middle_is_not_footnote():
    page = [
        PdfLine("Điều 3. Mức lương tối thiểu", BODY),
        PdfLine("Vùng I 5.310.000 25.500", NOTE),  # bảng chữ nhỏ giữa trang
        PdfLine("2. Danh mục địa bàn được quy định tại Phụ lục.", BODY),
    ]
    assert split_footnotes_by_size(page, BODY) == ([line.text for line in page], [])


def test_page_entirely_in_small_text_is_not_footnote():
    page = [PdfLine("PHỤ LỤC DANH MỤC ĐỊA BÀN", NOTE), PdfLine("Vùng I: Hà Nội...", NOTE)]
    assert split_footnotes_by_size(page, BODY) == ([line.text for line in page], [])
