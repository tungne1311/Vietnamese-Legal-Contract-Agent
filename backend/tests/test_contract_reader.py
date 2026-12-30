"""Đọc hợp đồng upload: tách cấu trúc, gộp dòng PDF, OCR (client giả), đọc lại bộ hợp đồng thử."""

import io

import pypdfium2 as pdfium
import pytest
from google.cloud import documentai

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import ScannedDocumentError, parse_contract, read_contract
from legal_agent.contract_reader.evaluation import char_errors, score_reading, summarize
from legal_agent.contract_reader.models import Line, OcrText, TableBlock
from legal_agent.contract_reader.ocr import DocumentAiOcr, OcrError, document_lines, split_pdf
from legal_agent.contract_reader.readers import (
    ContractReadError,
    clean_ocr_lines,
    ocr_quality_warning,
    reflow,
    text_layer_problem,
)
from legal_agent.contracts import load_contracts, render_docx

X_CODES = ["0100000001"]
X_NAME = r"(?<!\w)X(?!\w)"


def _parse(*items):
    blocks = [TableBlock(rows=i) if isinstance(i, list) else Line(i) for i in items]
    return parse_contract(
        blocks, source="t.docx", source_format="docx", x_tax_codes=X_CODES, x_name_pattern=X_NAME
    )


HEADER = [
    "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM",
    "Độc lập - Tự do - Hạnh phúc",
    "———————",
    "HỢP ĐỒNG MUA BÁN",
    "THIẾT BỊ VĂN PHÒNG",
    "Số: 12/2026/HĐMB",
    "Căn cứ Bộ luật Dân sự số 91/2015/QH13;",
    "Hôm nay, ngày 05 tháng 3 năm 2026, chúng tôi gồm:",
]


def test_header_parties_and_x_are_recognised():
    c = _parse(
        *HEADER,
        "BÊN BÁN (gọi tắt là Bên A):",
        "CÔNG TY TNHH THIẾT BỊ VÀ GIẢI PHÁP CÔNG NGHỆ",
        "MINH AN",  # tên dài xuống dòng
        "Mã số doanh nghiệp: 0109000123",
        "Người đại diện: Ông Lê Văn Bình – Chức vụ: Giám đốc",
        "BÊN B: CÔNG TY CỔ PHẦN TẬP ĐOÀN X",  # tên ngay sau dấu hai chấm
        "Mã số doanh nghiệp: 0100000001",
        "Hai bên thống nhất ký kết hợp đồng với các điều khoản sau:",
        "Điều 1. Hàng hóa",
        "Bên A bán máy in cho Bên B.",
    )
    assert c.title == "HỢP ĐỒNG MUA BÁN THIẾT BỊ VĂN PHÒNG"
    assert c.number == "Số: 12/2026/HĐMB"
    assert c.preamble == ["Căn cứ Bộ luật Dân sự số 91/2015/QH13;"]
    assert c.intro.startswith("Hôm nay")
    a, b = c.parties
    assert (a.role, a.name) == ("A", "CÔNG TY TNHH THIẾT BỊ VÀ GIẢI PHÁP CÔNG NGHỆ MINH AN")
    assert a.details[1] == ("Người đại diện", "Ông Lê Văn Bình – Chức vụ: Giám đốc")
    assert (b.role, b.name, b.is_x) == ("B", "CÔNG TY CỔ PHẦN TẬP ĐOÀN X", True)
    assert c.x_party == "B" and c.lead_in.startswith("Hai bên") and c.warnings == []


def test_party_role_falls_back_to_order_and_x_is_found_by_tax_code():
    c = _parse(
        "NGƯỜI SỬ DỤNG LAO ĐỘNG (sau đây gọi là “Công ty”):",
        "CHI NHÁNH CÔNG TY ABC",
        "Mã số thuế: 0100000001-002",
        "NGƯỜI LAO ĐỘNG (sau đây gọi là “Người lao động”):",
        "Ông Trần Văn C",
        "Điều 1. Công việc",
        "Nhân viên kho.",
    )
    assert [p.role for p in c.parties] == ["A", "B"]
    assert c.x_party == "A"


