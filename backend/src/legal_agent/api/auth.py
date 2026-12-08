"""Endpoint đăng nhập / đăng xuất (việc 2.2) — docs/auth.md."""

import math
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session

from legal_agent import auth
from legal_agent.api.deps import (
    SESSION_COOKIE,
    BearerToken,
    CookieToken,
    CurrentUser,
    CurrentUserDep,
    DbDep,
    SettingsDep,
    unauthorized,
)
from legal_agent.api.ratelimit import SlidingWindow, client_ip
from legal_agent.config import Settings

router = APIRouter(prefix="/auth", tags=["đăng nhập"])

WRONG_CREDENTIALS = "Email hoặc mật khẩu không đúng"
MAX_EMAIL_LENGTH = 254  # giới hạn của chuẩn email (RFC 5321)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=MAX_EMAIL_LENGTH)
    password: str = Field(min_length=1, max_length=auth.MAX_PASSWORD_LENGTH)


class TokenResponse(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    access_token: str
    token_type: Literal["bearer"] = "bearer"


def _login(
    request: Request, db: Session, email: str, password: str, settings: Settings
) -> auth.LoginResult:
    # Chặn theo IP TRƯỚC khi chạm cơ sở dữ liệu: không băm mật khẩu, không ghi nhật ký
    limiter: SlidingWindow = request.app.state.login_ip_limiter
    secret = settings.trusted_proxy_secret
    ip = client_ip(
        request, settings.trusted_proxy_hops, secret.get_secret_value() if secret else None
    )
    wait = limiter.blocked_for(ip)
    if wait is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Đăng nhập sai quá nhiều lần từ địa chỉ này. "
                f"Thử lại sau {math.ceil(wait / 60)} phút."
            ),
            headers={"Retry-After": str(wait)},
        )
    result = auth.login(db, email, password, settings)
    if result.status != "ok":
        limiter.hit(ip)
    if result.status == "bi_khoa":
        assert result.locked_until is not None
        seconds = max(1, math.ceil((result.locked_until - datetime.now(UTC)).total_seconds()))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "Đăng nhập sai quá nhiều lần, tài khoản tạm khóa. "
                f"Thử lại sau {math.ceil(seconds / 60)} phút."
            ),
            headers={"Retry-After": str(seconds)},
        )
    if result.status == "sai":
        # Cùng một câu cho email không tồn tại và sai mật khẩu
        raise unauthorized(WRONG_CREDENTIALS)
    return result


@router.post("/login")
def login(
    body: LoginRequest, request: Request, response: Response, db: DbDep, settings: SettingsDep
) -> CurrentUser:
    """Đăng nhập cho trình duyệt: đặt cookie httpOnly chứa phiên đăng nhập."""
    result = _login(request, db, body.email, body.password, settings)
    assert result.token is not None
    response.set_cookie(
        SESSION_COOKIE,
        result.token,
        max_age=settings.session_max_hours * 3600,
        httponly=True,  # JavaScript không đọc được → lỗi XSS không lấy được phiên
        secure=settings.session_cookie_secure,
        samesite="lax",  # trang web khác không gửi kèm cookie khi POST tới API (chống CSRF)
        path="/",
    )
    return CurrentUser.model_validate(result.user)


@router.post("/token")
def login_for_token(
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    request: Request,
    db: DbDep,
    settings: SettingsDep,
) -> TokenResponse:
    """Đăng nhập cho Swagger / script: trả token để gửi trong header `Authorization: Bearer`."""
    # Cùng giới hạn độ dài với LoginRequest (form OAuth2 không khai báo được max_length)
    if len(form.username) > MAX_EMAIL_LENGTH or len(form.password) > auth.MAX_PASSWORD_LENGTH:
        raise unauthorized(WRONG_CREDENTIALS)
    result = _login(request, db, form.username, form.password, settings)
    assert result.token is not None
    return TokenResponse(access_token=result.token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response, db: DbDep, settings: SettingsDep, bearer: BearerToken, cookie: CookieToken
) -> None:
    """Thu hồi phiên ở server và xóa cookie. Gọi khi phiên đã hết hạn cũng không lỗi."""
    for token in {bearer, cookie} - {None}:
        assert token is not None
        auth.logout(db, token)
    response.delete_cookie(
        SESSION_COOKIE,
        path="/",
        secure=settings.session_cookie_secure,
        httponly=True,
        samesite="lax",
    )


@router.get("/me")
def me(user: CurrentUserDep) -> CurrentUser:
    """Người đang đăng nhập."""
    return user
