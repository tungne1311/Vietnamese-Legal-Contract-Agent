"""Đăng nhập, phiên, kiểm quyền (việc 2.2) — docs/auth.md.

Test có PostgreSQL dùng database tạm (conftest.pg_engine); không có server thì tự bỏ qua.
"""

import hashlib
import re
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Engine, create_engine, update
from sqlmodel import Session, col, select
from typer.testing import CliRunner

from legal_agent import auth
from legal_agent.api.deps import PUBLIC_PATHS, SESSION_COOKIE
from legal_agent.api.main import create_app
from legal_agent.cli import app as cli_app
from legal_agent.config import Settings, get_settings
from legal_agent.db.models import AuditLog, User, UserSession

PASSWORD = "mat-khau-du-dai-123"
SETTINGS = Settings(
    session_cookie_secure=False,  # TestClient chạy http://testserver
    session_idle_minutes=30,
    session_max_hours=8,
    login_max_failures=3,
    login_lock_minutes=15,
)


# --- Không cần PostgreSQL ----------------------------------------------------------------


def test_password_is_hashed_with_argon2id() -> None:
    hashed = auth.hash_password(PASSWORD)
    assert hashed.startswith("$argon2id$") and PASSWORD not in hashed
    assert auth.hash_password(PASSWORD) != hashed  # có muối ngẫu nhiên
    assert auth.verify_password(hashed, PASSWORD)
    assert not auth.verify_password(hashed, PASSWORD + "x")
    assert not auth.verify_password("khong-phai-ma-bam", PASSWORD)


def test_password_policy() -> None:
    auth.check_password_policy("a" * auth.MIN_PASSWORD_LENGTH)
    for bad in ("a" * (auth.MIN_PASSWORD_LENGTH - 1), "a" * (auth.MAX_PASSWORD_LENGTH + 1)):
        with pytest.raises(ValueError):
            auth.check_password_policy(bad)


def test_every_endpoint_requires_login() -> None:
    """Kiểm quyền ở server cho MỌI endpoint: gọi không kèm phiên đăng nhập phải nhận 401.

    Endpoint mới thêm mà quên kiểm quyền sẽ làm test này đỏ. Không cần PostgreSQL: thiếu token
    thì bị chặn trước khi chạm tới cơ sở dữ liệu.
    """
    unreachable = create_engine("postgresql+psycopg://x:y@127.0.0.1:1/khong_co")
    app = create_app(FakeEmbedder, settings=SETTINGS, engine=unreachable)
    # Danh sách endpoint lấy từ OpenAPI (FastAPI 0.165 không còn để route của router con trong
    # app.routes); mọi endpoint của dự án đều có trong OpenAPI
    paths = app.openapi()["paths"]
    assert set(paths) >= PUBLIC_PATHS  # danh sách công khai không lỗi thời
    checked = []
    with TestClient(app) as client:
        for path, operations in paths.items():
            if path in PUBLIC_PATHS:
                continue
            url = re.sub(r"\{[^}]+\}", "1", path)
            for method in operations:
                response = client.request(method.upper(), url)
                assert response.status_code == 401, (method, path, response.text)
                checked.append(path)
    assert {"/auth/me", "/users", "/health/embedding"} <= set(checked)


# --- Có PostgreSQL ---------------------------------------------------------------------


def _create_user(engine: Engine, role: str = "chuyen_vien", password: str = PASSWORD) -> str:
    email = f"{role}-{uuid.uuid4().hex[:8]}@x.example"
    with Session(engine) as session:
        auth.create_user(
            session, email=email, full_name="Người dùng thử", role=role, password=password
        )
        session.commit()
    return email