def test_articles_clauses_and_points_in_several_numbering_styles():
    c = _parse(
        "ĐIỀU 1: PHẠT VI PHẠM",
        "1.1. Bên B chậm giao hàng chịu phạt:",
        "a) 0,5% mỗi ngày;",
        "b) tối đa 8% giá trị phần chậm giao.",
        "Mức phạt được khấu trừ vào tiền thanh toán.",  # đoạn mới sau danh sách điểm
        "1.2. Ngoài tiền phạt, bên vi phạm bồi thường thiệt hại",
        "theo quy định của pháp luật.",  # khoản có hai đoạn
        "ĐIỀU 2",
        "BẢO HÀNH",  # tên Điều ở dòng sau
        "(1) Bảo hành 12 tháng.",
        "2) Chi phí do Bên B chịu.",
    )
    first, second = c.articles
    assert (first.number, first.title) == ("1", "PHẠT VI PHẠM")
    assert [(k.label, k.marker) for k in first.clauses] == [
        ("1", "1.1."),
        (None, None),
        ("2", "1.2."),
    ]
    assert [p.label for p in first.clauses[0].points] == ["a", "b"]
    assert first.clauses[2].text.endswith("bồi thường thiệt hại\ntheo quy định của pháp luật.")
    assert (second.title, [k.label for k in second.clauses]) == ("BẢO HÀNH", ["1", "2"])
    assert len(first.lines) == 6  # nguyên văn mọi đoạn, không mất dòng nào


def test_keywords_misread_by_ocr_on_a_blurry_scan_are_still_recognised():
    """Scan mờ: OCR đọc sai dấu ở "Điều", "BÊN", viết hoa "SỐ" — một từ khóa đọc sai không được
    làm mất cả một bên hay mọi Điều phía sau (việc 7.3)."""
    c = _parse(
        "HỢP ĐỒNG DỊCH VỤ",
        "SỐ: 06/2026/HĐDV",
        "Cân cử Bộ luật Dân sự số 91/2015/QH13;",  # "Căn cứ" đọc sai
        "Cần cử Luật Thương mại số 36/2005/QH11;",
        "BẾN A (Bên đặt hàng):",
        "CÔNG TY CỔ PHẦN TẬP ĐOÀN X",
        "Mã số doanh nghiệp: 0100000001",
        "BEN B (Bên cung cấp):",
        "ÔNG TRẦN VĂN C",
        "Tài khoản số: 0021 0045 2871 tại Ngân hàng TMCP Hưng Phát",
        "Nghề nghiệp: Họa sĩ",
        "Điều 1. Phạm vi",
        "Bên B thiết kế ấn phẩm cho Bên A.",
        "Diều 2. Giá dịch vụ",  # "Đ" đọc thành "D"
        "Giá 10.000.000 đồng.",
        "ĐIÊU 3. THANH TOÁN",  # mất dấu huyền
        "Thanh toán trong 30 ngày.",
        "Điều 4. Hiệu lực",
        "Hợp đồng có hiệu lực từ ngày ký.",
    )
    assert c.number == "SỐ: 06/2026/HĐDV"
    assert [line[:6] for line in c.preamble] == ["Cân cử", "Cần cử"]
    assert [(p.role, p.name) for p in c.parties] == [
        ("A", "CÔNG TY CỔ PHẦN TẬP ĐOÀN X"),
        ("B", "ÔNG TRẦN VĂN C"),
    ]
    assert c.x_party == "A"
    assert [k for k, _ in c.parties[1].details] == ["Tài khoản số", "Nghề nghiệp"]
    assert [(a.number, a.title) for a in c.articles] == [
        ("1", "Phạm vi"),
        ("2", "Giá dịch vụ"),
        ("3", "THANH TOÁN"),
        ("4", "Hiệu lực"),
    ]


def test_misread_keywords_do_not_turn_ordinary_lines_into_parties_or_articles():
    c = _parse(
        "BÊN A: CÔNG TY CỔ PHẦN TẬP ĐOÀN X",
        "BẾN THÀNH LOGISTICS",  # tên dài xuống dòng, không phải nhãn một bên
        "Điều 1. Giao hàng",
        "Giao tại bến cảng Cát Lái.",
        "Đều 2. Không phải tiêu đề",  # không phải "Điều"
        "Điều 2. Thanh toán",
        "Chuyển khoản.",
    )
    assert [p.name for p in c.parties] == ["CÔNG TY CỔ PHẦN TẬP ĐOÀN X BẾN THÀNH LOGISTICS"]
    assert [a.number for a in c.articles] == ["1", "2"]


