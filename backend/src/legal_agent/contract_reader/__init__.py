"""Đọc hợp đồng upload: file → các bên (ai là X) → Điều → khoản → điểm, phụ lục.

    readers.py     .docx / .pdf có chữ đọc trên máy; PDF scan, ảnh → OCR
    ocr.py         Google Document AI (chỉ cho bản scan — nội dung gửi ra ngoài)
    structure.py   tách cấu trúc từ dòng chữ + bảng
    evaluation.py  chấm bằng hợp đồng thử trong data/contracts/ (đã biết đáp án)

Chưa nhận diện loại điều khoản (taxonomy) — bước sau.
"""

from legal_agent.contract_reader.models import (
    OcrText,
    ParsedAppendix,
    ParsedArticle,
    ParsedClause,
    ParsedContract,
    ParsedParty,
    ParsedPoint,
)
from legal_agent.contract_reader.readers import (
    ContractReadError,
    OcrEngine,
    ScannedDocumentError,
    read_blocks,
    read_contract,
)
from legal_agent.contract_reader.structure import parse_contract

__all__ = [
    "ContractReadError",
    "OcrEngine",
    "OcrText",
    "ParsedAppendix",
    "ParsedArticle",
    "ParsedClause",
    "ParsedContract",
    "ParsedParty",
    "ParsedPoint",
    "ScannedDocumentError",
    "parse_contract",
    "read_blocks",
    "read_contract",
]
