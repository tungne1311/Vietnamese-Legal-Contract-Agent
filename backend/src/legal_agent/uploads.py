"""Kiểm tra file upload và đọc thành cấu trúc (việc 2.3) — docs/upload.md.

Không phụ thuộc FastAPI. Không tin đuôi file hay content-type trình duyệt gửi: kiểm tra nội dung
(PDF bắt đầu bằng `%PDF-`, .docx là file zip có `word/document.xml`).
"""

import io
import re
import tempfile
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pypdfium2 as pdfium

from legal_agent.config import Settings
from legal_agent.contract_reader import OcrEngine, ParsedContract, parse_contract, read_blocks
from legal_agent.db.models import DOCX_MIME, PDF_MIME

MAX_UPLOAD_MB = 20
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
# .docx thật giải nén ra vài MB; lớn hơn nhiều là file bất thường ("zip bomb")
MAX_DOCX_UNCOMPRESSED_BYTES = 200 * 1024 * 1024
MAX_FILE_NAME_LENGTH = 200
# Ký tự không dùng được trong tên file trên Windows (người dùng sẽ tải file về với tên này)
_FORBIDDEN_IN_NAME = str.maketrans({ch: "_" for ch in '<>:"/\\|?*'})
_NUMBER_PREFIX_RE = re.compile(r"^\s*s[ốo]\s*:?\s*", re.IGNORECASE)

Reason = Literal["dinh_dang", "qua_lon", "rong", "hong"]


class UploadRejected(Exception):
    """File không nhận: sai định dạng, quá lớn, rỗng, hỏng."""

    def __init__(self, message: str, reason: Reason) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class UploadKind:
    extension: Literal["docx", "pdf"]
    mime_type: str


DOCX = UploadKind("docx", DOCX_MIME)
PDF = UploadKind("pdf", PDF_MIME)


def kind_of(mime_type: str) -> UploadKind:
    return DOCX if mime_type == DOCX_MIME else PDF


def clean_file_name(raw: str | None) -> str:
    """Tên file để hiển thị: bỏ phần đường dẫn, ký tự điều khiển, ký tự cấm; tối đa 200 ký tự.

    Tên này KHÔNG bao giờ dùng làm đường dẫn lưu file (xem storage.new_contract_key).
    """
    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = unicodedata.normalize("NFC", name).translate(_FORBIDDEN_IN_NAME)
    name = "".join(ch for ch in name if unicodedata.category(ch)[0] != "C").strip()
    if len(name) > MAX_FILE_NAME_LENGTH:
        suffix = Path(name).suffix[:10]
        name = name[: MAX_FILE_NAME_LENGTH - len(suffix)] + suffix
    return name or "hop-dong"


def check_upload(file_name: str, data: bytes) -> UploadKind:
    if not data:
        raise UploadRejected("File rỗng", "rong")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(f"File lớn hơn {MAX_UPLOAD_MB} MB", "qua_lon")
    suffix = Path(file_name).suffix.lower()
    if suffix == ".doc":
        raise UploadRejected("Định dạng .doc cũ: mở bằng Word và lưu lại thành .docx", "dinh_dang")
    if suffix == ".pdf":
        if not data.startswith(b"%PDF-"):
            raise UploadRejected("File có đuôi .pdf nhưng nội dung không phải PDF", "dinh_dang")
        return PDF
    if suffix == ".docx":
        _check_docx(data)
        return DOCX
    raise UploadRejected("Chỉ nhận file .docx hoặc .pdf", "dinh_dang")


def _check_docx(data: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except zipfile.BadZipFile:
        raise UploadRejected(
            "File có đuôi .docx nhưng nội dung không phải .docx", "dinh_dang"
        ) from None
    if "word/document.xml" not in {entry.filename for entry in entries}:
        raise UploadRejected("File có đuôi .docx nhưng nội dung không phải .docx", "dinh_dang")
    if sum(entry.file_size for entry in entries) > MAX_DOCX_UNCOMPRESSED_BYTES:
        raise UploadRejected("File .docx bất thường (giải nén ra quá lớn)", "hong")


def pdf_page_count(data: bytes) -> int:
    pdf = pdfium.PdfDocument(data)
    try:
        return len(pdf)
    finally:
        pdf.close()


def parse_upload(
    data: bytes,
    kind: UploadKind,
    display_name: str,
    settings: Settings,
    *,
    ocr: OcrEngine | None = None,
) -> ParsedContract:
    """Đọc file thành các bên → Điều → khoản.

    Bản scan mà không truyền `ocr` → ScannedDocumentError (KHÔNG gửi gì ra ngoài). Có `ocr` thì nội
    dung file được gửi tới Google Document AI — chỉ gọi sau khi người dùng đã đồng ý.
    """
    with tempfile.TemporaryDirectory(prefix="lca-upload-") as tmp:
        # Tên file tạm cố định: tên người dùng gửi lên không bao giờ thành đường dẫn
        path = Path(tmp) / f"upload.{kind.extension}"
        path.write_bytes(data)
        blocks, source_format = read_blocks(path, ocr=ocr)
    return parse_contract(
        blocks,
        source=display_name,
        source_format=source_format,
        x_tax_codes=settings.x_tax_codes,
        x_name_pattern=settings.x_name_pattern,
    )


def contract_title(given: str | None, parsed: ParsedContract | None, display_name: str) -> str:
    """Tên hợp đồng: người dùng nhập → tiêu đề đọc được (kèm số hợp đồng) → tên file."""
    if given and given.strip():
        title = given.strip()
    elif parsed is not None and parsed.title:
        # số hợp đồng đọc được thường kèm sẵn chữ "Số:" ("Số: 01/2026/HĐMB")
        number = _NUMBER_PREFIX_RE.sub("", parsed.number or "").strip()
        title = f"{parsed.title} số {number}" if number else parsed.title
    else:
        title = Path(display_name).stem or display_name
    return " ".join(title.split())[:300]
