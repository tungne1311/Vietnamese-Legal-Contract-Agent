"""Hợp đồng mẫu chuẩn của X và hợp đồng thử có nhãn đáp án (data/contracts/).

    models.py      cấu trúc một hợp đồng YAML: các bên, các Điều, phụ lục, nhãn
    loader.py      đọc data/contracts/templates/ và data/contracts/test/
    validation.py  kiểm tra chéo với taxonomy + checklist, thống kê độ phủ
    render.py      sinh file .docx giống hợp đồng thật

Quy ước soạn và chấm điểm: docs/contracts.md.
"""

from legal_agent.contracts.loader import ContractFileError, load_contract, load_contracts
from legal_agent.contracts.models import ContractArticle, ContractDoc, ExpectedFinding
from legal_agent.contracts.render import render_docx
from legal_agent.contracts.validation import Coverage, applies, validate_contracts

__all__ = [
    "ContractArticle",
    "ContractDoc",
    "ContractFileError",
    "Coverage",
    "ExpectedFinding",
    "applies",
    "load_contract",
    "load_contracts",
    "render_docx",
    "validate_contracts",
]
