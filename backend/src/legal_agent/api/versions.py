"""Phiên bản mới của cùng hợp đồng và so sánh hai phiên bản (việc 5.1) — docs/versions.md.

- `POST /contracts/{id}/versions`: chuyên viên phụ trách tải lên bản sửa (vd bản đối tác gửi lại).
  Bản mới thành bản được rà soát: rà soát lại, quyết định, trình như phiên bản 1. Hợp đồng đã duyệt
  thì mở lại để rà soát vòng mới; đang chờ duyệt hoặc đang rà soát thì chưa tải được.
- `GET /contracts/{id}/versions/{n}/compare`: so với bản trước (mặc định bản mà nó sửa từ đó): Điều
  nào sửa / thêm / bỏ / đánh số lại, từng đoạn đổi ra sao (compare.py), và — khi cả hai bản đã rà
  soát — rủi ro nào mới phát sinh, rủi ro nào không còn.

Không ghi tên file hay nội dung hợp đồng vào log, audit_log.
"""

from collections import Counter
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import exists
from sqlmodel import Session, col, select

from legal_agent.api.contracts import (
    UPLOAD_BODY_LIMIT,
    ContractDetail,
    audit,
    contract_detail,
    load_contract,
    load_version,
    receive_upload,
    store_upload,
    upload_details,
    version_row,
)
from legal_agent.api.deps import CurrentUser, CurrentUserDep, DbDep, SettingsDep, StorageDep, limit
from legal_agent.api.reviews import clause_titles
from legal_agent.compare import Comparison, compare
from legal_agent.contract_reader import ParsedContract
from legal_agent.db.models import Contract, ContractVersion, Outcome, ReviewRun, Severity
from legal_agent.db.models import Finding as FindingRow
from legal_agent.review import approvals, runs
from legal_agent.review.versions import delete_quietly

router = APIRouter(prefix="/contracts", tags=["phiên bản"])


class FindingBrief(BaseModel):
    id: int
    item: str  # mã item checklist
    clause_type_label: str | None  # "Phạt vi phạm"
    article: str | None  # số Điều ở phiên bản của lần rà soát đó; null: thiếu điều khoản
    outcome: Outcome
    severity: Severity | None


class FindingsComparison(BaseModel):
    """Đề xuất của lần rà soát xong gần nhất ở mỗi bản, ghép theo item + Điều (theo số đã đổi)."""

    base_run_id: int
    # Phiên bản được rà soát ở phía bản cũ (bản đã duyệt không rà soát: lấy bản được trình)
    base_run_version_no: int
    run_id: int
    new: list[FindingBrief]  # chỉ có ở bản mới: rủi ro mới phát sinh
    resolved: list[FindingBrief]  # chỉ có ở bản cũ: bản mới không còn
    kept: int  # có ở cả hai bản


class VersionComparison(Comparison):
    contract_id: int
    base_version_no: int
    version_no: int
    # null: một trong hai bản chưa rà soát xong, hoặc hai bản cùng một lần rà soát
    findings: FindingsComparison | None


# --- Tải phiên bản mới -------------------------------------------------------------------


def check_can_upload(db: Session, contract: Contract, user: CurrentUser) -> None:
    """Thêm được phiên bản mới (tải bản sửa, hoặc soạn tiếp dự thảo — việc 6.5) không."""
    if contract.created_by != user.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Chỉ chuyên viên phụ trách hợp đồng mới tải phiên bản mới được",
        )
    if contract.status == "da_trinh":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{approvals.STATUS_NOTES['da_trinh']} — không tải phiên bản mới được",
        )
    running = db.exec(
        select(
            exists().where(
                col(ReviewRun.status) == "dang_chay",
                col(ReviewRun.version_id) == col(ContractVersion.id),
                col(ContractVersion.contract_id) == contract.id,
            )
        )
    ).one()
    if running:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Đang rà soát — chờ lần rà soát xong rồi tải phiên bản mới"
        )


