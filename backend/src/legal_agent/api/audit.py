"""Xem nhật ký (việc 4.4) — docs/audit.md.

Chỉ có GET: nhật ký chỉ thêm, không sửa, không xóa — API không có đường nào để sửa hay xóa, và
trigger trong cơ sở dữ liệu chặn cả khi ai đó sửa thẳng bằng SQL.

- `GET /contracts/{id}/audit`: nhật ký của một hợp đồng — ai thấy hợp đồng thì thấy nhật ký của nó.
- `GET /audit`: toàn bộ nhật ký (cả đăng nhập, khóa tài khoản) — chỉ trưởng phòng.
"""

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlmodel import Session, col, select

from legal_agent import audit
from legal_agent.api.contracts import load_contract
from legal_agent.api.deps import CurrentUserDep, DbDep, SettingsDep, require_role
from legal_agent.api.reviews import clause_titles
from legal_agent.auth import user_names
from legal_agent.db.models import AuditLog, Contract

router = APIRouter(tags=["nhật ký"])

ActorKind = Literal["nguoi_dung", "quan_tri", "he_thong", "khong_ro"]
Before = Annotated[
    int | None, Query(ge=1, description="Xem các dòng cũ hơn dòng này (next_before trang trước)")
]
Limit = Annotated[int, Query(ge=1, le=200)]


class AuditEntry(BaseModel):
    id: int
    occurred_at: datetime
    action: str  # mã gốc, vd "quyet_dinh"
    action_label: str  # "Quyết định"
    summary: str  # "Chấp nhận đề xuất CH-12 (Phạt vi phạm)"
    group: audit.Group
    # Người làm. quan_tri: lệnh `legal-agent users`; he_thong: máy chủ tự làm (vd lần rà soát kẹt
    # quá 15 phút); khong_ro: đăng nhập bằng email không có tài khoản
    actor_kind: ActorKind
    actor_id: int | None
    actor_name: str | None
    contract_id: int | None
    contract_title: str | None  # None: hợp đồng đã bị xóa (nhật ký vẫn còn)
    user_id: int | None  # tài khoản được nói tới (đăng nhập, khóa, tạo tài khoản…)
    user_name: str | None
    details: dict[str, Any]  # chỉ mã và số, không có nội dung hợp đồng


class AuditPage(BaseModel):
    entries: list[AuditEntry]  # mới nhất trước
    next_before: int | None  # gửi lại làm `before` để xem trang tiếp; None: đã hết


def _actor_kind(row: AuditLog) -> ActorKind:
    if row.actor_id is not None:
        return "nguoi_dung"
    if row.action in audit.ADMIN_ACTIONS:
        return "quan_tri"
    return "khong_ro" if row.action.startswith("dang_nhap") else "he_thong"


def _contract_titles(db: Session, contract_ids: set[int]) -> dict[int, str]:
    if not contract_ids:
        return {}
    query = select(Contract.id, Contract.title).where(col(Contract.id).in_(contract_ids))
    return dict(db.exec(query).all())


def _page(
    db: Session, item_titles: dict[str, str], rows: list[AuditLog], next_before: int | None
) -> AuditPage:
    contract_ids = {r.entity_id for r in rows if r.entity_type == "contract" and r.entity_id}
    user_ids = {r.actor_id for r in rows if r.actor_id is not None}
    user_ids |= {r.entity_id for r in rows if r.entity_type == "user" and r.entity_id}
    titles = _contract_titles(db, contract_ids)
    names = user_names(db, user_ids)
    entries = []
    for row in rows:
        assert row.id is not None
        contract_id = row.entity_id if row.entity_type == "contract" else None
        user_id = row.entity_id if row.entity_type == "user" else None
        entries.append(
            AuditEntry(
                id=row.id,
                occurred_at=row.occurred_at,
                action=row.action,
                action_label=audit.ACTION_LABELS.get(row.action, row.action),
                summary=audit.describe(row.action, row.details, item_titles),
                group=audit.group_of(row),
                actor_kind=_actor_kind(row),
                actor_id=row.actor_id,
                actor_name=names.get(row.actor_id) if row.actor_id is not None else None,
                contract_id=contract_id,
                contract_title=titles.get(contract_id) if contract_id is not None else None,
                user_id=user_id,
                user_name=names.get(user_id) if user_id is not None else None,
                details=row.details,
            )
        )
    return AuditPage(entries=entries, next_before=next_before)


@router.get("/contracts/{contract_id}/audit")
def contract_audit(
    contract_id: int,
    user: CurrentUserDep,
    db: DbDep,
    settings: SettingsDep,
    before: Before = None,
    limit: Limit = 50,
) -> AuditPage:
    """Nhật ký một hợp đồng: ai, lúc nào, làm gì — mới nhất trước."""
    load_contract(db, contract_id, user)
    rows, next_before = audit.entries(db, contract_id=contract_id, before=before, limit=limit)
    return _page(db, clause_titles(settings), rows, next_before)


@router.get("/audit", dependencies=[Depends(require_role("truong_phong"))])
def all_audit(
    db: DbDep,
    settings: SettingsDep,
    group: Annotated[
        audit.Group | None,
        Query(
            description=(
                "hop_dong: việc với hợp đồng; kho_dieu_khoan: duyệt, từ chối, sửa, gộp, ngừng "
                "dùng điều khoản ưa dùng; ghi_chu_checklist: viết, sửa, bỏ ghi chú áp dụng của "
                "checklist; "
                "tai_khoan: đăng nhập, tài khoản"
            )
        ),
    ] = None,
    actor_id: Annotated[int | None, Query(ge=1, description="Chỉ việc do người này làm")] = None,
    contract_id: Annotated[int | None, Query(ge=1)] = None,
    before: Before = None,
    limit: Limit = 50,
) -> AuditPage:
    """Toàn bộ nhật ký — chỉ trưởng phòng. Gồm cả hợp đồng đã bị xóa."""
    rows, next_before = audit.entries(
        db, contract_id=contract_id, actor_id=actor_id, group=group, before=before, limit=limit
    )
    return _page(db, clause_titles(settings), rows, next_before)
