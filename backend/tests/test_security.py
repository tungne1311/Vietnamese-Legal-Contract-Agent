"""Bảo mật (việc 4.5) — docs/security.md: header bảo mật, CORS, lỗi không lường trước không lộ nội
dung vào log, giới hạn tần suất theo tài khoản, xóa hợp đồng theo yêu cầu, khóa bí mật.

Phần cần cơ sở dữ liệu dùng database tạm (tests/review_env.py); không có server thì tự bỏ qua.
"""

import logging
import shutil
import subprocess
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from review_env import Env, Seeded, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, col, func, select

from legal_agent.api.security import SERVER_ERROR
from legal_agent.config import REPO_ROOT, Settings
from legal_agent.db import models as m
from legal_agent.db.models import DOCX_MIME
from legal_agent.storage import LocalStorage, StorageError

CLAUSE = "Bên B chịu phạt 8% giá trị hợp đồng nếu giao hàng chậm"  # "nội dung hợp đồng"


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


# --- Header, CORS ----------------------------------------------------------------------------


def test_security_headers_and_no_caching(env: Env) -> None:
    _, token = env.user()
    for response in (
        env.client.get("/auth/me", headers=bearer(token)),
        env.client.get("/contracts"),  # 401 cũng có
        env.client.get("/contracts/999999", headers=bearer(token)),  # 404
    ):
        assert response.headers["x-content-type-options"] == "nosniff"
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
        # nội dung hợp đồng không được lưu ở trình duyệt / proxy
        assert response.headers["cache-control"] == "no-store"


def test_no_cors_unless_configured(env: Env, pg_engine: Engine, tmp_path: Path) -> None:
    preflight = {"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"}
    assert (
        "access-control-allow-origin"
        not in env.client.options("/contracts", headers=preflight).headers
    )
    plain = env.client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in plain.headers

    with review_env(pg_engine, tmp_path, cors_origins=["https://app.example"]) as configured:
        allowed = configured.client.options(
            "/contracts", headers=preflight | {"Origin": "https://app.example"}
        )
        assert allowed.headers["access-control-allow-origin"] == "https://app.example"
        assert allowed.headers["access-control-allow-credentials"] == "true"
        other = configured.client.options("/contracts", headers=preflight)
        assert "access-control-allow-origin" not in other.headers


# --- Lỗi không lường trước --------------------------------------------------------------------


def test_unexpected_error_logs_type_and_place_not_message(
    env: Env, caplog: pytest.LogCaptureFixture
) -> None:
    app = env.client.app

    @app.get("/thu-loi")  # type: ignore[attr-defined]
    def broken() -> None:
        try:
            raise KeyError(CLAUSE)
        except KeyError as exc:
            raise ValueError(f"Không đọc được: {CLAUSE}") from exc

    with caplog.at_level(logging.DEBUG):
        response = env.client.get("/thu-loi?q=bi-mat")
    assert response.status_code == 500
    assert response.json() == {"detail": SERVER_ERROR}
    assert response.headers["x-content-type-options"] == "nosniff"
    # log của máy chủ (bỏ log của chính client test, vốn in cả URL)
    server = [r for r in caplog.records if not r.name.startswith(("httpx", "httpcore"))]
    logged = "\n".join(r.getMessage() + (r.exc_text or "") for r in server)
    assert "GET /thu-loi: builtins.ValueError tại test_security.py:" in logged
    assert "do builtins.KeyError" in logged  # lỗi gốc: chỉ loại
    assert "phạt 8%" not in logged and "bi-mat" not in logged


# --- Giới hạn tần suất ------------------------------------------------------------------------


def test_requests_per_minute_per_account(pg_engine: Engine, tmp_path: Path) -> None:
    with review_env(pg_engine, tmp_path, rate_requests_per_minute=3) as env:
        _, token = env.user()
        _, other = env.user()
        for _ in range(3):
            assert env.client.get("/auth/me", headers=bearer(token)).status_code == 200
        blocked = env.client.get("/auth/me", headers=bearer(token))
        assert blocked.status_code == 429
        assert 0 < int(blocked.headers["retry-after"]) <= 60
        assert blocked.json()["detail"].startswith(
            "Gửi quá nhiều yêu cầu trong một phút. Thử lại sau"
        )
        # Đếm theo tài khoản: người khác (kể cả cùng IP) không bị ảnh hưởng
        assert env.client.get("/auth/me", headers=bearer(other)).status_code == 200
        assert env.client.get("/health").status_code == 200  # không cần đăng nhập: không đếm


