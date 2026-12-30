"""Tạo bản "scan" giả từ PDF của hợp đồng thử để chấm phần OCR.

Mặc định: mỗi trang → ảnh xám 150 DPI, xoay lệch ngẫu nhiên tới 0,8° (giấy đặt lệch trên máy
quét) → PDF chỉ có ảnh, không còn lớp chữ. Đầu vào: data/processed/contracts/pdf/
(scripts/docx_to_pdf.ps1), ra scan/.

--mo (việc 7.3): bản scan MỜ, ra scan_mo/ — ảnh 110 DPI, nét chữ nhòe, mực nhạt, nền sáng không
đều (như bản photo nhiều đời), nhiễu hạt và chấm bẩn, lệch tới 1,5°, lưu JPEG chất lượng thấp như
máy scan văn phòng (cần Pillow, nhóm `dev`). Người vẫn đọc được, nhưng khó hơn hẳn cho OCR.
--long: hợp đồng thử dài (data/processed/contracts/long/pdf/ → long/scan/, long/scan_mo/).

    python scripts/make_scans.py
    python scripts/make_scans.py --mo
    python scripts/make_scans.py --long [--mo]
"""

import argparse
import io
import random
import sys

import numpy as np
import pypdfium2 as pdfium
from scipy.ndimage import gaussian_filter

from legal_agent.config import get_settings

DPI = 150
MAX_SKEW_DEGREES = 0.8

BLURRY_DPI = 110
BLURRY_SKEW_DEGREES = 1.5
BLUR_SIGMA = 0.85  # điểm ảnh, ở 110 DPI
INK = 0.72  # mực còn 72% độ đậm
NOISE_SIGMA = 14
SPECKLES_PER_PAGE = 900
JPEG_QUALITY = 45


def _blurry(page: pdfium.PdfPage, rng: np.random.Generator) -> io.BytesIO:
    """Một trang thành ảnh JPEG xám mờ (xem docstring của module)."""
    from PIL import Image

    gray = page.render(scale=BLURRY_DPI / 72, grayscale=True).to_numpy().astype(np.float32)
    if gray.ndim == 3:
        gray = gray[..., 0]
    height, width = gray.shape
    gray = gaussian_filter(gray, BLUR_SIGMA)
    gray = 255 - (255 - gray) * INK
    # nền sáng không đều: tối dần về một góc, như bản photo đặt lệch đèn
    yy, xx = np.mgrid[0:height, 0:width]
    corner = rng.integers(0, 4)
    fx = xx / width if corner % 2 == 0 else 1 - xx / width
    fy = yy / height if corner < 2 else 1 - yy / height
    gray *= 1 - 0.14 * (fx + fy) / 2
    gray += rng.normal(0, NOISE_SIGMA, gray.shape)
    ys = rng.integers(0, height, SPECKLES_PER_PAGE)
    xs = rng.integers(0, width, SPECKLES_PER_PAGE)
    gray[ys, xs] = rng.uniform(40, 140, SPECKLES_PER_PAGE)
    jpeg = io.BytesIO()
    Image.fromarray(np.clip(gray, 0, 255).astype(np.uint8), mode="L").save(
        jpeg, format="JPEG", quality=JPEG_QUALITY
    )
    jpeg.seek(0)
    return jpeg


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--mo", action="store_true", help="bản scan mờ → scan_mo/")
    parser.add_argument("--long", action="store_true", help="hợp đồng thử dài (long/)")
    args = parser.parse_args()

    root = get_settings().processed_dir / "contracts"
    if args.long:
        root = root / "long"
    out = root / ("scan_mo" if args.mo else "scan")
    out.mkdir(parents=True, exist_ok=True)
    random.seed(7)  # lần nào chạy cũng ra cùng bộ scan
    noise = np.random.default_rng(7303)
    max_skew = BLURRY_SKEW_DEGREES if args.mo else MAX_SKEW_DEGREES
    pages = 0
    sources = sorted((root / "pdf").glob("*.pdf"))
    for path in sources:
        source = pdfium.PdfDocument(path)
        scan = pdfium.PdfDocument.new()
        for i in range(len(source)):
            width, height = source[i].get_size()
            image = pdfium.PdfImage.new(scan)
            if args.mo:
                image.load_jpeg(_blurry(source[i], noise), inline=True)
            else:
                image.set_bitmap(source[i].render(scale=DPI / 72, grayscale=True))
            angle = random.uniform(-max_skew, max_skew)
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
