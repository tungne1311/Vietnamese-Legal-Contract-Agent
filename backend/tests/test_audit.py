"""Xem nhật ký (việc 4.4) — docs/audit.md.

Câu mô tả không cần cơ sở dữ liệu; phần API dùng database tạm (tests/review_env.py), không có
server thì tự bỏ qua.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from review_env import Env, bearer, review_env
from sqlalchemy import Engine
from sqlmodel import Session, col, select

from legal_agent import audit
from legal_agent.db.models import AuditLog, Contract, ContractVersion, ReviewRun
from legal_agent.review import runs

TITLES = {"CH-12": "Phạt vi phạm"}


@pytest.mark.parametrize(
    ("action", "details", "summary"),
    [
        (
            "upload",
            {"version_no": 1, "mime_type": "application/pdf", "size_bytes": 245760},
            "Tải lên phiên bản 1 (PDF, 240 KB)",
        ),
        (
            "upload",
            {"version_no": 1, "read_status": "can_dong_y_ocr"},
            "Tải lên phiên bản 1; bản scan, chờ đồng ý gửi OCR",
        ),
        (
            "dong_y_ocr",
            {"version_no": 1, "so_trang": 3, "gui_toi": "Google Document AI (us)"},
            "Đồng ý gửi bản scan phiên bản 1 (3 trang) tới Google Document AI (us)",
        ),
        (
            "ra_soat",
            {"version_no": 2, "x_la_ben": "B"},
            "Bắt đầu rà soát phiên bản 2; chỉ định Tập đoàn X là Bên B",
        ),
        (
            "ra_soat_xong",
            {"de_xuat": 7, "can_xem_xet": 2, "chi_phi_usd": 0.25},
            "Rà soát xong: 7 rủi ro, 2 cần xem xét, chi phí 0,25 US$",
        ),
        (
            "ra_soat_xong",
            {"de_xuat": 0, "can_xem_xet": 0, "chi_phi_usd": None},
            "Rà soát xong: 0 rủi ro, 0 cần xem xét",
        ),
        (
            "ra_soat_xong",
            {"de_xuat": 3, "can_xem_xet": 0, "cau_nghi_cai_lenh": 2},
            "Rà soát xong: 3 rủi ro, 0 cần xem xét; 2 câu nghi cài lệnh cho AI",
        ),
        (
            "ra_soat_xong",
            {"de_xuat": 3, "trai_luat": 1, "can_xem_xet": 2},
            "Rà soát xong: 3 rủi ro (1 trái luật), 2 cần xem xét",
        ),
        (
            "ra_soat_loi",
            {"ly_do": "qua_han"},
            "Rà soát bị dừng giữa chừng (máy chủ khởi động lại hoặc chạy quá 60 phút)",
        ),
        (
            "quyet_dinh",
            {"item": "CH-12", "action": "chap_nhan"},
            "Chấp nhận đề xuất CH-12 (Phạt vi phạm)",
        ),
        ("quyet_dinh", {"item": "CH-99", "action": "tu_choi"}, "Từ chối đề xuất CH-99"),
        (
            "quyet_dinh",
            {"item": "CH-99", "action": "tu_choi", "trai_luat": True},
            "Từ chối đề xuất CH-99 — cảnh báo trái luật",
        ),
        (
            "quyet_dinh",
            {"item": "CH-12", "action": "sua_chap_nhan"},
            "Sửa rồi chấp nhận đề xuất CH-12 (Phạt vi phạm)",
        ),
        ("trinh", {"version_no": 1, "from": "da_ra_soat"}, "Trình trưởng phòng phiên bản 1"),
        ("trinh", {"version_no": 1, "from": "tra_lai"}, "Trình lại trưởng phòng phiên bản 1"),
        ("tra_lai", {"version_no": 1}, "Trả lại cho chuyên viên phiên bản 1"),
        (
            "ap_dung",
            {"version_no": 2, "da_ap_dung": 3, "chua_ap_dung": 1},
            "Tạo bản đã duyệt phiên bản 2: 3 thay đổi đã áp dụng, 1 cần sửa tay",
        ),
        ("dang_nhap_sai", {"ly_do": "sai_mat_khau", "lan": 2}, "Đăng nhập sai mật khẩu (lần 2)"),
        (
            "dang_nhap_sai",
            {"ly_do": "khong_co_tai_khoan"},
            "Đăng nhập sai: email không có tài khoản",
        ),
        ("khoa_tai_khoan", {"phut": 15}, "Khóa tài khoản 15 phút do đăng nhập sai nhiều lần"),
        ("tao_tai_khoan", {"role": "truong_phong"}, "Tạo tài khoản (trưởng phòng)"),
        (
            "xoa_hop_dong",
            {"so_phien_ban": 2, "trang_thai": "da_duyet"},
            "Xóa hợp đồng theo yêu cầu (2 phiên bản cùng file)",
        ),
        ("hanh_dong_moi", {}, "hanh_dong_moi"),  # mã chưa biết: hiện nguyên mã, không lỗi
        ("duyet", {}, "Duyệt hợp đồng"),  # dòng cũ thiếu trường: bỏ phần đó
    ],
)
def test_summary(action: str, details: dict, summary: str) -> None:
    assert audit.describe(action, details, TITLES) == summary


# --- API --------------------------------------------------------------------------------------


@pytest.fixture
def env(pg_engine: Engine, tmp_path: Path) -> Iterator[Env]:
    with review_env(pg_engine, tmp_path) as env:
        yield env


def _contract_log(env: Env, token: str, contract_id: int, **params):
    return env.client.get(f"/contracts/{contract_id}/audit", headers=bearer(token), params=params)


def _all_log(env: Env, token: str, **params):
    return env.client.get("/audit", headers=bearer(token), params=params)


def test_contract_log_from_review_to_approval(env: Env) -> None:
    owner_id, token = env.user()
    manager_id, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    for finding in seeded.findings:
        assert env.decide(token, finding, action="chap_nhan").status_code == 201
    body = {"action": "trinh"}
    assert (
        env.client.post(
            f"/contracts/{seeded.contract_id}/approvals", headers=bearer(token), json=body
        ).status_code
        == 201
    )
    body = {"action": "duyet"}
    assert (
        env.client.post(
            f"/contracts/{seeded.contract_id}/approvals", headers=bearer(manager), json=body
        ).status_code
        == 201
    )

    response = _contract_log(env, token, seeded.contract_id)
    assert response.status_code == 200
    page = response.json()
    assert page["next_before"] is None
    entries = page["entries"]
    # Mới nhất trước; ai làm, làm gì
    assert [(e["action"], e["actor_name"]) for e in entries] == [
        ("ap_dung", "Người truong_phong"),
        ("duyet", "Người truong_phong"),
        ("trinh", "Người chuyen_vien"),
        ("quyet_dinh", "Người chuyen_vien"),
        ("quyet_dinh", "Người chuyen_vien"),
        ("quyet_dinh", "Người chuyen_vien"),
    ]
    assert [e["id"] for e in entries] == sorted((e["id"] for e in entries), reverse=True)
    first = entries[-1]
    assert first["summary"] == "Chấp nhận đề xuất CH-01 (Thông tin các bên và thẩm quyền ký)"
    assert first["action_label"] == "Quyết định" and first["group"] == "hop_dong"
    assert first["actor_kind"] == "nguoi_dung" and first["actor_id"] == owner_id
    assert first["contract_id"] == seeded.contract_id
    assert first["contract_title"] == "Hợp đồng thử"
    assert first["details"]["finding_id"] == seeded.findings[0]
    assert entries[0]["summary"].startswith("Tạo bản đã duyệt phiên bản 2: ")
    assert entries[1]["summary"] == "Duyệt hợp đồng phiên bản 1"

    # Trưởng phòng thấy cùng nhật ký ở trang chung, lọc theo hợp đồng
    shared = _all_log(env, manager, contract_id=seeded.contract_id).json()["entries"]
    assert [e["id"] for e in shared] == [e["id"] for e in entries]
    # … hoặc theo người làm
    by_manager = _all_log(env, manager, actor_id=manager_id).json()["entries"]
    assert {e["action"] for e in by_manager} == {"ap_dung", "duyet", "dang_nhap"}


def test_who_can_see_the_log(env: Env) -> None:
    owner_id, token = env.user()
    _, other = env.user()
    seeded = env.seed(owner_id)

    # Chuyên viên khác không thấy hợp đồng → không thấy nhật ký (404, không lộ là có hay không)
    assert _contract_log(env, other, seeded.contract_id).status_code == 404
    assert _contract_log(env, token, 10**9).status_code == 404
    # Trang nhật ký chung chỉ cho trưởng phòng
    forbidden = _all_log(env, token)
    assert forbidden.status_code == 403
    assert env.client.get("/audit").status_code == 401
    assert env.client.get(f"/contracts/{seeded.contract_id}/audit").status_code == 401


def test_log_is_read_only_through_the_api(env: Env) -> None:
    owner_id, token = env.user()
    _, manager = env.user("truong_phong")
    seeded = env.seed(owner_id)
    for method in ("put", "patch", "delete", "post"):
        for path, auth in (("/audit", manager), (f"/contracts/{seeded.contract_id}/audit", token)):
            response = env.client.request(method.upper(), path, headers=bearer(auth), json={})
            assert response.status_code == 405, (method, path)


def test_account_events_and_who_did_them(env: Env) -> None:
    user_id, token = (
        env.user()
    )  # tạo bằng auth.create_user (như lệnh `legal-agent users`), rồi đăng nhập
    _, manager = env.user("truong_phong")
    env.client.post("/auth/logout", headers=bearer(token))

    accounts = _all_log(env, manager, group="tai_khoan").json()["entries"]
    mine = [e for e in accounts if e["user_id"] == user_id]
    assert [(e["action"], e["actor_kind"]) for e in mine] == [
        ("dang_xuat", "nguoi_dung"),
        ("dang_nhap", "nguoi_dung"),
        ("tao_tai_khoan", "quan_tri"),
    ]
    created = mine[-1]
    assert created["actor_name"] is None and created["user_name"] == "Người chuyen_vien"
    assert created["summary"] == "Tạo tài khoản (chuyên viên)"
    assert all(e["group"] == "tai_khoan" and e["contract_id"] is None for e in accounts)

    # Đăng nhập bằng email không có tài khoản: không biết là ai
    env.client.post("/auth/token", data={"username": "khong-co@x.example", "password": "sai"})
    latest = _all_log(env, manager, group="tai_khoan", limit=1).json()["entries"][0]
    assert latest["action"] == "dang_nhap_sai" and latest["actor_kind"] == "khong_ro"
    assert latest["summary"] == "Đăng nhập sai: email không có tài khoản"
    assert latest["user_id"] is None

    contracts = _all_log(env, manager, group="hop_dong").json()["entries"]
    assert all(e["group"] == "hop_dong" for e in contracts)


def test_pages_newest_first(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    for finding in seeded.findings:
        assert env.decide(token, finding, action="tu_choi", reason="Không cần").status_code == 201

    first = _contract_log(env, token, seeded.contract_id, limit=2).json()
    assert len(first["entries"]) == 2 and first["next_before"] == first["entries"][-1]["id"]
    second = _contract_log(
        env, token, seeded.contract_id, limit=2, before=first["next_before"]
    ).json()
    assert len(second["entries"]) == 1 and second["next_before"] is None
    ids = [e["id"] for e in first["entries"] + second["entries"]]
    assert ids == sorted(ids, reverse=True) and len(set(ids)) == 3

    assert _contract_log(env, token, seeded.contract_id, limit=0).status_code == 422
    assert _contract_log(env, token, seeded.contract_id, limit=201).status_code == 422


def test_log_outlives_deleted_contract(env: Env) -> None:
    _, manager = env.user("truong_phong")
    gone = 10**9  # hợp đồng đã bị xóa theo yêu cầu: nhật ký còn, không còn tiêu đề
    with Session(env.engine) as session:
        session.add(AuditLog(action="xoa_hop_dong", entity_type="contract", entity_id=gone))
        session.commit()
    entry = _all_log(env, manager, contract_id=gone).json()["entries"][0]
    assert entry["contract_id"] == gone and entry["contract_title"] is None
    assert entry["summary"] == "Xóa hợp đồng theo yêu cầu" and entry["actor_kind"] == "he_thong"


def test_stale_run_and_chosen_party_are_logged(env: Env) -> None:
    owner_id, token = env.user()
    seeded = env.seed(owner_id)
    with Session(env.engine) as session:
        contract = session.get_one(Contract, seeded.contract_id)
        version = session.get_one(ContractVersion, seeded.version_id)
        run = runs.start_run(
            session, contract, version, owner_id, llm_model=None, llm_effort=None, x_party="B"
        )
        run_id = run.id
        run.heartbeat_at = datetime.now(UTC) - timedelta(minutes=6)  # máy chủ tắt giữa chừng
        session.add(run)
        session.commit()
        assert runs.expire_stale_runs(session) == 1
        session.commit()
        assert session.get_one(ReviewRun, run_id).status == "loi"
        rows = session.exec(
            select(AuditLog)
            .where(AuditLog.entity_type == "contract", AuditLog.entity_id == seeded.contract_id)
            .order_by(col(AuditLog.id))
        ).all()
    assert [(r.action, r.actor_id, r.details) for r in rows] == [
        ("ra_soat", owner_id, {"version_no": 1, "run_id": run_id, "x_la_ben": "B"}),
        ("ra_soat_loi", None, {"run_id": run_id, "ly_do": "qua_han"}),
    ]
    entries = _contract_log(env, token, seeded.contract_id).json()["entries"]
    assert entries[0]["actor_kind"] == "he_thong" and entries[0]["actor_name"] is None
    assert entries[1]["summary"] == "Bắt đầu rà soát phiên bản 1; chỉ định Tập đoàn X là Bên B"
