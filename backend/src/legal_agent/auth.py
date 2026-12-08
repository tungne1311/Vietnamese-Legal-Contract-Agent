"""Đăng nhập (việc 2.2): băm mật khẩu argon2, phiên đăng nhập lưu ở server, khóa tạm khi sai nhiều
lần. Thiết kế: docs/auth.md.

Không phụ thuộc FastAPI — API (api/auth.py) và CLI (`legal-agent users …`) cùng dùng.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, or_, update
from sqlmodel import Session, col, select

from legal_agent.config import Settings
from legal_agent.db.models import ROLES, AuditLog, User, UserSession

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128  # chặn gửi mật khẩu hàng MB để bắt server băm
LAST_SEEN_RESOLUTION = timedelta(minutes=1)  # ghi last_seen_at tối đa mỗi phút một lần

# Tham số mặc định của argon2-cffi (RFC 9106, cấu hình ít bộ nhớ): argon2id, 64 MiB, 3 vòng
_hasher = PasswordHasher()
# Email không có tài khoản vẫn băm thử một lần → thời gian trả lời như khi sai mật khẩu, không dò
# được email nào có tài khoản qua thời gian
_DUMMY_HASH = _hasher.hash("khong-phai-mat-khau-that")


# --- Mật khẩu --------------------------------------------------------------------------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def check_password_policy(password: str) -> None:
    """Chỉ đặt độ dài tối thiểu (theo NIST SP 800-63B), không bắt buộc ký tự đặc biệt."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"Mật khẩu cần ít nhất {MIN_PASSWORD_LENGTH} ký tự")
    if len(password) > MAX_PASSWORD_LENGTH:
        raise ValueError(f"Mật khẩu dài tối đa {MAX_PASSWORD_LENGTH} ký tự")


def normalize_email(email: str) -> str:
    return email.strip().lower()


# --- Tài khoản -------------------------------------------------------------------------


def _audit(
    session: Session, action: str, user_id: int | None, *, by_admin: bool = False, **details: Any
) -> None:
    """Ghi nhật ký về tài khoản user_id. Người làm là chính người đó, hoặc None khi quản trị làm
    qua CLI (by_admin). Không bao giờ ghi mật khẩu hay token vào nhật ký."""
    session.add(
        AuditLog(
            actor_id=None if by_admin else user_id,
            action=action,
            entity_type="user" if user_id is not None else None,
            entity_id=user_id,
            details=details,
        )
    )


def find_user(session: Session, email: str) -> User | None:
    return session.exec(select(User).where(User.email == normalize_email(email))).first()


def user_names(session: Session, user_ids: set[int]) -> dict[int, str]:
    """Họ tên theo mã người dùng (hiển thị "ai tải lên", "ai quyết định")."""
    if not user_ids:
        return {}
    rows = session.exec(select(User.id, User.full_name).where(col(User.id).in_(user_ids))).all()
    return dict(rows)


def create_user(session: Session, *, email: str, full_name: str, role: str, password: str) -> User:
    """Tạo tài khoản (chưa commit). Email trùng → IntegrityError lúc commit."""
    if role not in ROLES:
        raise ValueError(f"Vai trò phải là một trong: {', '.join(ROLES)}")
    if not full_name.strip():
        raise ValueError("Cần họ tên")
    check_password_policy(password)
    user = User(
        email=normalize_email(email),
        full_name=full_name.strip(),
        role=role,
        password_hash=hash_password(password),
    )
    session.add(user)
    session.flush()
    _audit(session, "tao_tai_khoan", user.id, by_admin=True, role=role)
    return user


def set_password(session: Session, user: User, password: str) -> None:
    """Đổi mật khẩu, mở khóa, đăng xuất mọi phiên đang có (chưa commit)."""
    check_password_policy(password)
    user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    session.add(user)
    assert user.id is not None
    revoke_all_sessions(session, user.id)
    _audit(session, "doi_mat_khau", user.id, by_admin=True)


def unlock(session: Session, user: User) -> None:
    user.failed_logins = 0
    user.locked_until = None
    session.add(user)
    _audit(session, "mo_khoa", user.id, by_admin=True)


# --- Đăng nhập, phiên ------------------------------------------------------------------


def _token_hash(token: str) -> str:
    # Token ngẫu nhiên 256 bit nên SHA-256 là đủ (không cần băm chậm như mật khẩu)
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class LoginResult:
    status: Literal["ok", "sai", "bi_khoa"]
    user: User | None = None
    token: str | None = None  # chỉ trả về một lần, server chỉ giữ mã băm
    locked_until: datetime | None = None


