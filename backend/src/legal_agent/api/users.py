"""Danh sách tài khoản — chỉ trưởng phòng (việc 2.2). Tạo tài khoản bằng CLI `legal-agent users`."""

from fastapi import APIRouter, Depends
from sqlmodel import col, select

from legal_agent.api.deps import DbDep, UserSummary, require_role
from legal_agent.db.models import User

router = APIRouter(
    prefix="/users", tags=["người dùng"], dependencies=[Depends(require_role("truong_phong"))]
)


@router.get("")
def list_users(db: DbDep) -> list[UserSummary]:
    users = db.exec(select(User).order_by(col(User.role), col(User.email))).all()
    return [UserSummary.model_validate(user) for user in users]
