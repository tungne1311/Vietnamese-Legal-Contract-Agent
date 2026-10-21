"""Tầng xử lý văn bản: file .docx/.pdf → văn bản luật có cấu trúc. Không truy cập mạng.

readers.py    đọc file → dòng chữ (PDF kèm cỡ chữ)
layout.py     gỡ bố cục Công báo: đầu trang, chú thích, nối dòng
patterns.py   ngữ pháp trình bày văn bản luật (Điều/Khoản/Điểm, chú thích)
structure.py  tách Phần → Chương → Mục → Tiểu mục → Điều → Khoản → Điểm
document.py   ghép nhiều kỳ Công báo + kiểm tra chất lượng
"""

from legal_agent.legal_corpus.parsing.document import ParsedLegalText, parse_legal_files
from legal_agent.legal_corpus.parsing.readers import ScannedPdfError

__all__ = ["ParsedLegalText", "ScannedPdfError", "parse_legal_files"]
