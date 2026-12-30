"""Hợp đồng: upload, xem, đồng ý gửi bản scan đi OCR (việc 2.3) — docs/upload.md.

Quyền theo dữ liệu: chuyên viên chỉ thấy hợp đồng mình tạo, trưởng phòng thấy tất cả. Hợp đồng của
người khác trả 404 — không để lộ là hợp đồng đó có tồn tại.

Không ghi nội dung hợp đồng (kể cả tên file, thường chứa tên đối tác) vào log hay audit_log.
"""

import hashlib
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel
from sqlalchemy import and_, or_, update
from sqlalchemy.orm import defer
from sqlmodel import Session, col, select

from legal_agent import deletion, uploads
from legal_agent.api.approval_summary import ApprovalOut, latest_approvals
from legal_agent.api.deps import (
    CurrentUser,
    CurrentUserDep,
    DbDep,
    ManagerDep,
    OcrDep,
    SettingsDep,
    StorageDep,
    limit,
)
from legal_agent.api.review_summary import ReviewSummary, expire_stale, latest_reviews
from legal_agent.auth import user_names
from legal_agent.config import Settings
from legal_agent.contract_reader import ParsedContract, ScannedDocumentError
from legal_agent.contract_reader.ocr import OcrError
from legal_agent.db.models import (
    AuditLog,
    Contract,
    ContractStatus,
    ContractVersion,
    MimeType,
    ReadStatus,
    SourceFormat,
    VersionOrigin,
)
from legal_agent.drafting.service import DraftInfo
from legal_agent.review import runs
from legal_agent.review.apply import ChangeResult
from legal_agent.review.versions import delete_quietly
from legal_agent.storage import Storage, StorageError, new_contract_key

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/contracts", tags=["hợp đồng"])

# Giới hạn cả request upload = file + phần đầu/cuối của multipart
UPLOAD_BODY_LIMIT = uploads.MAX_UPLOAD_BYTES + 64 * 1024
REJECTED_STATUS = {
    "dinh_dang": status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
    "qua_lon": status.HTTP_413_CONTENT_TOO_LARGE,
    "rong": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "hong": status.HTTP_422_UNPROCESSABLE_CONTENT,
}
# OCR "đang đọc" lâu hơn thế này (máy chủ tắt giữa chừng) thì cho gửi lại
STALE_OCR = timedelta(minutes=15)


class VersionInfo(BaseModel):
    version_no: int
    # upload: người dùng tải lên; ap_dung: sinh khi trưởng phòng duyệt, gồm các thay đổi đã chấp
    # nhận (việc 4.3) — bản này không rà soát; du_thao: soạn từ mẫu của X (việc 6.4)
    origin: VersionOrigin
    file_name: str
    mime_type: MimeType
    size_bytes: int
    # da_doc | can_dong_y_ocr (bản scan, chờ đồng ý) | dang_doc (đang OCR) | loi_doc
    read_status: ReadStatus
    source_format: SourceFormat | None
    read_error: str | None
    # Chỉ có khi read_status = can_dong_y_ocr: dữ liệu nào sẽ được gửi đi đâu
    ocr_notice: str | None
    uploaded_by: int
    ocr_consent_at: datetime | None
    created_at: datetime


class VersionDetail(VersionInfo):
    parsed_title: str | None  # tiêu đề đọc được trong file
    article_count: int | None
    x_party: Literal["A", "B"] | None  # X là Bên nào; None: chưa nhận ra
    warnings: list[str]  # cảnh báo của bộ đọc (thiếu phần các bên…)
    parent_version_no: int | None  # bản ap_dung: sinh từ phiên bản nào
    # Bản ap_dung: từng đề xuất đã chấp nhận có vào văn bản không, ở Điều nào, vì sao không
    applied_changes: list[ChangeResult] | None
    # Việc 5.2: bản trước gần nhất đã rà soát xong — rà soát bản này thì phần không đổi dùng lại
    # kết quả của lần đó; null: không có (bản đầu tiên, bản trước chưa rà soát)
    review_base_version_no: int | None
    # Bản du_thao (việc 6.4): mẫu, thông tin đã điền, ô trống còn lại, kết quả tự rà soát
    draft: DraftInfo | None