@router.post(
    "/{contract_id}/versions",
    status_code=status.HTTP_201_CREATED,
    max_body_size=UPLOAD_BODY_LIMIT,
    form_limits={"max_files": 1, "max_fields": 1, "max_part_size": 4096},
    dependencies=[Depends(limit("tai_len"))],
)
def upload_version(
    contract_id: int,
    file: Annotated[UploadFile, File(description=".docx hoặc .pdf, tối đa 20 MB")],
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    storage: StorageDep,
) -> ContractDetail:
    """Tải lên **bản sửa** của hợp đồng (vd bản đối tác gửi lại) thành phiên bản mới.

    Chỉ chuyên viên phụ trách. Phiên bản mới sửa tiếp từ phiên bản mới nhất (`parent_version_no`) và
    thành bản được rà soát; so hai bản bằng `GET …/versions/{n}/compare`. Hợp đồng **đã duyệt** thì
    được mở lại (`dang_ra_soat`) để rà soát vòng mới; **đang chờ duyệt** hoặc **đang rà soát** →
    409. File giống hệt một phiên bản đã có → 409. Bản scan: như khi tải hợp đồng mới
    (`read_status = can_dong_y_ocr`, đồng ý rồi mới OCR).
    """
    contract = load_contract(db, contract_id, user)
    runs.expire_stale_runs(db)
    db.commit()
    check_can_upload(db, contract, user)
    received = receive_upload(file, settings)
    versions = db.exec(
        select(ContractVersion.version_no, ContractVersion.sha256).where(
            ContractVersion.contract_id == contract_id
        )
    ).all()
    if same := sorted(no for no, sha in versions if sha == received.sha256):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"File này giống hệt phiên bản {same[-1]} — không có gì mới để so",
        )

    key = store_upload(storage, received)
    try:
        # Khóa dòng hợp đồng: không chen được với lúc bắt đầu rà soát, quyết định hay trình
        approvals.lock_contract(db, contract)
        check_can_upload(db, contract, user)
        assert contract.id is not None and user.id is not None
        parent = approvals.latest_version(db, contract.id)
        version_no = parent.version_no + 1
        db.add(
            version_row(
                received,
                contract_id=contract.id,
                version_no=version_no,
                storage_key=key,
                user_id=user.id,
                parent_version_id=parent.id,
            )
        )
        reopened = contract.status == "da_duyet"
        if reopened:
            contract.status = "dang_ra_soat"
        contract.updated_at = datetime.now(UTC)
        db.add(contract)
        audit(
            db,
            user,
            "upload",
            contract.id,
            version_no=version_no,
            tu_phien_ban=parent.version_no,
            **upload_details(received),
            **({"mo_lai": True} if reopened else {}),
        )
        db.commit()
    except BaseException:
        db.rollback()
        delete_quietly(storage, key)
        raise
    db.refresh(contract)
    return contract_detail(db, contract, settings)


# --- So sánh hai phiên bản -----------------------------------------------------------------


def _parsed(version: ContractVersion) -> ParsedContract:
    if version.read_status != "da_doc" or version.parsed is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Phiên bản {version.version_no} chưa đọc xong (trạng thái {version.read_status}) — "
            "chưa so được",
        )
    return ParsedContract.model_validate(version.parsed)


@router.get("/{contract_id}/versions/{version_no}/compare")
def compare_versions(
    contract_id: int,
    version_no: int,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    base: Annotated[
        int | None,
        Query(ge=1, description="Phiên bản để so; mặc định: bản mà phiên bản này sửa từ đó"),
    ] = None,
) -> VersionComparison:
    """So phiên bản `version_no` với bản cũ `base`: Điều nào sửa / thêm / bỏ / đánh số lại, từng
    đoạn đổi ra sao, tóm tắt; khi cả hai bản đã rà soát xong: rủi ro mới, rủi ro không còn.

    Điều được ghép theo nội dung (tên Điều + câu chữ), nên Điều bị đánh số lại vẫn ghép đúng. Không
    gọi LLM.
    """
    contract = load_contract(db, contract_id, user)
    version = load_version(db, contract, version_no)
    if base is None:
        base = _default_base(db, version)
    if base == version_no:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Chọn một phiên bản khác để so")
    if base < 1:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Phiên bản 1 là bản đầu tiên — không có bản trước để so",
        )
    base_version = load_version(db, contract, base)
    result = compare(_parsed(base_version), _parsed(version))
    assert contract.id is not None
    return VersionComparison(
        **result.model_dump(),
        contract_id=contract.id,
        base_version_no=base,
        version_no=version_no,
        findings=_findings(db, base_version, version, result, clause_titles(settings)),
    )