def test_costly_actions_per_hour(pg_engine: Engine, tmp_path: Path) -> None:
    limits = {"rate_uploads_per_hour": 1, "rate_reviews_per_hour": 1, "rate_ocr_per_hour": 1}
    with review_env(pg_engine, tmp_path, **limits) as env:
        owner_id, token = env.user()
        seeded = env.seed(owner_id)
        base = f"/contracts/{seeded.contract_id}/versions/1"
        calls = {
            "tải hợp đồng lên": lambda t: env.client.post(
                "/contracts", headers=bearer(t), files={"file": ("a.txt", b"x")}
            ),
            "rà soát": lambda t: env.client.post(f"{base}/reviews", headers=bearer(t)),
            "gửi bản scan đi đọc": lambda t: env.client.post(f"{base}/ocr", headers=bearer(t)),
        }
        for name, call in calls.items():
            assert call(token).status_code != 429  # lần đầu: bị từ chối vì lý do khác cũng đếm
            again = call(token)
            assert again.status_code == 429, name
            assert f"Bạn đã {name} quá nhiều lần trong một giờ." in again.json()["detail"]
            assert int(again.headers["retry-after"]) > 60
        _, other = env.user()
        assert calls["tải hợp đồng lên"](other).status_code != 429


# --- Xóa hợp đồng theo yêu cầu ----------------------------------------------------------------


def _storage(env: Env) -> LocalStorage:
    return env.client.app.state.storage  # type: ignore[attr-defined]


def _keys(env: Env, contract_id: int) -> list[str]:
    with Session(env.engine) as session:
        return list(
            session.exec(
                select(m.ContractVersion.storage_key)
                .where(m.ContractVersion.contract_id == contract_id)
                .order_by(col(m.ContractVersion.version_no))
            ).all()
        )


def _seed_with_file(env: Env, owner_id: int) -> Seeded:
    seeded = env.seed(owner_id)
    _storage(env).save(_keys(env, seeded.contract_id)[0], b"file goc", DOCX_MIME)
    return seeded


def _contract_rows(env: Env, seeded: Seeded) -> dict[str, int]:
    with Session(env.engine) as session:

        def count(column, value) -> int:
            return session.exec(select(func.count()).where(col(column) == value)).one()

        return {
            "contracts": count(m.Contract.id, seeded.contract_id),
            "contract_versions": count(m.ContractVersion.contract_id, seeded.contract_id),
            "review_runs": count(m.ReviewRun.version_id, seeded.version_id),
            "findings": count(m.Finding.run_id, seeded.run_id),
            "decisions": sum(count(m.Decision.finding_id, f) for f in seeded.findings),
            "approvals": count(m.Approval.contract_id, seeded.contract_id),
        }


def _audit_actions(env: Env, contract_id: int) -> list[tuple[str, int | None, dict]]:
    with Session(env.engine) as session:
        rows = session.exec(
            select(m.AuditLog)
            .where(m.AuditLog.entity_type == "contract", m.AuditLog.entity_id == contract_id)
            .order_by(col(m.AuditLog.id))
        ).all()
        return [(r.action, r.actor_id, r.details) for r in rows]


def test_manager_deletes_contract_with_files_and_keeps_the_log(env: Env) -> None:
    owner_id, token = env.user()
    manager_id, manager = env.user("truong_phong")
    seeded = _seed_with_file(env, owner_id)
    cid = seeded.contract_id
    for finding in seeded.findings:
        assert env.decide(token, finding, action="chap_nhan").status_code == 201
    for who, action in ((token, "trinh"), (manager, "duyet")):
        response = env.client.post(
            f"/contracts/{cid}/approvals", headers=bearer(who), json={"action": action}
        )
        assert response.status_code == 201
    keys = _keys(env, cid)
    assert len(keys) == 2  # bản tải lên + bản đã duyệt (file Word sinh ra)
    for key in keys:
        assert _storage(env).load(key)
    assert all(_contract_rows(env, seeded).values())

    # Chuyên viên không xóa được, kể cả hợp đồng của mình
    assert env.client.delete(f"/contracts/{cid}", headers=bearer(token)).status_code == 403

    response = env.client.delete(f"/contracts/{cid}", headers=bearer(manager))
    assert response.status_code == 200
    assert response.json() == {"id": cid, "versions_deleted": 2}
    for key in keys:
        with pytest.raises(StorageError):
            _storage(env).load(key)
    assert _contract_rows(env, seeded) == dict.fromkeys(_contract_rows(env, seeded), 0)
    assert env.client.get(f"/contracts/{cid}", headers=bearer(manager)).status_code == 404
    assert env.client.delete(f"/contracts/{cid}", headers=bearer(manager)).status_code == 404

    # Nhật ký còn nguyên, thêm dòng ai xóa — không có nội dung hợp đồng
    actions = _audit_actions(env, cid)
    assert [a for a, _, _ in actions][-4:] == ["trinh", "duyet", "ap_dung", "xoa_hop_dong"]
    assert actions[-1][1:] == (manager_id, {"so_phien_ban": 2, "trang_thai": "da_duyet"})
    entry = env.client.get("/audit", headers=bearer(manager), params={"contract_id": cid}).json()[
        "entries"
    ][0]
    assert entry["summary"] == "Xóa hợp đồng theo yêu cầu (2 phiên bản cùng file)"
    assert entry["contract_title"] is None and entry["actor_name"] == "Người truong_phong"