class _ContractBase(BaseModel):
    id: int
    title: str
    status: ContractStatus
    created_by: int
    created_at: datetime
    updated_at: datetime


class ContractSummary(_ContractBase):
    owner_name: str  # người tải lên (người phụ trách)
    latest_version: VersionInfo
    # Lần rà soát mới nhất của phiên bản tải lên mới nhất (bản sinh khi duyệt không rà soát);
    # None: chưa rà soát lần nào
    latest_review: ReviewSummary | None
    # Lần trình / duyệt / trả lại gần nhất (ai, lúc nào, ghi chú); None: chưa trình lần nào
    last_approval: ApprovalOut | None
    # Hợp đồng soạn từ mẫu của X (phiên bản 1 là dự thảo, việc 6.4): mã mẫu; None: tải lên
    draft_template: str | None


class ContractDeleted(BaseModel):
    id: int
    versions_deleted: int  # mỗi phiên bản một file (bản tải lên, bản đã duyệt)


class ContractDetail(_ContractBase):
    versions: list[VersionDetail]


# --- Chuyển bản ghi thành dữ liệu trả về ---------------------------------------------


def _ocr_notice(settings: Settings) -> str:
    return (
        "Đây là bản scan (PDF không có lớp chữ). Để đọc được, nội dung file phải được gửi tới "
        f"Google Document AI (máy chủ của Google, vùng '{settings.docai_location}'). Chỉ gửi khi "
        "bạn đồng ý; nếu không, hãy tải lên bản .docx hoặc PDF có chữ."
    )


def _version_info(version: ContractVersion, settings: Settings) -> VersionInfo:
    return VersionInfo(
        version_no=version.version_no,
        origin=version.origin,
        file_name=version.file_name,
        mime_type=version.mime_type,
        size_bytes=version.size_bytes,
        read_status=version.read_status,
        source_format=version.source_format,
        read_error=version.read_error,
        ocr_notice=_ocr_notice(settings) if version.read_status == "can_dong_y_ocr" else None,
        uploaded_by=version.uploaded_by,
        ocr_consent_at=version.ocr_consent_at,
        created_at=version.created_at,
    )


def _version_detail(
    version: ContractVersion,
    settings: Settings,
    numbers: dict[int, int],
    review_base: int | None = None,
) -> VersionDetail:
    parsed = ParsedContract.model_validate(version.parsed) if version.parsed is not None else None
    changes = version.applied_changes
    return VersionDetail(
        **_version_info(version, settings).model_dump(),
        parsed_title=parsed.title if parsed else None,
        article_count=len(parsed.articles) if parsed else None,
        x_party=parsed.x_party if parsed else None,
        warnings=parsed.warnings if parsed else [],
        parent_version_no=numbers.get(version.parent_version_id or 0),
        applied_changes=(
            [ChangeResult.model_validate(change) for change in changes]
            if changes is not None
            else None
        ),
        review_base_version_no=review_base,
        draft=DraftInfo.model_validate(version.draft) if version.draft is not None else None,
    )


def _contract_fields(contract: Contract) -> dict:
    return contract.model_dump(
        include={"id", "title", "status", "created_by", "created_at", "updated_at"}
    )


def contract_detail(db: Session, contract: Contract, settings: Settings) -> ContractDetail:
    versions = db.exec(
        select(ContractVersion)
        .where(ContractVersion.contract_id == contract.id)
        .order_by(col(ContractVersion.version_no))
    ).all()
    numbers = {version.id: version.version_no for version in versions if version.id is not None}
    by_id = {version.id: version for version in versions if version.id is not None}
    reviewed = runs.reviewed_runs(db, list(by_id))
    bases = {
        version.id: base.version_no
        for version in versions
        if (base := runs.base_version(version, by_id, reviewed)) is not None
    }
    return ContractDetail(
        **_contract_fields(contract),
        versions=[
            _version_detail(version, settings, numbers, bases.get(version.id))
            for version in versions
        ],
    )


