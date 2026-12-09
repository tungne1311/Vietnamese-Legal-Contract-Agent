"""Dependency dùng chung: phiên cơ sở dữ liệu, người dùng đang đăng nhập, kiểm tra vai trò.

Mọi endpoint không nằm trong PUBLIC_PATHS đều phải dùng `CurrentUserDep` (hoặc `require_role`) —
test_auth.py gọi thử mọi endpoint không kèm phiên đăng nhập và đòi 401. `CurrentUserDep` cũng đếm
số request của tài khoản (giới hạn tần suất, việc 4.5 — docs/security.md).
"""

from collections.abc import Callable, Iterator
from datetime import datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyCookie, OAuth2PasswordBearer
from pydantic import BaseModel, ConfigDict
from sqlmodel import Session

from legal_agent.api.ratelimit import ACTION_NAMES, LimitedAction, RateLimits, too_many_requests
from legal_agent.auth import resolve_session
from legal_agent.config import Settings
from legal_agent.contract_reader import OcrEngine
from legal_agent.db.models import Role
from legal_agent.storage import Storage

SESSION_COOKIE = "lca_session"
# Endpoint không cần đăng nhập. Thêm vào đây phải có lý do.
PUBLIC_PATHS = frozenset({"/health", "/auth/login", "/auth/token", "/auth/logout"})


class CurrentUser(BaseModel):
    """Người đang đăng nhập — bản sao tách khỏi phiên cơ sở dữ liệu."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role


class UserSummary(CurrentUser):
    is_active: bool
    last_login_at: datetime | None


def get_settings_dep(request: Request) -> Settings:
    return request.app.state.settings


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


def get_db(request: Request) -> Iterator[Session]:
    with Session(request.app.state.engine) as session:
        yield session


DbDep = Annotated[Session, Depends(get_db)]


def get_storage(request: Request) -> Storage:
    return request.app.state.storage


StorageDep = Annotated[Storage, Depends(get_storage)]


def get_ocr(request: Request) -> OcrEngine | None:
    """Document AI (tạo lần đầu khi cần), hoặc None nếu máy chủ chưa cấu hình OCR."""
    return request.app.state.ocr_factory()


OcrDep = Annotated[OcrEngine | None, Depends(get_ocr)]

# Hai cách gửi phiên: header "Authorization: Bearer …" (Swagger, script) hoặc cookie httpOnly
# (trình duyệt). Cùng một loại token.
bearer_scheme = OAuth2PasswordBearer(
    tokenUrl="auth/token",
    auto_error=False,
    description="Đăng nhập bằng email + mật khẩu (ô username là email)",
)
cookie_scheme = APIKeyCookie(
    name=SESSION_COOKIE,
    auto_error=False,
    description="Cookie httpOnly do POST /auth/login đặt",
)
BearerToken = Annotated[str | None, Depends(bearer_scheme)]
CookieToken = Annotated[str | None, Depends(cookie_scheme)]


def unauthorized(detail: str = "Cần đăng nhập") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_user(
    request: Request, db: DbDep, settings: SettingsDep, bearer: BearerToken, cookie: CookieToken
) -> CurrentUser:
    token = bearer or cookie
    if not token:
        raise unauthorized()
    user = resolve_session(db, token, settings)
    if user is None:
        raise unauthorized("Phiên đăng nhập đã hết hạn hoặc không hợp lệ")
    limits: RateLimits = request.app.state.rate_limits
    wait = limits.requests.try_hit(f"u{user.id}")
    if wait is not None:
        raise too_many_requests("Gửi quá nhiều yêu cầu trong một phút.", wait)
    return CurrentUser.model_validate(user)


CurrentUserDep = Annotated[CurrentUser, Depends(current_user)]


def require_role(*roles: str) -> Callable[[CurrentUser], CurrentUser]:
    """Dependency chỉ cho các vai trò này; vai trò khác nhận 403."""

    def check(user: CurrentUserDep) -> CurrentUser:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Không có quyền thực hiện việc này"
            )
        return user

    return check


ManagerDep = Annotated[CurrentUser, Depends(require_role("truong_phong"))]


def limit(action: LimitedAction) -> Callable[[Request, CurrentUser], None]:
    """Dependency đếm một việc tốn kém (tải lên, rà soát, OCR) của tài khoản; quá giới hạn → 429.
    Đếm cả lần bị từ chối sau đó (vd 409): đủ để chặn script chạy vòng lặp."""

    def check(request: Request, user: CurrentUserDep) -> None:
        limits: RateLimits = request.app.state.rate_limits
        wait = limits.actions[action].try_hit(f"u{user.id}")
        if wait is not None:
            raise too_many_requests(
                f"Bạn đã {ACTION_NAMES[action]} quá nhiều lần trong một giờ.", wait
            )

    return check
