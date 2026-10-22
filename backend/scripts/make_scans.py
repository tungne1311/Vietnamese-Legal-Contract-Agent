"""Tạo bản "scan" giả từ PDF của hợp đồng thử để chấm phần OCR.

Mỗi trang → ảnh xám 150 DPI, xoay lệch ngẫu nhiên tới 0,8° (giấy đặt lệch trên máy quét) →
PDF chỉ có ảnh, không còn lớp chữ. Đầu vào: data/processed/contracts/pdf/ (scripts/docx_to_pdf.ps1).

    python scripts/make_scans.py
"""

import random
import sys

import pypdfium2 as pdfium

from legal_agent.config import get_settings

DPI = 150
MAX_SKEW_DEGREES = 0.8


def main() -> None:
    root = get_settings().processed_dir / "contracts"
    out = root / "scan"
    out.mkdir(parents=True, exist_ok=True)
    random.seed(7)  # lần nào chạy cũng ra cùng bộ scan
    pages = 0
    sources = sorted((root / "pdf").glob("*.pdf"))
    for path in sources:
        source = pdfium.PdfDocument(path)
        scan = pdfium.PdfDocument.new()
        for i in range(len(source)):
            width, height = source[i].get_size()
            image = pdfium.PdfImage.new(scan)
            image.set_bitmap(source[i].render(scale=DPI / 72, grayscale=True))
            angle = random.uniform(-MAX_SKEW_DEGREES, MAX_SKEW_DEGREES)
            image.set_matrix(
                pdfium.PdfMatrix()
                .scale(width, height)
                .translate(-width / 2, -height / 2)
                .rotate(angle)
                .translate(width / 2, height / 2)
            )
            page = scan.new_page(width, height)
            page.insert_obj(image)
            page.gen_content()
            pages += 1
        scan.save(out / path.name)
        source.close()
        scan.close()
    sys.stdout.reconfigure(encoding="utf-8")
    print(f"{len(sources)} bản scan, {pages} trang → {out}")


if __name__ == "__main__":
    main()