# --- Quyền theo dữ liệu --------------------------------------------------------------


def can_see(user: CurrentUser, contract: Contract) -> bool:
    return user.role == "truong_phong" or contract.created_by == user.id


def load_contract(db: Session, contract_id: int, user: CurrentUser) -> Contract:
    contract = db.get(Contract, contract_id)
    if contract is None or not can_see(user, contract):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có hợp đồng này")
    return contract


def load_version(db: Session, contract: Contract, version_no: int) -> ContractVersion:
    version = db.exec(
        select(ContractVersion).where(
            ContractVersion.contract_id == contract.id,
            ContractVersion.version_no == version_no,
        )
    ).first()
    if version is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không có phiên bản này")
    return version


def audit(db: Session, user: CurrentUser, action: str, contract_id: int, **details) -> None:
    # Chỉ ghi mã, số, trạng thái — không ghi tên file, tiêu đề hay nội dung hợp đồng
    db.add(
        AuditLog(
            actor_id=user.id,
            action=action,
            entity_type="contract",
            entity_id=contract_id,
            details=details,
        )
    )


# --- Nhận file upload (dùng chung cho hợp đồng mới và phiên bản mới — api/versions.py) ------


@dataclass(frozen=True)
class Received:
    """File upload đã kiểm tra và đọc (chưa lưu)."""

    data: bytes
    display_name: str
    kind: uploads.UploadKind
    parsed: ParsedContract | None  # None: bản scan, chờ đồng ý OCR
    read_status: ReadStatus

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.data).hexdigest()


def receive_upload(file: UploadFile, settings: Settings) -> Received:
    """Kiểm tra file và đọc thành các bên → Điều → khoản. Bản scan không gửi đi đâu cả."""
    data = file.file.read(uploads.MAX_UPLOAD_BYTES + 1)
    display_name = uploads.clean_file_name(file.filename)
    try:
        kind = uploads.check_upload(display_name, data)
    except uploads.UploadRejected as exc:
        raise HTTPException(REJECTED_STATUS[exc.reason], str(exc)) from None
    try:
        parsed = uploads.parse_upload(data, kind, display_name, settings)  # không có OCR
    except ScannedDocumentError:
        return Received(data, display_name, kind, None, "can_dong_y_ocr")
    except Exception as exc:  # file hỏng, có mật khẩu… — chỉ log loại lỗi, không log nội dung
        logger.warning("Không đọc được file upload: %s", type(exc).__name__)
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Không đọc được nội dung file (file hỏng, có mật khẩu, hoặc không phải hợp đồng)",
        ) from None
    return Received(data, display_name, kind, parsed, "da_doc")


def store_upload(storage: Storage, received: Received) -> str:
    """Lưu file gốc dưới tên do máy chủ sinh; trả về `storage_key`."""
    key = new_contract_key(received.kind.extension)
    try:
        storage.save(key, received.data, received.kind.mime_type)
    except StorageError as exc:
        logger.error("Không lưu được file upload: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Không lưu được file, thử lại sau"
        ) from None
    return key


def version_row(
    received: Received,
    *,
    contract_id: int,
    version_no: int,
    storage_key: str,
    user_id: int,
    parent_version_id: int | None = None,
) -> ContractVersion:
    parsed = received.parsed
    return ContractVersion(
        contract_id=contract_id,
        version_no=version_no,
        parent_version_id=parent_version_id,
        file_name=received.display_name,
        mime_type=received.kind.mime_type,
        size_bytes=len(received.data),
        sha256=received.sha256,
        storage_key=storage_key,
        read_status=received.read_status,
        source_format=parsed.source_format if parsed else None,
        parsed=parsed.model_dump(mode="json") if parsed else None,
        uploaded_by=user_id,
    )