def test_cited_article_inside_text_is_not_a_new_article():
    c = _parse(
        "Điều 11. Chấm dứt",
        "11.2. Không cần báo trước trong các trường hợp tại khoản 2",
        "Điều 35.",  # PDF ngắt dòng ngay trước “Điều 35.”
        "Điều 5. Cam kết",  # trích dẫn có tên nhưng sai số thứ tự (sau Điều 11 phải là 12)
        "Điều 12. Hiệu lực",
        "Hợp đồng có hiệu lực từ ngày ký.",
    )
    assert [a.number for a in c.articles] == ["11", "12"]
    assert c.articles[0].lines[1:] == ["Điều 35.", "Điều 5. Cam kết"]


def test_signature_is_kept_apart_and_appendix_keeps_title_and_table():
    c = _parse(
        "Điều 1. Điều khoản chung",
        "Hợp đồng lập thành 02 bản.",
        [["ĐẠI DIỆN BÊN A\nGIÁM ĐỐC\n\nNguyễn Văn An", "ĐẠI DIỆN BÊN B"]],
        "PHỤ LỤC 01: DANH MỤC HÀNG HÓA",
        "VÀ TIẾN ĐỘ GIAO HÀNG",
        "(Kèm theo Hợp đồng số 12/2026)",
        [["STT", "Tên hàng"], ["1", "Máy in"]],
    )
    assert c.articles[0].lines == ["Hợp đồng lập thành 02 bản."]
    # khối ký tên: từng dòng trong ô (chức danh, họ tên) — để rà soát thẩm quyền người ký
    assert c.signature == ["ĐẠI DIỆN BÊN A", "GIÁM ĐỐC", "Nguyễn Văn An", "ĐẠI DIỆN BÊN B"]
    (appendix,) = c.appendices
    assert appendix.title == "PHỤ LỤC 01: DANH MỤC HÀNG HÓA VÀ TIẾN ĐỘ GIAO HÀNG"
    assert appendix.tables == [[["STT", "Tên hàng"], ["1", "Máy in"]]]


def test_signature_lines_from_pdf_do_not_leak_into_the_last_article():
    c = _parse(
        "Điều 1. Hiệu lực",
        "Mỗi bên giữ 01 bản.",
        "NGƯỜI SỬ DỤNG LAO ĐỘNG NGƯỜI LAO ĐỘNG",
        "GIÁM ĐỐC",
    )
    assert c.articles[0].lines == ["Mỗi bên giữ 01 bản."]
    assert c.signature == ["NGƯỜI SỬ DỤNG LAO ĐỘNG NGƯỜI LAO ĐỘNG", "GIÁM ĐỐC"]


def test_reflow_joins_wrapped_lines_but_never_across_new_blocks():
    width = "Bên A thanh toán cho Bên B toàn bộ giá trị hợp đồng trong thời hạn đã thỏa thuận và"
    lines = [
        width,
        "đúng phương thức nêu tại Điều 3;",  # chữ thường → nối
        "mọi thay đổi phải lập thành văn bản.",  # chữ thường sau dấu “;” → vẫn nối
        "2.2. Bảo lãnh có hiệu lực đến hết ngày 30 tháng 9 năm cuối cùng của thời hạn bảo hành",
        "2027. Bên A không được nhận lại bảo lãnh.",  # “2027.” không phải số khoản
        "a) điểm mới;",
    ]
    assert reflow(lines) == [
        f"{width} đúng phương thức nêu tại Điều 3; mọi thay đổi phải lập thành văn bản.",
        "2.2. Bảo lãnh có hiệu lực đến hết ngày 30 tháng 9 năm cuối cùng của thời hạn bảo hành "
        "2027. Bên A không được nhận lại bảo lãnh.",
        "a) điểm mới;",
    ]