def _default_base(db: Session, version: ContractVersion) -> int:
    """Bản mà phiên bản này sửa từ đó; bản đó chưa đọc được (bản scan chưa OCR) thì bản gần nhất
    trước nó đã đọc được. Phiên bản 1 → 0 (không có bản trước)."""
    parent = db.get(ContractVersion, version.parent_version_id or 0)
    if parent is not None and parent.read_status == "da_doc":
        return parent.version_no
    # Theo read_status, không theo `parsed IS NOT NULL`: cột JSONB lưu None thành JSON `null`
    readable = db.exec(
        select(ContractVersion.version_no)
        .where(
            ContractVersion.contract_id == version.contract_id,
            ContractVersion.version_no < version.version_no,
            ContractVersion.read_status == "da_doc",
        )
        .order_by(col(ContractVersion.version_no).desc())
        .limit(1)
    ).first()
    if readable is not None:
        return readable
    return parent.version_no if parent is not None else version.version_no - 1


def _reviewed(db: Session, version: ContractVersion) -> tuple[ReviewRun, int] | None:
    """Lần rà soát xong gần nhất của phiên bản (bản đã duyệt: của bản được trình) + số phiên bản."""
    target = version
    if version.origin == "ap_dung" and version.parent_version_id is not None:
        target = db.get_one(ContractVersion, version.parent_version_id)
    run = db.exec(
        select(ReviewRun)
        .where(ReviewRun.version_id == target.id, ReviewRun.status == "xong")
        .order_by(col(ReviewRun.id).desc())
        .limit(1)
    ).first()
    return (run, target.version_no) if run else None


def _findings(
    db: Session,
    base: ContractVersion,
    version: ContractVersion,
    comparison: Comparison,
    labels: dict[str, str],
) -> FindingsComparison | None:
    old, new = _reviewed(db, base), _reviewed(db, version)
    if old is None or new is None or old[0].id == new[0].id:
        return None
    (old_run, old_version_no), (new_run, _) = old, new

    def rows(run: ReviewRun) -> list[FindingRow]:
        return list(
            db.exec(
                select(FindingRow)
                .where(FindingRow.run_id == run.id)
                .order_by(col(FindingRow.position))
            ).all()
        )

    def brief(row: FindingRow) -> FindingBrief:
        assert row.id is not None
        return FindingBrief(
            id=row.id,
            item=row.item,
            clause_type_label=labels.get(row.item),
            article=row.article,
            outcome=row.outcome,  # type: ignore[arg-type]
            severity=row.severity,  # type: ignore[arg-type]
        )

    # Điều của bản cũ mang số mới nào; Điều đã bị bỏ thì không ghép được với đề xuất nào. Bản cũ là
    # bản đã duyệt thì đề xuất nằm ở bản được trình — cùng số Điều (điều khoản chèn thêm là "18a")
    numbers = comparison.number_map()

    def old_key(row: FindingRow) -> tuple[str, str | None]:
        if row.article is None:
            return row.item, None
        return row.item, numbers.get(row.article, row.article) or "(đã bỏ)"

    old_rows, new_rows = rows(old_run), rows(new_run)
    left = Counter(old_key(row) for row in old_rows)
    fresh: list[FindingBrief] = []
    for row in new_rows:
        key = (row.item, row.article)
        if left[key] > 0:
            left[key] -= 1
        else:
            fresh.append(brief(row))
    still = Counter((row.item, row.article) for row in new_rows)
    resolved: list[FindingBrief] = []
    for row in old_rows:
        key = old_key(row)
        if still[key] > 0:
            still[key] -= 1
        else:
            resolved.append(brief(row))
    assert old_run.id is not None and new_run.id is not None
    return FindingsComparison(
        base_run_id=old_run.id,
        base_run_version_no=old_version_no,
        run_id=new_run.id,
        new=fresh,
        resolved=resolved,
        kept=len(new_rows) - len(fresh),
    )