def login(
    session: Session,
    email: str,
    password: str,
    settings: Settings,
    *,
    now: datetime | None = None,
) -> LoginResult:
    """Kiểm tra mật khẩu, tạo phiên mới. Mọi nhánh đều commit (kể cả khi sai: tăng bộ đếm, ghi
    nhật ký) trước khi trả về."""
    now = now or datetime.now(UTC)
    user = find_user(session, email)

    if user is None or not user.is_active:
        verify_password(_DUMMY_HASH, password)
        reason = "khong_co_tai_khoan" if user is None else "tai_khoan_ngung"
        _audit(session, "dang_nhap_sai", user.id if user else None, ly_do=reason)
        session.commit()
        return LoginResult("sai")
    assert user.id is not None
    user_id = user.id

    if user.locked_until is not None and user.locked_until > now:
        # Đang khóa: không kiểm tra mật khẩu, không đếm thêm
        _audit(session, "dang_nhap_bi_chan", user_id)
        session.commit()
        return LoginResult("bi_khoa", locked_until=user.locked_until)

    if not verify_password(user.password_hash, password):
        # Tăng bộ đếm ngay trong câu UPDATE: hai lần thử cùng lúc không bị đếm thiếu
        failures = session.exec(
            update(User)
            .where(col(User.id) == user_id)
            .values(failed_logins=col(User.failed_logins) + 1)
            .returning(col(User.failed_logins))
        ).scalar_one()
        _audit(session, "dang_nhap_sai", user_id, ly_do="sai_mat_khau", lan=failures)
        locked_until = None
        if failures >= settings.login_max_failures:
            locked_until = now + timedelta(minutes=settings.login_lock_minutes)
            session.exec(
                update(User)
                .where(col(User.id) == user_id)
                .values(failed_logins=0, locked_until=locked_until)
            )
            _audit(session, "khoa_tai_khoan", user_id, phut=settings.login_lock_minutes)
        session.commit()
        if locked_until is not None:
            return LoginResult("bi_khoa", locked_until=locked_until)
        return LoginResult("sai")

    if _hasher.check_needs_rehash(user.password_hash):  # tham số argon2 đã được nâng
        user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    user.last_login_at = now
    session.add(user)
    # Dọn phiên cũ của người này (đã hết hạn / đã đăng xuất) để bảng không phình ra
    session.exec(
        delete(UserSession).where(
            col(UserSession.user_id) == user_id,
            or_(col(UserSession.expires_at) <= now, col(UserSession.revoked_at).is_not(None)),
        )
    )
    token = secrets.token_urlsafe(32)
    session.add(
        UserSession(
            user_id=user_id,
            token_hash=_token_hash(token),
            created_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=settings.session_max_hours),
        )
    )
    _audit(session, "dang_nhap", user_id)
    session.commit()
    session.refresh(user)
    return LoginResult("ok", user=user, token=token)


def resolve_session(
    session: Session, token: str, settings: Settings, *, now: datetime | None = None
) -> User | None:
    """Người dùng của token, hoặc None nếu phiên không còn hiệu lực."""
    now = now or datetime.now(UTC)
    row = session.exec(
        select(UserSession, User)
        .join(User, col(User.id) == col(UserSession.user_id))
        .where(UserSession.token_hash == _token_hash(token))
    ).first()
    if row is None:
        return None
    user_session, user = row
    idle = timedelta(minutes=settings.session_idle_minutes)
    if (
        user_session.revoked_at is not None
        or now >= user_session.expires_at
        or now - user_session.last_seen_at >= idle
        or not user.is_active
    ):
        return None
    if now - user_session.last_seen_at >= LAST_SEEN_RESOLUTION:
        user_session.last_seen_at = now
        session.add(user_session)
        session.commit()
        session.refresh(user)
    return user


def logout(session: Session, token: str, *, now: datetime | None = None) -> bool:
    """Thu hồi phiên của token (nếu còn). Trả về True nếu có phiên bị thu hồi."""
    now = now or datetime.now(UTC)
    user_id = session.exec(
        update(UserSession)
        .where(
            col(UserSession.token_hash) == _token_hash(token),
            col(UserSession.revoked_at).is_(None),
        )
        .values(revoked_at=now)
        .returning(col(UserSession.user_id))
    ).scalar_one_or_none()
    if user_id is not None:
        _audit(session, "dang_xuat", user_id)
    session.commit()
    return user_id is not None


def revoke_all_sessions(session: Session, user_id: int, *, now: datetime | None = None) -> None:
    session.exec(
        update(UserSession)
        .where(col(UserSession.user_id) == user_id, col(UserSession.revoked_at).is_(None))
        .values(revoked_at=now or datetime.now(UTC))
    )


# --- Tài khoản mẫu ---------------------------------------------------------------------

DEMO_USERS = (
    ("chuyenvien@x.example", "Chuyên viên pháp chế (mẫu)", "chuyen_vien"),
    ("truongphong@x.example", "Trưởng phòng pháp chế (mẫu)", "truong_phong"),
)


def seed_demo_users(session: Session) -> list[tuple[str, str | None]]:
    """Tạo 2 tài khoản mẫu với mật khẩu ngẫu nhiên (chưa commit).

    Trả về (email, mật khẩu); mật khẩu None nếu tài khoản đã có từ trước (không đổi mật khẩu).
    Mật khẩu chỉ hiện một lần — không lưu ở đâu khác.
    """
    created: list[tuple[str, str | None]] = []
    for email, full_name, role in DEMO_USERS:
        if find_user(session, email) is not None:
            created.append((email, None))
            continue
        password = secrets.token_urlsafe(12)  # 16 ký tự
        create_user(session, email=email, full_name=full_name, role=role, password=password)
        created.append((email, password))
    return created