def test_reflow_is_not_fooled_by_many_short_table_lines():
    """Hợp đồng dài nhiều bảng (việc 7.3): mỗi ô bảng trong PDF là một dòng ngắn. Độ dài dòng kín
    khổ vẫn phải ước theo dòng văn bản, không thì tiêu đề Điều, tên phụ lục bị nối dòng sau vào."""
    prose = "Bên A thanh toán cho Bên B toàn bộ giá trị hợp đồng trong thời hạn đã thỏa thuận và"
    lines = [
        prose,
        "đúng phương thức nêu tại Điều 3.",
        "Điều 26. Chuyển giao quyền và nghĩa vụ",
        "Bên B không được chuyển giao quyền, nghĩa vụ khi chưa có chấp thuận của Bên A.",
        "PHỤ LỤC 03: DANH MỤC PHỤ TÙNG, VẬT TƯ THAY THẾ",
        "(Kèm theo Hợp đồng số 64/2026/HĐMB/X-PT ngày 12/5/2026)",
        *["Cái", "1.710.000", "03 ngày", "Gioăng"] * 30,  # 120 ô bảng
    ]
    out = reflow(lines)
    assert out[:5] == [
        f"{prose} đúng phương thức nêu tại Điều 3.",
        "Điều 26. Chuyển giao quyền và nghĩa vụ",
        lines[3],
        "PHỤ LỤC 03: DANH MỤC PHỤ TÙNG, VẬT TƯ THAY THẾ",
        lines[5],
    ]


def test_every_test_contract_is_read_back_exactly_from_docx(tmp_path):
    for doc in load_contracts(REPO_ROOT / "data" / "contracts"):
        path = tmp_path / f"{doc.id}.docx"
        render_docx(doc, path)
        parsed = read_contract(
            path,
            x_tax_codes=["0100000001", "0100000002", "0100000003", "0100000004"],
            x_name_pattern=X_NAME,
        )
        assert score_reading(parsed, doc).problems == [], doc.id


# --- định dạng file + OCR ---------------------------------------------------------------


def _blank_pdf(pages: int) -> bytes:
    pdf = pdfium.PdfDocument.new()
    for _ in range(pages):
        pdf.new_page(595, 842)
    buffer = io.BytesIO()
    pdf.save(buffer)
    return buffer.getvalue()


class FakeDocAi:
    """Client Document AI giả: lần gọi thứ i trả về texts[i], ghi lại các request."""

    def __init__(self, *texts: str, confidence: list[float] | None = None) -> None:
        self.texts = list(texts)
        self.confidence = confidence  # độ tin cậy của từng dòng (mặc định 0,99)
        self.requests = []

    def process_document(self, request):
        self.requests.append(request)
        text = self.texts[len(self.requests) - 1]
        lines = [  # mỗi dòng chữ là một Line, trỏ vào toàn văn bằng text_anchor
            documentai.Document.Page.Line(
                layout=documentai.Document.Page.Layout(
                    confidence=self.confidence[i] if self.confidence else 0.99,
                    text_anchor=documentai.Document.TextAnchor(
                        text_segments=[
                            documentai.Document.TextAnchor.TextSegment(
                                start_index=start, end_index=start + len(part)
                            )
                        ]
                    ),
                )
            )
            for i, (start, part) in enumerate(_offsets(text.split("\n")))
        ]
        document = documentai.Document(text=text, pages=[documentai.Document.Page(lines=lines)])
        return documentai.ProcessResponse(document=document)


def _offsets(parts):
    start = 0
    for part in parts:
        yield start, part
        start += len(part) + 1


def test_scanned_pdf_needs_ocr_and_is_read_through_document_ai(tmp_path):
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(_blank_pdf(20))
    with pytest.raises(ScannedDocumentError, match="cần OCR"):
        read_contract(scan)

    # 20 trang > 15 → 2 lần gọi; câu của khoản 1.1 bị ngắt giữa trang 15 và 16
    client = FakeDocAi("Điều 1. Đối tượng\n1.1. Bên A bán", "máy in cho Bên B.\nĐiều 2. Giá")
    ocr = DocumentAiOcr("du-an", "us", "abc123", client=client)
    contract = read_contract(scan, ocr=ocr)

    assert contract.source_format == "ocr"
    assert len(client.requests) == 2
    request = client.requests[0]
    assert request.name == "projects/du-an/locations/us/processors/abc123"
    assert request.raw_document.mime_type == "application/pdf"
    assert list(request.process_options.ocr_config.hints.language_hints) == ["vi"]
    assert [a.number for a in contract.articles] == ["1", "2"]
    # dòng bắt đầu bằng chữ thường được gộp lại như với PDF
    assert contract.articles[0].clauses[0].text == "Bên A bán máy in cho Bên B."


