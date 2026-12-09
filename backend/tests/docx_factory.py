"""Tạo file .docx nhỏ cho test (không cần file thật trên mạng)."""

import io
from pathlib import Path

import docx


def docx_bytes(paragraphs: list[str]) -> bytes:
    document = docx.Document()
    for text in paragraphs:
        document.add_paragraph(text)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def write_docx(path: Path, paragraphs: list[str]) -> Path:
    path.write_bytes(docx_bytes(paragraphs))
    return path


def with_paragraph_after(data: bytes, near: str, text: str) -> bytes:
    """Bản sao của file .docx, thêm một đoạn ngay sau đoạn đầu tiên chứa `near` (cùng kiểu đoạn).

    Dùng để giả câu "cài lệnh cho AI" mà bên soạn hợp đồng chèn vào (việc 4.6)."""
    document = docx.Document(io.BytesIO(data))
    paragraphs = document.paragraphs
    i = next(n for n, p in enumerate(paragraphs) if near in p.text)
    paragraphs[i + 1].insert_paragraph_before(text, style=paragraphs[i].style)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# Một luật giả, đăng 2 kỳ Công báo: kỳ 2 lặp lại tên luật và tên Chương đang dở.
ISSUE_1 = [
    "LUẬT",
    "THƯƠNG MẠI",
    "Căn cứ Hiến pháp nước Cộng hòa xã hội chủ nghĩa Việt Nam;",
    "Chương I",
    "NHỮNG QUY ĐỊNH CHUNG",
    "Điều 1. Phạm vi điều chỉnh",
    "Luật này quy định về hoạt động thương mại.",
    "Điều 2. Đối tượng áp dụng",
    "1. Thương nhân hoạt động thương mại.",
    "2. Tổ chức, cá nhân khác hoạt động có liên quan đến thương mại.",
]
ISSUE_2 = [
    "QUỐC HỘI",
    "Luật số 36/2005/QH11 ngày 14 tháng 6 năm 2005 Luật Thương mại",
    "Chương I",
    "NHỮNG QUY ĐỊNH CHUNG",
    "Điều 3. Giải thích từ ngữ",
    "Trong Luật này, các từ ngữ dưới đây được hiểu như sau:",
    "1. Hàng hóa bao gồm:",
    "a) Tất cả các loại động sản;",
    "b) Những vật gắn liền với đất đai.",
    "Luật này đã được Quốc hội nước Cộng hòa xã hội chủ nghĩa Việt Nam khóa XI thông qua.",
    "CHỦ TỊCH QUỐC HỘI",
]