def upload_details(received: Received) -> dict[str, Any]:
    """Thông tin file cho nhật ký: định dạng, dung lượng, trạng thái đọc — không có tên file."""
    return {
        "mime_type": received.kind.mime_type,
        "size_bytes": len(received.data),
        "read_status": received.read_status,
    }


# --- Endpoint ------------------------------------------------------------------------


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    max_body_size=UPLOAD_BODY_LIMIT,
    form_limits={"max_files": 1, "max_fields": 1, "max_part_size": 4096},
    dependencies=[Depends(limit("tai_len"))],
)
def upload_contract(
    file: Annotated[UploadFile, File(description=".docx hoặc .pdf, tối đa 20 MB")],
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    title: Annotated[str | None, Form(max_length=300, description="Tên hợp đồng")] = None,
) -> ContractDetail:
    """Tải lên một hợp đồng mới (phiên bản 1) và đọc thành các bên → Điều → khoản.

    `.docx` và PDF có chữ được đọc ngay trên máy chủ. **Bản scan** không được gửi đi đâu cả:
    `read_status = can_dong_y_ocr` kèm `ocr_notice`; người dùng đồng ý thì gọi
    `POST /contracts/{id}/versions/1/ocr`. Bản sửa của cùng hợp đồng:
    `POST /contracts/{id}/versions`.
    """
    received = receive_upload(file, settings)
    key = store_upload(storage, received)
    try:
        assert user.id is not None
        contract = Contract(
            title=uploads.contract_title(title, received.parsed, received.display_name),
            created_by=user.id,
        )
        db.add(contract)
        db.flush()
        assert contract.id is not None
        db.add(
            version_row(
                received, contract_id=contract.id, version_no=1, storage_key=key, user_id=user.id
            )
        )
        audit(db, user, "upload", contract.id, version_no=1, **upload_details(received))
        db.commit()
    except BaseException:
        db.rollback()
        delete_quietly(storage, key)  # không để lại file mồ côi khi ghi cơ sở dữ liệu lỗi
        raise
    db.refresh(contract)
    return contract_detail(db, contract, settings)