def test_document_ai_lines_follow_text_anchors():
    response = FakeDocAi("Điều 1. Tên\n  1.1.   Nội dung  ").process_document(request=None)
    assert document_lines(response.document) == ["Điều 1. Tên", "1.1. Nội dung"]


def test_blurry_scan_gets_a_warning_from_document_ai_confidence(tmp_path):
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(_blank_pdf(1))
    text = "Điều 1. Đối tượng\nBên A bán máy in.\nĐiều 2. Giá\nGiá 10 triệu đồng."
    clear = DocumentAiOcr("p", "us", "x", client=FakeDocAi(text, confidence=[0.97] * 4))
    assert read_contract(scan, ocr=clear).warnings[-2:] == [
        "Không thấy phần thông tin các bên trước Điều 1",
        "Nhận ra 0 bên, cần đúng 2",
    ]
    blurry = DocumentAiOcr(
        "p", "us", "x", client=FakeDocAi(text, confidence=[0.97, 0.8, 0.95, 0.85])
    )
    warning = read_contract(scan, ocr=blurry).warnings[0]
    assert warning.startswith("Bản scan có vẻ mờ: OCR không chắc chắn ở 50% số dòng")


def test_ocr_quality_warning_needs_enough_unsure_lines():
    assert ocr_quality_warning(OcrText(["a"] * 20, [0.95] * 14 + [0.9] * 6)) is not None  # 30%
    assert ocr_quality_warning(OcrText(["a"] * 20, [0.95] * 15 + [0.9] * 5)) is None  # 25%
    assert ocr_quality_warning(OcrText(["a"] * 20)) is None  # bộ đệm cũ: không có điểm


def test_ocr_cache_keeps_confidence_and_reads_the_old_format(tmp_path):
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(_blank_pdf(1))
    cache = tmp_path / "cache"
    ocr = DocumentAiOcr(
        "p", "us", "x", client=FakeDocAi("A\nB", confidence=[0.9, 0.5]), cache_dir=cache
    )
    ocr.read(scan)
    again = DocumentAiOcr("p", "us", "x", client=FakeDocAi(), cache_dir=cache).read(scan)
    assert (again.lines, again.confidences) == (["A", "B"], [0.9, 0.5])
    (cached,) = cache.iterdir()
    cached.write_text('["A", "B"]', encoding="utf-8")  # bộ đệm ghi trước việc 7.3
    old = DocumentAiOcr("p", "us", "x", client=FakeDocAi(), cache_dir=cache).read(scan)
    assert (old.lines, old.confidences) == (["A", "B"], None)


def test_ocr_cache_avoids_paying_twice_for_the_same_file(tmp_path):
    scan = tmp_path / "scan.pdf"
    scan.write_bytes(_blank_pdf(2))
    client = FakeDocAi("Điều 1. Đối tượng", "không được gọi lần hai")
    ocr = DocumentAiOcr("du-an", "us", "abc123", client=client, cache_dir=tmp_path / "cache")
    assert ocr.read(scan).lines == ocr.read(scan).lines == ["Điều 1. Đối tượng"]
    assert len(client.requests) == 1
    no_cache = DocumentAiOcr("du-an", "us", "abc123", client=FakeDocAi("A", "B"))
    no_cache.read(scan)
    no_cache.read(scan)
    assert len(no_cache._client.requests) == 2  # mặc định không lưu nội dung hợp đồng ra đĩa


def test_ocr_errors_are_reported_clearly(tmp_path):
    class Broken:
        def process_document(self, request):
            raise RuntimeError("403 PERMISSION_DENIED")

    image = tmp_path / "trang1.png"
    image.write_bytes(b"\x89PNG")
    with pytest.raises(OcrError, match="PERMISSION_DENIED"):
        DocumentAiOcr("p", "us", "x", client=Broken()).read(image)
    with pytest.raises(ScannedDocumentError):
        read_contract(image)  # ảnh mà chưa cấu hình OCR


def test_split_pdf_keeps_every_page():
    parts = split_pdf(_blank_pdf(31), 15)
    assert [len(pdfium.PdfDocument(p)) for p in parts] == [15, 15, 1]
    assert split_pdf(small := _blank_pdf(3), 15) == [small]


