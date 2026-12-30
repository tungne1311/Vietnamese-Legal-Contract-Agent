"""OCR bằng Google Document AI — chỉ dùng cho PDF scan và ảnh chụp hợp đồng.

LƯU Ý BẢO MẬT: nội dung file được GỬI lên Google Cloud để nhận dạng. Đây là lựa chọn TẠM THỜI
của dự án; .docx và PDF có sẵn chữ luôn được đọc trên máy, không gọi OCR.

Cần một processor loại "Document OCR" và quyền gọi API (file khóa service account hoặc
`gcloud auth application-default login`) — hướng dẫn: docs/contract-reader.md.
"""

import hashlib
import io
import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pypdfium2 as pdfium

from legal_agent.contract_reader.models import OcrText

if TYPE_CHECKING:
    from legal_agent.config import Settings

# Giới hạn số trang của một lần gọi trực tuyến (online processing) với Document OCR
MAX_PAGES_PER_REQUEST = 15
# Đổi khi đổi cách lấy chữ từ kết quả OCR → bộ đệm cũ tự bị bỏ qua
_CACHE_VERSION = "lines-v1"
MIME_TYPES = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}


class OcrError(Exception):
    """Gọi Document AI thất bại (sai cấu hình, hết hạn mức, mất mạng...)."""


class DocumentAiOcr:
    def __init__(
        self,
        project_id: str,
        location: str,
        processor_id: str,
        *,
        credentials_file: Path | None = None,
        client: Any = None,  # truyền client giả khi test
        # Lưu đệm kết quả OCR theo nội dung file — CHỈ bật cho bộ hợp đồng thử (chấm điểm lại
        # nhiều lần không phải trả tiền lại). Hợp đồng thật: để None, không lưu nội dung ra đĩa.
        cache_dir: Path | None = None,
    ) -> None:
        # thư viện Google nặng → chỉ import khi thật sự dùng OCR
        from google.api_core.client_options import ClientOptions
        from google.cloud import documentai

        self._documentai = documentai
        if client is None:
            options = ClientOptions(api_endpoint=f"{location}-documentai.googleapis.com")
            service = documentai.DocumentProcessorServiceClient
            client = (
                service.from_service_account_file(str(credentials_file), client_options=options)
                if credentials_file
                else service(client_options=options)
            )
        self._client = client
        self._processor = f"projects/{project_id}/locations/{location}/processors/{processor_id}"
        self._cache_dir = cache_dir

    def read(self, path: Path) -> OcrText:
        """Các dòng chữ theo thứ tự đọc (dòng vật lý — việc gộp thành đoạn để readers.py làm),
        kèm độ tin cậy của từng dòng."""
        mime_type = MIME_TYPES.get(path.suffix.lower())
        if mime_type is None:
            raise OcrError(f"{path.name}: Document AI không nhận định dạng {path.suffix}")
        content = path.read_bytes()
        cached = self._cache_path(content)
        if cached and cached.exists():
            data = json.loads(cached.read_text(encoding="utf-8"))
            # bộ đệm cũ (trước việc 7.3) chỉ có danh sách dòng, không có độ tin cậy
            return OcrText(data) if isinstance(data, list) else OcrText(**data)
        text = self._recognise(path, content, mime_type)
        if cached:
            cached.parent.mkdir(parents=True, exist_ok=True)
            data = {"lines": text.lines, "confidences": text.confidences}
            cached.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return text

    def _cache_path(self, content: bytes) -> Path | None:
        if self._cache_dir is None:
            return None
        key = hashlib.sha256(content + f"{self._processor}|{_CACHE_VERSION}".encode()).hexdigest()
        return self._cache_dir / f"{key[:32]}.json"

    def _recognise(self, path: Path, content: bytes, mime_type: str) -> OcrText:
        parts = (
            split_pdf(content, MAX_PAGES_PER_REQUEST)
            if mime_type == "application/pdf"
            else [content]
        )
        documentai = self._documentai
        options = documentai.ProcessOptions(
            ocr_config=documentai.OcrConfig(hints=documentai.OcrConfig.Hints(language_hints=["vi"]))
        )
        lines: list[str] = []
        confidences: list[float] = []
        for part in parts:
            request = documentai.ProcessRequest(
                name=self._processor,
                raw_document=documentai.RawDocument(content=part, mime_type=mime_type),
                process_options=options,
            )
            try:
                result = self._client.process_document(request=request)
            except Exception as exc:  # lỗi mạng / quyền / hạn mức có nhiều kiểu
                raise OcrError(f"{path.name}: Document AI báo lỗi: {exc}") from exc
            text = document_text(result.document)
            lines += text.lines
            confidences += text.confidences or []
        return OcrText(lines, confidences)


def document_lines(document: Any) -> list[str]:
    return document_text(document).lines


def document_text(document: Any) -> OcrText:
    """Các dòng chữ theo thứ tự đọc, lấy từ kết quả Document AI (`documentai.Document`), kèm độ
    tin cậy Document AI chấm cho từng dòng.

    Dùng DÒNG thay vì "đoạn" của Document AI: đoạn được gom theo bố cục trang nên hay gộp nhầm
    ("…như sau: Điều 1. Thiết bị…", "đ) … e) …") hoặc cắt đôi một dòng thông tin. Mỗi dòng trỏ
    vào toàn văn `document.text` bằng các khoảng [start_index, end_index).
    """
    text = document.text
    lines, confidences = [], []
    for page in document.pages:
        for item in page.lines or page.paragraphs:
            segments = item.layout.text_anchor.text_segments
            chunk = "".join(text[int(s.start_index) : int(s.end_index)] for s in segments)
            if chunk := " ".join(chunk.split()):
                lines.append(chunk)
                confidences.append(round(float(item.layout.confidence), 3))
    return OcrText(lines, confidences)


def split_pdf(content: bytes, max_pages: int) -> list[bytes]:
    """Cắt PDF thành các phần tối đa `max_pages` trang (giới hạn của một lần gọi OCR)."""
    source = pdfium.PdfDocument(content)
    try:
        total = len(source)
        if total <= max_pages:
            return [content]
        parts = []
        for start in range(0, total, max_pages):
            part = pdfium.PdfDocument.new()
            part.import_pages(source, pages=list(range(start, min(start + max_pages, total))))
            buffer = io.BytesIO()
            part.save(buffer)
            part.close()
            parts.append(buffer.getvalue())
        return parts
    finally:
        source.close()


def ocr_from_settings(settings: "Settings", cache_dir: Path | None = None) -> DocumentAiOcr | None:
    """Document AI nếu đã cấu hình LCA_DOCAI_*; None = tắt OCR (bản scan không đọc được).

    cache_dir: chỉ truyền khi chấm bộ hợp đồng thử — hợp đồng thật không lưu kết quả OCR ra đĩa.
    """
    if not (settings.docai_project_id and settings.docai_processor_id):
        return None
    return DocumentAiOcr(
        settings.docai_project_id,
        settings.docai_location,
        settings.docai_processor_id,
        credentials_file=settings.docai_credentials_file,
        cache_dir=cache_dir,
    )