def test_cannot_delete_while_a_review_runs(env: Env) -> None:
    owner_id, _ = env.user()
    _, manager = env.user("truong_phong")
    seeded = _seed_with_file(env, owner_id)
    with Session(env.engine) as session:
        run = m.ReviewRun(version_id=seeded.version_id, started_by=owner_id)  # đang chạy
        session.add(run)
        session.commit()
        run_id = run.id

    busy = env.client.delete(f"/contracts/{seeded.contract_id}", headers=bearer(manager))
    assert busy.status_code == 409 and "đang được rà soát" in busy.json()["detail"]
    assert _contract_rows(env, seeded)["contracts"] == 1
    assert _storage(env).load(_keys(env, seeded.contract_id)[0])

    # Lần rà soát kẹt (máy chủ tắt giữa chừng: quá 5 phút không còn tín hiệu) không chặn việc xóa
    with Session(env.engine) as session:
        stale = session.get_one(m.ReviewRun, run_id)
        stale.started_at = stale.heartbeat_at = datetime.now(UTC) - timedelta(minutes=6)
        session.add(stale)
        session.commit()
    done = env.client.delete(f"/contracts/{seeded.contract_id}", headers=bearer(manager))
    assert done.status_code == 200


class _BrokenStorage(LocalStorage):
    def delete(self, key: str) -> None:
        raise StorageError("mất kết nối")


def test_storage_failure_keeps_data_and_retry_finishes(env: Env, tmp_path: Path) -> None:
    owner_id, _ = env.user()
    _, manager = env.user("truong_phong")
    seeded = _seed_with_file(env, owner_id)
    app = env.client.app
    app.state.storage = _BrokenStorage(tmp_path)  # type: ignore[attr-defined]

    failed = env.client.delete(f"/contracts/{seeded.contract_id}", headers=bearer(manager))
    assert failed.status_code == 503 and "Bấm xóa lại" in failed.json()["detail"]
    assert _contract_rows(env, seeded)["contract_versions"] == 1
    assert "xoa_hop_dong" not in [a for a, _, _ in _audit_actions(env, seeded.contract_id)]

    app.state.storage = LocalStorage(tmp_path)  # type: ignore[attr-defined]
    retried = env.client.delete(f"/contracts/{seeded.contract_id}", headers=bearer(manager))
    assert retried.status_code == 200
    assert _contract_rows(env, seeded)["contracts"] == 0


# --- Khóa bí mật, file riêng tư ---------------------------------------------------------------


def test_settings_never_print_secrets() -> None:
    secrets = ["sk-ant-bi-mat-123", "qdrant-bi-mat-456", "matkhau-db-789", "p" * 40]
    settings = Settings(
        anthropic_api_key=secrets[0],
        qdrant_api_key=secrets[1],
        database_url=f"postgresql+psycopg://u:{secrets[2]}@h/db",
        trusted_proxy_secret=secrets[3],
    )
    text = repr(settings) + str(settings) + str(settings.model_dump())
    assert not [secret for secret in secrets if secret in text]


def test_secrets_and_real_contracts_are_ignored_by_git() -> None:
    git = shutil.which("git")
    if git is None or not (REPO_ROOT / ".git").exists():
        pytest.skip("Không có git")
    private = [
        "backend/.env",
        "backend/secrets/demo-accounts.txt",
        "data/private/uploads/contracts/a.docx",
        "data/private/real/hop-dong-that.pdf",
        "frontend/.env.local",
    ]
    result = subprocess.run(
        [git, "check-ignore", "--no-index", *private],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sorted(result.stdout.split()) == sorted(private)