def test_old_doc_format_is_rejected_with_a_hint(tmp_path):
    old = tmp_path / "hop-dong.doc"
    old.write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(ContractReadError, match="lưu thành .docx"):
        read_contract(old)


def test_ocr_lookalike_letters_are_fixed_only_in_vietnamese_text():
    lines = [
        "CHI NHÁNH TẠI THÀNH PHỐ HỒ",
        "CHÍ ΜΙΝΗ",
        "Số: 07/2026/HĐLĐ-XÐN",
        "ΔΕΛΤΑ, sai lệch ∆Ε 3",
    ]
    assert clean_ocr_lines(lines) == [
        "CHI NHÁNH TẠI THÀNH PHỐ HỒ",
        "CHÍ MINH",  # chữ Hy Lạp Μ Ι Ν Η → chữ Latin
        "Số: 07/2026/HĐLĐ-XĐN",  # Ð (Iceland) → Đ
        "ΔΕΛΤΑ, sai lệch ∆E 3",  # từ có Δ, Λ là chữ Hy Lạp thật → giữ nguyên
    ]
    assert clean_ocr_lines(["ΚΑΛΗΜΕΡΑ ΣΑΣ"]) == ["ΚΑΛΗΜΕΡΑ ΣΑΣ"]  # văn bản tiếng Hy Lạp


def test_reflow_keeps_party_details_and_lead_in_on_their_own_lines():
    width = "Địa chỉ: Tầng 18, Tòa nhà X Tower, số 99 đường Trần Duy Hưng, phường Yên Hòa, Hà Nội"
    lines = [
        width,
        "Văn phòng giao dịch: số 5 Láng Hạ",  # tên mục lạ vẫn là dòng mới (phần đầu hợp đồng)
        "Người đại diện: Bà Phạm Thu Hà – Chức vụ: Giám đốc Khối Dịch vụ khách hàng toàn quốc và",
        "Hai Bên thống nhất ký kết Hợp đồng với các điều khoản sau:",
        "Điều 1. Thanh toán",
        "Bên A thanh toán cho Bên B toàn bộ giá trị hợp đồng trong thời hạn đã thỏa thuận và theo",
        "Hóa đơn: bản gốc do Bên B phát hành.",  # sau Điều 1: dòng bị ngắt vẫn được nối
    ]
    assert reflow(lines) == [
        width,
        "Văn phòng giao dịch: số 5 Láng Hạ",
        "Người đại diện: Bà Phạm Thu Hà – Chức vụ: Giám đốc Khối Dịch vụ khách hàng toàn quốc và",
        "Hai Bên thống nhất ký kết Hợp đồng với các điều khoản sau:",
        "Điều 1. Thanh toán",
        lines[5] + " " + lines[6],
    ]


def test_garbled_scanner_text_layer_is_sent_to_ocr():
    """Bản scan có lớp chữ do máy scan tự nhận dạng mà không có tiếng Việt (gặp ở hợp đồng thật)."""
    vietnamese = ["Điều 5. Bên A thanh toán cho Bên B trong vòng 30 ngày kể từ ngày nhận hóa đơn."]
    garbled = ["HOP DONG KINIT Tf Gói thiu: Cung ciip nguy6n liQu, thuc phim, sin ph6m dinh du6ng"]
    assert text_layer_problem(vietnamese * 40, pages=1) is None
    assert "nhận dạng hỏng" in text_layer_problem(garbled * 40, pages=1)
    assert "không có lớp chữ" in text_layer_problem(["12"], pages=3)
    # quá ít chữ để thống kê (vd trang chỉ có bảng số) → không kết luận theo ngôn ngữ
    assert text_layer_problem(["A1 B2 C3 " * 30], pages=1) is None


# --- Nhãn các bên kiểu hợp đồng thật (data/contracts/real/) — tên đã thay bằng tên giả --------