@router.get("")
def list_contracts(
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    status_filter: Annotated[ContractStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ContractSummary]:
    """Hợp đồng mới cập nhật trước, kèm lần rà soát gần nhất. Chuyên viên: của mình; trưởng
    phòng: tất cả."""
    query = select(Contract)
    if user.role != "truong_phong":
        query = query.where(Contract.created_by == user.id)
    if status_filter is not None:
        query = query.where(Contract.status == status_filter)
    contracts = db.exec(
        query.order_by(col(Contract.updated_at).desc(), col(Contract.id).desc())
        .offset(offset)
        .limit(limit)
    ).all()
    # Phiên bản mới nhất, và phiên bản mới nhất được rà soát (tải lên / dự thảo — không phải bản
    # sinh khi duyệt) của mỗi hợp đồng; không tải nội dung đã đọc (parsed) cho danh sách
    latest: dict[int, ContractVersion] = {}
    reviewed: dict[int, ContractVersion] = {}
    drafted: dict[int, str] = {}
    for version in db.exec(
        select(ContractVersion)
        .options(defer(ContractVersion.parsed), defer(ContractVersion.applied_changes))  # type: ignore[arg-type]
        .where(col(ContractVersion.contract_id).in_([c.id for c in contracts]))
        .order_by(col(ContractVersion.contract_id), col(ContractVersion.version_no))
    ).all():
        latest[version.contract_id] = version
        if version.origin != "ap_dung":
            reviewed[version.contract_id] = version
        if version.version_no == 1 and version.origin == "du_thao" and version.draft:
            drafted[version.contract_id] = str(version.draft.get("template", ""))
    expire_stale(db)
    reviews = latest_reviews(db, reviewed.values())
    names = user_names(db, {contract.created_by for contract in contracts})
    approvals = latest_approvals(db, [contract.id for contract in contracts if contract.id])
    return [
        ContractSummary(
            **_contract_fields(contract),
            owner_name=names.get(contract.created_by, ""),
            latest_version=_version_info(latest[contract.id], settings),
            latest_review=reviews.get(reviewed[contract.id].id or 0)
            if contract.id in reviewed
            else None,
            last_approval=approvals.get(contract.id),
            draft_template=drafted.get(contract.id),
        )
        for contract in contracts
        if contract.id in latest
    ]


@router.get("/{contract_id}")
def get_contract(
    contract_id: int, user: CurrentUserDep, db: DbDep, settings: SettingsDep
) -> ContractDetail:
    """Thông tin hợp đồng và mọi phiên bản (không gồm toàn văn)."""
    return contract_detail(db, load_contract(db, contract_id, user), settings)


@router.delete("/{contract_id}")
def delete_contract(
    contract_id: int, user: ManagerDep, db: DbDep, storage: StorageDep
) -> ContractDeleted:
    """**Xóa hẳn** hợp đồng theo yêu cầu (việc 4.5) — chỉ trưởng phòng.

    Xóa file của mọi phiên bản trên kho lưu trữ, nội dung đã đọc, kết quả rà soát, quyết định, lượt
    trình / duyệt. Nhật ký giữ lại (không có nội dung hợp đồng) kèm dòng `xoa_hop_dong`. Không
    khôi phục được từ ứng dụng — xem docs/security.md về bản sao lưu.
    """
    contract = load_contract(db, contract_id, user)
    assert user.id is not None
    try:
        deleted = deletion.delete_contract(db, contract, user_id=user.id, storage=storage)
    except deletion.ContractBusy:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Hợp đồng đang được rà soát — chờ xong rồi xóa"
        ) from None
    except StorageError as exc:
        db.rollback()
        logger.error("Không xóa được file khi xóa hợp đồng %s: %s", contract_id, exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Chưa xóa xong: không xóa được file trên kho lưu trữ, dữ liệu vẫn còn. Bấm xóa lại.",
        ) from None
    return ContractDeleted(id=contract_id, versions_deleted=deleted.versions)


@router.get("/{contract_id}/versions/{version_no}/content")
def get_version_content(
    contract_id: int, version_no: int, user: CurrentUserDep, db: DbDep
) -> ParsedContract:
    """Hợp đồng đã đọc thành cấu trúc: các bên, Điều, khoản, điểm, phụ lục, khối ký tên."""
    version = load_version(db, load_contract(db, contract_id, user), version_no)
    if version.parsed is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Phiên bản chưa đọc xong (trạng thái {version.read_status})"
        )
    return ParsedContract.model_validate(version.parsed)


