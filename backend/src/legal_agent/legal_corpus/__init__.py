"""Xây kho văn bản luật: vbpl.vn (hiệu lực) + Công báo (toàn văn) → JSON có cấu trúc.

Các tầng (tầng trên chỉ dùng tầng dưới):

    pipeline.py   điều phối + báo cáo
    sources/      hiểu từng website: vbpl.py, congbao.py
    parsing/      file .docx/.pdf → Điều/Khoản/Điểm (không truy cập mạng)
    fetch/        HTTP client lịch sự + robots.txt (không biết gì về website cụ thể)
    models.py, text.py   kiểu dữ liệu và tiện ích chữ dùng chung
"""

from legal_agent.legal_corpus.fetch import PoliteClient
from legal_agent.legal_corpus.models import Article, Clause, CrawlResult, LegalDocument, Point
from legal_agent.legal_corpus.pipeline import CorpusPipeline

__all__ = [
    "Article",
    "Clause",
    "CorpusPipeline",
    "CrawlResult",
    "LegalDocument",
    "PoliteClient",
    "Point",
]