def _parties(*party_lines):
    contract = _parse(
        "HỢP ĐỒNG MUA BÁN",
        "Chúng tôi gồm các bên dưới đây:",
        *party_lines,
        "Hai bên thống nhất ký kết hợp đồng với các điều khoản sau:",
        "Điều 1. Đối tượng hợp đồng",
        "Bên A: thanh toán đúng hạn.",  # trong thân hợp đồng — không phải nhãn một bên
    )
    return [(p.role, p.name) for p in contract.parties], contract


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (  # chữ thường "Bên A :"
            [
                "Bên A : CÔNG TY TNHH SẢN XUẤT AN PHÚ",
                "MST: 0109000111",
                "Bên B: TRƯỜNG MẦM NON SEN",
            ],
            [("A", "CÔNG TY TNHH SẢN XUẤT AN PHÚ"), ("B", "TRƯỜNG MẦM NON SEN")],
        ),
        (  # có số đứng trước, không cách
            ["1.BÊN MUA (BÊN A) : TRƯỜNG MẦM NON SEN", "2.BÊN BÁN (BÊN B) : CÔNG TY TNHH BÌNH AN"],
            [("A", "TRƯỜNG MẦM NON SEN"), ("B", "CÔNG TY TNHH BÌNH AN")],
        ),
        (  # vai trò không bắt đầu bằng "Bên", tên ở dòng "Tên …:"
            [
                "Chủ đầu tư (sau đây gọi là Bên A)",
                "Tên Chủ đầu tư: Trường Mầm Non Sen",
                "Nhà thầu (sau đây gọi là Bên B)",
                "Tên nhà thầu: Công Ty Cổ Phần Bình An",
            ],
            [("A", "Trường Mầm Non Sen"), ("B", "Công Ty Cổ Phần Bình An")],
        ),
        (  # VIẾT HOA, tên công ty xuống dòng
            [
                "CHỦ ĐẦU TƯ (BÊN A): TRƯỜNG MẦM NON SEN",
                "Địa chỉ: xã An Bình",
                "NHÀ THẦU (BÊN B): CÔNG TY TNHH PHÁT TRIỂN VÀ THƯƠNG",
                "MẠI BÌNH AN",
            ],
            [("A", "TRƯỜNG MẦM NON SEN"), ("B", "CÔNG TY TNHH PHÁT TRIỂN VÀ THƯƠNG MẠI BÌNH AN")],
        ),
        (  # nhãn ở chỗ tên; tên thật ở "Ông/bà:", "Cơ quan, đơn vị:"
            [
                "1. BÊN A: NGƯỜI SỬ DỤNG LAO ĐỘNG",
                "Ông/bà: Lê Văn Hùng",
                "2. BÊN B: NGƯỜI LAO ĐỘNG LÀ NGƯỜI GIÚP VIỆC GIA ĐÌNH",
                "Ông/bà: Trần Thị Mai",
            ],
            [("A", "Lê Văn Hùng"), ("B", "Trần Thị Mai")],
        ),
        (
            [
                "BÊN A",
                "BÊN SỬ DỤNG DỊCH VỤ",
                "Cơ quan, đơn vị: Sở Kế hoạch tỉnh Bình An",
                "BÊN B: BÊN CUNG ỨNG DỊCH VỤ",
                "Tên doanh nghiệp: Công ty TNHH Sen",
            ],
            [("A", "Sở Kế hoạch tỉnh Bình An"), ("B", "Công ty TNHH Sen")],
        ),
        (  # tiêu đề phương án "1.1. Đối với …:" không phải tên
            [
                "BÊN SỬ DỤNG DỊCH VỤ (Gọi tắt là Bên A):",
                "1.1. Đối với Cơ quan/Tổ chức/Hộ kinh doanh:",
                "Tên Cơ quan/Tổ chức/Hộ kinh doanh: Công ty TNHH Sen",
                "BÊN CUNG CẤP DỊCH VỤ (Gọi tắt là Bên B):",
                "Tổ chức cung cấp dịch vụ: Trung tâm Bình An",
            ],
            [("A", "Công ty TNHH Sen"), ("B", "Tổ chức cung cấp dịch vụ: Trung tâm Bình An")],
        ),
    ],
)
def test_party_labels_seen_in_real_contracts(lines, expected):
    parties, contract = _parties(*lines)
    assert parties == expected
    assert [a.number for a in contract.articles] == ["1"]


