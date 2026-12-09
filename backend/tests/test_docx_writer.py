"""File .docx của bản đã duyệt (việc 4.3) — docx_writer.py.

Đọc lại file sinh ra phải cho đúng cấu trúc đã ghi: tải file này lên lại (vd so sánh phiên bản ở
Sprint 5) không làm lệch số Điều, khoản hay thông tin các bên.
"""

import io

import docx

from legal_agent.config import REPO_ROOT
from legal_agent.contract_reader import ParsedContract, read_contract
from legal_agent.contracts import load_contracts, render_docx
from legal_agent.docx_writer import contract_docx


def _content(contract: ParsedContract) -> dict:
    return contract.model_dump(exclude={"source", "source_format", "warnings"})


def test_every_test_contract_reads_back_the_same(tmp_path) -> None:
    contracts = load_contracts(REPO_ROOT / "data" / "contracts")
    assert len(contracts) >= 30
    for doc in contracts:
        render_docx(doc, original := tmp_path / f"{doc.id}.docx")
        parsed = read_contract(original)
        written = tmp_path / f"{doc.id}-ban-moi.docx"
        written.write_bytes(contract_docx(parsed))
        assert _content(read_contract(written)) == _content(parsed), doc.id


def test_file_has_no_tool_metadata() -> None:
    parsed = ParsedContract(source="hd.docx", source_format="docx", title="HỢP ĐỒNG MUA BÁN")
    document = docx.Document(io.BytesIO(contract_docx(parsed)))
    assert document.core_properties.author == ""
    assert document.core_properties.title == "HỢP ĐỒNG MUA BÁN"
