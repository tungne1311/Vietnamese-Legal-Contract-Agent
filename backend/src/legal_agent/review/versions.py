"""Phiên bản đã duyệt (việc 4.3) — docs/approvals.md.

Khi trưởng phòng duyệt, CÙNG giao dịch với việc duyệt: lấy quyết định hiện hành của từng đề xuất
trong lần rà soát được trình, áp dụng các đề xuất đã chấp nhận (review/apply.py) thành phiên bản mới
(`origin = ap_dung`, trỏ về bản được rà soát), ghi file .docx vào kho file. Không phụ thuộc FastAPI.
"""

import hashlib
import logging
from collections.abc import Mapping

from sqlalchemy import func
from sqlmodel import Session, col, select

from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import DOCX_MIME, AuditLog, ContractVersion, Decision, ReviewRun
from legal_agent.db.models import Finding as FindingRow
from legal_agent.docx_writer import contract_docx
from legal_agent.review.apply import Change, apply_changes
from legal_agent.review.decisions import latest_decisions
from legal_agent.storage import Storage, StorageError, new_contract_key

logger = logging.getLogger(__name__)


def change_for(row: FindingRow, decision: Decision | None, title: str | None) -> Change | None:
    """Thay đổi mà quyết định hiện hành của một đề xuất yêu cầu; None: không có Chấp nhận (từ chối,
    chưa quyết định) — không đụng tới văn bản."""
    if decision is None or decision.action == "tu_choi":
        return None
    assert row.id is not None
    text = decision.edited_text if decision.action == "sua_chap_nhan" else row.proposal_after
    # Như màn rà soát: rủi ro "thiếu" và đề xuất chèn là điều khoản chèn thêm (việc 3.5)
    insertion = row.method == "missing" or row.proposal_kind == "chen"
    return Change(
        finding_id=row.id,
        item=row.item,
        position=row.position,
        kind="chen" if insertion else "thay",
        article=None if insertion else row.article,
        # "Sửa" một đề xuất không có đoạn sửa: luật sư sửa từ đoạn trích (giao diện: draftText)
        target=None if insertion else (row.proposal_before or row.quote),
        text=text,
        title=title if insertion else None,
    )


def applied_file_name(file_name: str, version_no: int) -> str:
    stem = file_name.rsplit(".", 1)[0] if "." in file_name else file_name
    return f"{stem} (đã duyệt, phiên bản {version_no}).docx"


def create_approved_version(
    session: Session,
    *,
    version: ContractVersion,
    user_id: int,
    storage: Storage,
    titles: Mapping[str, str],
) -> ContractVersion:
    """Sinh phiên bản mới từ `version` (bản vừa được duyệt) và lần rà soát xong gần nhất của nó.

    Chưa commit — gọi trong giao dịch duyệt, hợp đồng đang bị khóa. File .docx đã được ghi vào kho;
    giao dịch lỗi thì người gọi xóa file (`storage_key` của bản trả về). `titles`: mã item → tên
    loại điều khoản, làm tên Điều cho điều khoản chèn không tự có tiêu đề.
    """
    assert version.id is not None and version.parsed is not None
    run_id = session.exec(
        select(ReviewRun.id)
        .where(ReviewRun.version_id == version.id, ReviewRun.status == "xong")
        .order_by(col(ReviewRun.id).desc())
        .limit(1)
    ).first()
    rows = (
        session.exec(
            select(FindingRow).where(FindingRow.run_id == run_id).order_by(col(FindingRow.position))
        ).all()
        if run_id is not None
        else []
    )
    current = latest_decisions(session, [row.id for row in rows if row.id is not None])
    changes = [
        change
        for row in rows
        if (change := change_for(row, current.get(row.id or 0), titles.get(row.item)))
    ]
    applied, results = apply_changes(ParsedContract.model_validate(version.parsed), changes)

    version_no = (
        session.exec(
            select(func.max(ContractVersion.version_no)).where(
                ContractVersion.contract_id == version.contract_id
            )
        ).one()
        or 0
    ) + 1
    file_name = applied_file_name(version.file_name, version_no)
    applied = applied.model_copy(update={"source": file_name, "source_format": "docx"})
    data = contract_docx(applied)
    key = new_contract_key("docx")
    storage.save(key, data, DOCX_MIME)
    try:
        created = ContractVersion(
            contract_id=version.contract_id,
            version_no=version_no,
            parent_version_id=version.id,
            origin="ap_dung",
            file_name=file_name,
            mime_type=DOCX_MIME,
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            storage_key=key,
            read_status="da_doc",
            source_format="docx",
            parsed=applied.model_dump(mode="json"),
            applied_changes=[result.model_dump(mode="json") for result in results],
            uploaded_by=user_id,
        )
        session.add(created)
        session.flush()
        # Nhật ký: mã, số và số lượng — không ghi tên file hay nội dung hợp đồng
        session.add(
            AuditLog(
                actor_id=user_id,
                action="ap_dung",
                entity_type="contract",
                entity_id=version.contract_id,
                details={
                    "version_no": version_no,
                    "from_version_no": version.version_no,
                    "run_id": run_id,
                    "da_ap_dung": sum(result.applied for result in results),
                    "chua_ap_dung": sum(not result.applied for result in results),
                },
            )
        )
        session.flush()
    except BaseException:
        delete_quietly(storage, key)
        raise
    return created


def delete_quietly(storage: Storage, key: str) -> None:
    """Xóa file mồ côi khi giao dịch lỗi; không xóa được thì chỉ ghi log."""
    try:
        storage.delete(key)
    except StorageError:
        logger.error("Không xóa được file mồ côi %s", key)