def test_bulleted_basis_lines_and_xet_lines_are_preamble():
    """Phần "Căn cứ" có gạch đầu dòng, và dòng "Xét …" — không mất khi đọc (việc 5.4)."""
    c = _parse(
        "HỢP ĐỒNG MUA BÁN HÀNG HÓA",
        "- Căn cứ Bộ luật Dân sự số 91/2015/QH13;",
        "– Căn cứ Luật Thương mại số 36/2005/QH11;",
        "Xét nhu cầu và khả năng của hai bên,",
        "Hôm nay, ngày 05 tháng 3 năm 2026, chúng tôi gồm:",
        "BÊN A: CÔNG TY SEN",
        "BÊN B: CÔNG TY CỔ PHẦN TẬP ĐOÀN X",
        "Điều 1. Hàng hóa",
        "Bên A bán máy in cho Bên B.",
    )
    assert c.preamble == [
        "- Căn cứ Bộ luật Dân sự số 91/2015/QH13;",
        "– Căn cứ Luật Thương mại số 36/2005/QH11;",
        "Xét nhu cầu và khả năng của hai bên,",
    ]
    assert [p.name for p in c.parties] == ["CÔNG TY SEN", "CÔNG TY CỔ PHẦN TẬP ĐOÀN X"]


def test_preamble_mentioning_a_party_is_not_a_party_label():
    parties, _ = _parties(
        "Căn cứ hồ sơ năng lực của nhà thầu (Bên B);",
        "BÊN A: CÔNG TY SEN",
        "BÊN B: CÔNG TY BÌNH AN",
    )
    assert parties == [("A", "CÔNG TY SEN"), ("B", "CÔNG TY BÌNH AN")]


def test_wrapped_sentence_starting_with_party_name_is_not_a_label():
    from legal_agent.contract_reader.structure import is_party_label

    assert not is_party_label("Bên B (kể cả ngoài giờ làm việc) và cung cấp cho khách hàng")
    assert not is_party_label("Chủ đầu tư (Bên A) có trách nhiệm thanh toán")
    assert is_party_label("Bên A (Bên mua): CÔNG TY SEN")
    assert is_party_label("NHÀ THẦU (BÊN B): CÔNG TY BÌNH AN")


def test_detail_lines_glued_together_are_split():
    from legal_agent.contract_reader.structure import split_details

    assert split_details(
        "Nơi mở tài khoản", "...... Đại diện theo pháp luật (hoặc người được uỷ quyền): ...."
    ) == [
        ("Nơi mở tài khoản", "......"),
        ("Đại diện theo pháp luật (hoặc người được uỷ quyền)", "...."),
    ]
    assert split_details("Người đại diện", "Ông Lê Văn Hùng Chức vụ: Giám Đốc") == [
        ("Người đại diện", "Ông Lê Văn Hùng"),
        ("Chức vụ", "Giám Đốc"),
    ]
    # "Địa chỉ" là một phần của tên đường, không có ":" phía sau → không tách
    assert split_details("Trụ sở", "Số 5 phố Địa chỉ Mới, Hà Nội") == [
        ("Trụ sở", "Số 5 phố Địa chỉ Mới, Hà Nội")
    ]


def test_char_errors_counts_edits():
    assert char_errors("Điều 5. Thanh toán", "Điều 5. Thanh toán") == 0
    assert char_errors("Diều 5. Thanh toán", "Điều 5. Thanh toán") == 1  # thay 1 ký tự
    assert char_errors("Điều 5. Thanh toan", "Điều 5. Thanh toán") == 1
    assert char_errors("Điều 5.", "Điều 5. Phạt") == 5  # thiếu " Phạt"
    assert char_errors("", "abc") == 3


def test_cer_counts_only_the_misread_characters(tmp_path):
    """Một chữ đọc sai trong tên Điều: Điều đó bị chấm sai, nhưng CER chỉ tính 1 ký tự."""
    doc = load_contracts(REPO_ROOT / "data" / "contracts")[0]
    path = tmp_path / f"{doc.id}.docx"
    render_docx(doc, path)
    parsed = read_contract(path, x_tax_codes=X_CODES, x_name_pattern=X_NAME)
    clean = score_reading(parsed, doc)
    assert clean.chars > 1000 and clean.char_errors == 0
    assert summarize([clean])["cer"] == 0

    first = parsed.articles[0]
    misread = first.model_copy(update={"title": "#" + first.title[1:]})
    blurred = parsed.model_copy(update={"articles": [misread, *parsed.articles[1:]]})
    score = score_reading(blurred, doc)
    assert score.headings_ok == len(doc.articles) - 1
    assert score.char_errors == 1
    assert 0 < summarize([score])["cer"] < 0.001