@router.get("/{contract_id}/versions/{version_no}/file")
def download_version_file(
    contract_id: int, version_no: int, user: CurrentUserDep, db: DbDep, storage: StorageDep
) -> Response:
    """Tải file gốc."""
    version = load_version(db, load_contract(db, contract_id, user), version_no)
    try:
        data = storage.load(version.storage_key)
    except StorageError as exc:
        logger.error("Không đọc được file đã lưu: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Không đọc được file, thử lại sau"
        ) from None
    return Response(
        content=data,
        media_type=version.mime_type,
        headers={
            # tên file tiếng Việt: dạng filename* (RFC 6266 / 5987)
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(version.file_name)}",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.post("/{contract_id}/versions/{version_no}/ocr", dependencies=[Depends(limit("ocr"))])
def consent_and_ocr(
    contract_id: int,
    version_no: int,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
    ocr: OcrDep,
) -> VersionDetail:
    """**Đồng ý** gửi bản scan tới Google Document AI để nhận dạng chữ, rồi đọc.

    Gọi endpoint này chính là đồng ý: hệ thống ghi lại ai đồng ý, lúc nào, gửi bao nhiêu trang
    — TRƯỚC khi gửi. Lỗi OCR thì `read_status = loi_doc` và gọi lại được.
    """
    contract = load_contract(db, contract_id, user)
    version = load_version(db, contract, version_no)
    if version.read_status == "da_doc":
        raise HTTPException(status.HTTP_409_CONFLICT, "Phiên bản này đã đọc xong")
    if ocr is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Máy chủ chưa cấu hình Google Document AI"
        )
    try:
        data = storage.load(version.storage_key)
    except StorageError as exc:
        logger.error("Không đọc được file đã lưu: %s", exc)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Không đọc được file, thử lại sau"
        ) from None
    pages = uploads.pdf_page_count(data)
    if pages > settings.ocr_max_pages:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Bản scan dài {pages} trang, vượt giới hạn {settings.ocr_max_pages} trang",
        )

    # Nhận việc bằng một câu UPDATE có điều kiện: hai lần bấm cùng lúc chỉ một lần được gửi đi
    now = datetime.now(UTC)
    claimed = db.exec(
        update(ContractVersion)
        .where(
            col(ContractVersion.id) == version.id,
            or_(
                col(ContractVersion.read_status) == "can_dong_y_ocr",
                and_(
                    col(ContractVersion.read_status) == "loi_doc",
                    col(ContractVersion.ocr_consent_at).is_not(None),
                ),
                and_(
                    col(ContractVersion.read_status) == "dang_doc",
                    col(ContractVersion.ocr_consent_at) < now - STALE_OCR,
                ),
            ),
        )
        .values(read_status="dang_doc", read_error=None, ocr_consent_by=user.id, ocr_consent_at=now)
        .returning(col(ContractVersion.id))
    ).scalar_one_or_none()
    if claimed is None:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Bản scan đang được đọc hoặc không cần OCR")
    assert contract.id is not None
    audit(
        db,
        user,
        "dong_y_ocr",
        contract.id,
        version_no=version_no,
        so_trang=pages,
        gui_toi=f"Google Document AI ({settings.docai_location})",
    )
    db.commit()  # ghi nhận đồng ý trước khi nội dung rời hệ thống

    try:
        parsed = uploads.parse_upload(
            data, uploads.kind_of(version.mime_type), version.file_name, settings, ocr=ocr
        )
    except Exception as exc:
        # OcrError chỉ chứa lỗi của Google (quyền, hạn mức…); lỗi khác chỉ log loại lỗi
        logger.warning(
            "OCR lỗi (hợp đồng %s, phiên bản %s): %s",
            contract.id,
            version_no,
            exc if isinstance(exc, OcrError) else type(exc).__name__,
        )
        version.read_status = "loi_doc"
        version.read_error = "Google Document AI không đọc được bản scan — thử lại sau"
        db.add(version)
        audit(db, user, "loi_ocr", contract.id, version_no=version_no)
        db.commit()
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Google Document AI không đọc được bản scan, thử lại sau"
        ) from None

    version.parsed = parsed.model_dump(mode="json")
    version.source_format = parsed.source_format
    version.read_status = "da_doc"
    # Lúc tải lên, bản scan chưa đọc được nên hợp đồng mang tên file; đọc xong thì lấy tên ghi
    # trong hợp đồng — trừ khi người dùng đã tự đặt tên (việc 7.3)
    if version_no == 1 and contract.title == uploads.contract_title(None, None, version.file_name):
        contract.title = uploads.contract_title(None, parsed, version.file_name)
    contract.updated_at = datetime.now(UTC)
    db.add_all([version, contract])
    audit(db, user, "doc_ocr", contract.id, version_no=version_no, so_trang=pages)
    db.commit()
    db.refresh(version)
    return _version_detail(version, settings, {})