def _token(client: TestClient, email: str, password: str = PASSWORD) -> str:
    response = client.post("/auth/token", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _session_row(engine: Engine, token: str) -> UserSession:
    with Session(engine) as session:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        return session.exec(select(UserSession).where(UserSession.token_hash == token_hash)).one()


def _update_session(engine: Engine, token: str, **values: object) -> None:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with Session(engine) as session:
        session.exec(
            update(UserSession).where(col(UserSession.token_hash) == token_hash).values(**values)
        )
        session.commit()


@pytest.fixture
def client(pg_engine: Engine) -> Iterator[TestClient]:
    with TestClient(create_app(FakeEmbedder, settings=SETTINGS, engine=pg_engine)) as client:
        yield client


def test_login_sets_httponly_cookie(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    response = client.post(
        "/auth/login", json={"email": f"  {email.upper()} ", "password": PASSWORD}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {
        "id": response.json()["id"],
        "email": email,  # email được chuẩn hóa chữ thường
        "full_name": "Người dùng thử",
        "role": "chuyen_vien",
    }
    set_cookie = response.headers["set-cookie"].lower()
    assert f"{SESSION_COOKIE}=" in set_cookie
    assert "httponly" in set_cookie and "samesite=lax" in set_cookie and "path=/" in set_cookie

    me = client.get("/auth/me")  # trình duyệt tự gửi lại cookie
    assert me.status_code == 200 and me.json()["email"] == email
    assert client.get("/health/embedding").json()["dimension"] == FakeEmbedder.dimension

    # Server chỉ giữ mã băm của token
    token = response.cookies[SESSION_COOKIE]
    row = _session_row(pg_engine, token)
    assert row.token_hash != token and token not in row.token_hash


def test_cookie_is_secure_by_default(pg_engine: Engine) -> None:
    assert Settings().session_cookie_secure
    email = _create_user(pg_engine)
    app = create_app(FakeEmbedder, settings=Settings(), engine=pg_engine)
    with TestClient(app, base_url="https://testserver") as client:
        response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert "secure" in response.headers["set-cookie"].lower()


def test_bearer_token_for_swagger(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    token = _token(client, email)
    assert SESSION_COOKIE not in client.cookies  # /auth/token không đặt cookie
    assert client.get("/auth/me", headers=_bearer(token)).json()["email"] == email
    assert client.get("/auth/me").status_code == 401
    assert client.get("/auth/me", headers=_bearer("token-bia")).status_code == 401


def test_wrong_password_and_unknown_email_look_the_same(
    client: TestClient, pg_engine: Engine
) -> None:
    email = _create_user(pg_engine)
    wrong = client.post("/auth/login", json={"email": email, "password": "sai-mat-khau-roi"})
    unknown = client.post(
        "/auth/login", json={"email": "khong-co@x.example", "password": "sai-mat-khau-roi"}
    )
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json() == {"detail": "Email hoặc mật khẩu không đúng"}
    assert wrong.headers["www-authenticate"] == "Bearer"


def test_ip_is_blocked_after_too_many_failures(pg_engine: Engine) -> None:
    """Thử MỘT mật khẩu trên NHIỀU email: khóa theo tài khoản không bắt được, theo IP thì có."""
    settings = SETTINGS.model_copy(update={"login_ip_max_failures": 3, "trusted_proxy_hops": 1})
    email = _create_user(pg_engine)
    attacker = {"X-Forwarded-For": "6.6.6.6"}

    def failed_logins() -> int:
        with Session(pg_engine) as session:
            rows = session.exec(select(AuditLog).where(AuditLog.action == "dang_nhap_sai")).all()
            return len(rows)

    with TestClient(create_app(FakeEmbedder, settings=settings, engine=pg_engine)) as client:
        for n in range(3):
            guess = {"email": f"nan-nhan-{n}@x.example", "password": "doan-mo-123456"}
            assert client.post("/auth/login", json=guess, headers=attacker).status_code == 401
        logged = failed_logins()

        right = {"email": email, "password": PASSWORD}
        blocked = client.post("/auth/login", json=right, headers=attacker)
        assert blocked.status_code == 429 and "địa chỉ này" in blocked.json()["detail"]
        assert 0 < int(blocked.headers["retry-after"]) <= 15 * 60
        form = {"username": email, "password": PASSWORD}
        assert client.post("/auth/token", data=form, headers=attacker).status_code == 429
        assert failed_logins() == logged  # bị chặn trước khi chạm cơ sở dữ liệu: không ghi thêm

        other = client.post("/auth/login", json=right, headers={"X-Forwarded-For": "7.7.7.7"})
        assert other.status_code == 200  # IP khác không bị ảnh hưởng


def test_successful_logins_do_not_count_against_the_ip(pg_engine: Engine) -> None:
    settings = SETTINGS.model_copy(update={"login_ip_max_failures": 2})
    email = _create_user(pg_engine)
    with TestClient(create_app(FakeEmbedder, settings=settings, engine=pg_engine)) as client:
        for _ in range(4):
            response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
            assert response.status_code == 200


def test_lockout_after_repeated_failures(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)

    def attempt(password: str):
        return client.post("/auth/login", json={"email": email, "password": password})

    assert [attempt("sai-mat-khau-roi").status_code for _ in range(2)] == [401, 401]
    locked = attempt("sai-mat-khau-roi")  # lần sai thứ 3 = login_max_failures
    assert locked.status_code == 429
    assert 0 < int(locked.headers["retry-after"]) <= 15 * 60
    assert "15 phút" in locked.json()["detail"]
    assert attempt(PASSWORD).status_code == 429  # đúng mật khẩu cũng phải chờ

    # Hết thời gian khóa → đăng nhập được, bộ đếm về 0
    with Session(pg_engine) as session:
        user = auth.find_user(session, email)
        assert user is not None and user.failed_logins == 0
        user.locked_until = datetime.now(UTC) - timedelta(seconds=1)
        session.add(user)
        session.commit()
        user_id = user.id
    assert attempt(PASSWORD).status_code == 200
    with Session(pg_engine) as session:
        logs = session.exec(
            select(AuditLog)
            .where(AuditLog.entity_type == "user", AuditLog.entity_id == user_id)
            .order_by(col(AuditLog.id))
        ).all()
    actions = [log.action for log in logs]
    # Tạo tài khoản do quản trị làm (actor trống); các việc còn lại do chính người đó
    assert [log.actor_id for log in logs] == [None] + [user_id] * (len(logs) - 1)
    assert actions == [
        "tao_tai_khoan",
        "dang_nhap_sai",
        "dang_nhap_sai",
        "dang_nhap_sai",
        "khoa_tai_khoan",
        "dang_nhap_bi_chan",
        "dang_nhap",
    ]


def test_logout_revokes_session_on_server(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    login = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    token = login.cookies[SESSION_COOKIE]
    logout = client.post("/auth/logout")
    assert logout.status_code == 204
    assert f'{SESSION_COOKIE}=""' in logout.headers["set-cookie"]  # trình duyệt xóa cookie
    # Token cũ vô hiệu ngay ở server, kể cả khi ai đó đã chép được nó
    assert client.get("/auth/me", headers=_bearer(token)).status_code == 401
    assert _session_row(pg_engine, token).revoked_at is not None
    assert client.post("/auth/logout").status_code == 204  # gọi lại không lỗi


def test_only_manager_can_list_users(client: TestClient, pg_engine: Engine) -> None:
    staff = _token(client, _create_user(pg_engine, "chuyen_vien"))
    manager_email = _create_user(pg_engine, "truong_phong")
    manager = _token(client, manager_email)
    denied = client.get("/users", headers=_bearer(staff))
    assert denied.status_code == 403
    assert denied.json() == {"detail": "Không có quyền thực hiện việc này"}
    users = client.get("/users", headers=_bearer(manager))
    assert users.status_code == 200
    listed = {user["email"]: user for user in users.json()}
    assert listed[manager_email]["role"] == "truong_phong"
    assert "password_hash" not in listed[manager_email]


def test_session_expires_when_idle_or_too_old(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    now = datetime.now(UTC)

    idle = _token(client, email)
    _update_session(pg_engine, idle, last_seen_at=now - timedelta(minutes=31))
    assert client.get("/auth/me", headers=_bearer(idle)).status_code == 401

    old = _token(client, email)
    _update_session(
        pg_engine,
        old,
        created_at=now - timedelta(hours=9),
        last_seen_at=now,
        expires_at=now - timedelta(seconds=1),
    )
    assert client.get("/auth/me", headers=_bearer(old)).status_code == 401

    # Còn thao tác thì phiên được gia hạn (last_seen_at cập nhật)
    active = _token(client, email)
    _update_session(pg_engine, active, last_seen_at=now - timedelta(minutes=20))
    assert client.get("/auth/me", headers=_bearer(active)).status_code == 200
    assert _session_row(pg_engine, active).last_seen_at > now - timedelta(minutes=1)


def test_deactivated_user_is_logged_out(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    token = _token(client, email)
    with Session(pg_engine) as session:
        user = auth.find_user(session, email)
        assert user is not None
        user.is_active = False
        session.add(user)
        session.commit()
    assert client.get("/auth/me", headers=_bearer(token)).status_code == 401
    response = client.post("/auth/login", json={"email": email, "password": PASSWORD})
    assert response.status_code == 401


def test_set_password_revokes_all_sessions(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    tokens = [_token(client, email) for _ in range(2)]
    new_password = "mat-khau-moi-du-dai-456"
    with Session(pg_engine) as session:
        user = auth.find_user(session, email)
        assert user is not None
        auth.set_password(session, user, new_password)
        session.commit()
    for token in tokens:
        assert client.get("/auth/me", headers=_bearer(token)).status_code == 401
    assert (
        client.post("/auth/login", json={"email": email, "password": PASSWORD}).status_code == 401
    )
    assert _token(client, email, new_password)


def test_seed_demo_users_once(client: TestClient, pg_engine: Engine) -> None:
    with Session(pg_engine) as session:
        first = auth.seed_demo_users(session)
        session.commit()
    with Session(pg_engine) as session:
        second = auth.seed_demo_users(session)
        session.commit()
    assert [email for email, _ in first] == ["chuyenvien@x.example", "truongphong@x.example"]
    assert all(password and len(password) >= auth.MIN_PASSWORD_LENGTH for _, password in first)
    assert second == [(email, None) for email, _ in first]  # chạy lại không đổi mật khẩu
    for email, password in first:
        assert password is not None
        assert client.get("/auth/me", headers=_bearer(_token(client, email, password))).json()[
            "role"
        ] in ("chuyen_vien", "truong_phong")


def test_audit_log_never_contains_secrets(client: TestClient, pg_engine: Engine) -> None:
    email = _create_user(pg_engine)
    client.post("/auth/login", json={"email": email, "password": "sai-mat-khau-roi"})
    token = _token(client, email)
    client.post("/auth/logout", headers=_bearer(token))
    with Session(pg_engine) as session:
        logs = session.exec(select(AuditLog)).all()
        user = auth.find_user(session, email)
        assert user is not None
    dumped = repr([(log.action, log.details) for log in logs])
    assert PASSWORD not in dumped and token not in dumped and user.password_hash not in dumped
    assert "sai-mat-khau-roi" not in dumped


def test_cli_lists_users(pg_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    email = _create_user(pg_engine, "truong_phong")
    url = pg_engine.url.render_as_string(hide_password=False)
    monkeypatch.setenv("LCA_DATABASE_URL", url)
    get_settings.cache_clear()
    try:
        result = CliRunner().invoke(cli_app, ["users", "list"])
        unlocked = CliRunner().invoke(cli_app, ["users", "unlock", email])
        missing = CliRunner().invoke(cli_app, ["users", "unlock", "khong-co@x.example"])
    finally:
        get_settings.cache_clear()
    assert result.exit_code == 0, result.output
    assert email in result.output
    assert unlocked.exit_code == 0 and "Đã mở khóa" in unlocked.output
    assert missing.exit_code == 1
    with Session(pg_engine) as session:
        user = session.exec(select(User).where(User.email == email)).one()
    assert user.failed_logins == 0


def test_ip_limit_uses_the_ip_sent_by_the_frontend(pg_engine: Engine) -> None:
    """Qua giao diện: đếm theo IP giao diện gửi kèm mã bí mật; gọi thẳng API không giả được."""
    secret = "m" * 40
    settings = SETTINGS.model_copy(
        update={
            "login_ip_max_failures": 2,
            "trusted_proxy_hops": 1,
            "trusted_proxy_secret": SecretStr(secret),
        }
    )
    email = _create_user(pg_engine)
    right = {"email": email, "password": PASSWORD}
    wrong = {"email": email, "password": "sai-mat-khau-roi"}

    def via_frontend(ip: str) -> dict[str, str]:
        # X-Forwarded-For: Cloud Run thêm IP của giao diện — mọi người dùng như nhau
        return {"X-Forwarded-For": "35.0.0.9", "X-LCA-Client-IP": ip, "X-LCA-Proxy-Secret": secret}

    with TestClient(create_app(FakeEmbedder, settings=settings, engine=pg_engine)) as client:
        for _ in range(2):
            assert (
                client.post("/auth/login", json=wrong, headers=via_frontend("6.6.6.6")).status_code
                == 401
            )
        assert (
            client.post("/auth/login", json=right, headers=via_frontend("6.6.6.6")).status_code
            == 429
        )
        # Người dùng khác cùng đi qua giao diện không bị chặn lây
        assert (
            client.post("/auth/login", json=right, headers=via_frontend("7.7.7.7")).status_code
            == 200
        )
        # Gọi thẳng API kèm IP tự điền nhưng sai mã → vẫn bị đếm theo IP thật (35.0.0.9 ở đây)
        spoof = {
            "X-Forwarded-For": "6.6.6.6",
            "X-LCA-Client-IP": "8.8.8.8",
            "X-LCA-Proxy-Secret": "x" * 40,
        }
        assert client.post("/auth/login", json=right, headers=spoof).status_code == 429


def test_trusted_proxy_secret_must_be_long() -> None:
    with pytest.raises(ValueError, match="at least 32"):
        Settings(trusted_proxy_secret="ngan-qua")
