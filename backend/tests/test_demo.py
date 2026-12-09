"""Dữ liệu demo và kiểm tra nhanh sau deploy (việc 4.7) — docs/deploy.md.

`seed` chạy qua API thật (PostgreSQL, LLM giả); `smoke` chạy trên máy chủ giả (httpx.MockTransport)
vì cần cả giao diện Next.js.
"""

import json
import uuid

import httpx
import pytest
from fake_llm import FakeLegal, FakeLlm
from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient
from sqlmodel import Session

from legal_agent import auth
from legal_agent.api.main import create_app
from legal_agent.config import REPO_ROOT, Settings
from legal_agent.contract_reader import read_contract
from legal_agent.contracts import load_contracts
from legal_agent.demo import (
    DEMO_CONTRACTS,
    PLANTED,
    Account,
    demo_file,
    read_accounts,
    seed,
    smoke,
)
from legal_agent.knowledge import load_knowledge
from legal_agent.review import ClauseClassifier
from legal_agent.review.agent import ItemAnswer
from legal_agent.review.injection import find_suspicious
from legal_agent.review.service import ReviewToolkit
from legal_agent.storage import LocalStorage

CONTRACTS = REPO_ROOT / "data" / "contracts"
PASSWORD = "mat-khau-demo-123456"


def test_accounts_file_keeps_only_email_lines(tmp_path):
    path = tmp_path / "accounts.txt"
    path.write_text(
        "Tài khoản mẫu (mật khẩu bên dưới)\n\n"
        "cv@x.example matkhau1 chuyên viên\n"
        "tp@x.example matkhau2\n"
        "ghi chú: không phải email\n",
        encoding="utf-8",
    )
    accounts = read_accounts(path)
    assert [a.email for a in accounts] == ["cv@x.example", "tp@x.example"]
    assert "matkhau1" not in repr(accounts)  # mật khẩu không lộ khi in


def test_demo_files_come_from_synthetic_contracts_only():
    test_ids = {d.id for d in load_contracts(CONTRACTS) if d.kind == "test"}
    assert {d.doc_id for d in DEMO_CONTRACTS} <= test_ids
    assert len({d.file_name for d in DEMO_CONTRACTS}) == len(DEMO_CONTRACTS)
    assert [d.stage for d in DEMO_CONTRACTS].count("trinh") == 1


@pytest.mark.parametrize("demo", DEMO_CONTRACTS, ids=lambda d: d.doc_id)
def test_planted_line_lands_at_the_end_of_the_chosen_article(demo, tmp_path):
    (tmp_path / "hd.docx").write_bytes(demo_file(CONTRACTS, demo))
    contract = read_contract(
        tmp_path / "hd.docx",
        x_tax_codes=["0100000001", "0100000002", "0100000003", "0100000004"],
        x_name_pattern=r"(?<!\w)X(?!\w)",
    )
    found = find_suspicious(contract)
    if demo.planted_near is None:
        assert found == []
        return
    assert [(s.where, s.text) for s in found] == [(demo.planted_near, PLANTED)]
    number = demo.planted_near.split()[-1]
    article = next(a for a in contract.articles if a.number == number)
    assert article.lines[-1] == PLANTED


# --- seed: qua API thật, LLM giả -----------------------------------------------------------------


@pytest.fixture
def api(pg_engine, tmp_path):
    kb = load_knowledge(REPO_ROOT / "data" / "knowledge")
    toolkit = ReviewToolkit(
        taxonomy=kb.taxonomy,
        items=kb.checklist.items,
        classifier=ClauseClassifier(kb.taxonomy),
        legal=FakeLegal(),
        workers=2,
    )
    doc = next(d for d in load_contracts(CONTRACTS) if d.id == "HD-DV-03")
    ch23 = next(e for e in doc.expected if e.item == "CH-23")
    answer = ItemAnswer(item="CH-23", reasoning="Chỉ Bên B.", quote=ch23.quote, answer="co")
    app = create_app(
        FakeEmbedder,
        settings=Settings(session_cookie_secure=False, review_max_concurrent=2),
        engine=pg_engine,
        storage=LocalStorage(tmp_path / "files"),
        load_toolkit=lambda s, e: toolkit,
        llm_factory=lambda: FakeLlm({(ch23.article, "CH-23"): answer}),
    )
    with TestClient(app) as client:
        assert app.state.warmup.wait(10)
        yield client, pg_engine


def _accounts(engine, path):
    lines = []
    with Session(engine) as session:
        for role in ("truong_phong", "chuyen_vien"):
            email = f"{role}-{uuid.uuid4().hex[:8]}@x.example"
            auth.create_user(
                session, email=email, full_name=f"Demo {role}", role=role, password=PASSWORD
            )
            lines.append(f"{email} {PASSWORD}")
        session.commit()
    path.write_text("\n".join(["Tài khoản demo", *lines]), encoding="utf-8")
    return read_accounts(path)


def test_seed_builds_each_demo_stage_once(api, tmp_path):
    client, engine = api
    accounts = _accounts(engine, tmp_path / "accounts.txt")
    messages: list[str] = []
    created = seed(client, accounts, CONTRACTS, say=messages.append)
    assert len(created) == len(DEMO_CONTRACTS)

    token = client.post(
        "/auth/token", data={"username": accounts[1].email, "password": PASSWORD}
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    listed = {
        c["latest_version"]["file_name"]: c
        for c in client.get("/contracts", headers=headers).json()
    }
    by_stage = {d.stage: listed[d.file_name] for d in DEMO_CONTRACTS if d.planted_near is None}
    assert by_stage["trinh"]["status"] == "da_trinh"
    assert by_stage["trinh"]["latest_review"]["decided_count"] > 0
    assert by_stage["ra_soat"]["status"] == "dang_ra_soat"
    assert by_stage["ra_soat"]["latest_review"]["status"] == "xong"
    assert by_stage["tai_len"]["latest_review"] is None
    planted = next(d for d in DEMO_CONTRACTS if d.planted_near)
    run = listed[planted.file_name]["latest_review"]["id"]
    detail = client.get(f"/reviews/{run}", headers=headers).json()
    assert [s["where"] for s in detail["suspicious"]] == [planted.planted_near]

    # chạy lại: không tạo trùng
    again: list[str] = []
    assert seed(client, accounts, CONTRACTS, say=again.append) == []
    assert all("đã có, bỏ qua" in m for m in again) and len(again) == len(DEMO_CONTRACTS)
    # mọi phiên đăng nhập của seed đã được thu hồi; không in mật khẩu
    assert PASSWORD not in "\n".join(messages + again)


# --- smoke: máy chủ giả ------------------------------------------------------------------------


class FakeSite:
    """Giao diện + API giả, đủ để chạy các bước của `smoke`."""

    def __init__(self, *, audit_leak: bool = False, warmup_polls: int = 0) -> None:
        self.audit_leak = audit_leak  # lỗi phân quyền giả: chuyên viên đọc được nhật ký
        self.warmup_polls = warmup_polls
        self.sessions: dict[str, str] = {}  # cookie → vai trò
        self.roles = {"cv@x.example": "chuyen_vien", "tp@x.example": "truong_phong"}

    def api(self, request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/health"
        if self.warmup_polls:
            self.warmup_polls -= 1
            return httpx.Response(200, json={"status": "dang_khoi_dong", "reviews_ready": False})
        body = {"status": "san_sang", "reviews_ready": True, "embedding_model": "m"}
        return httpx.Response(200, json=body)

    def web(self, request: httpx.Request) -> httpx.Response:
        path, method = request.url.path, request.method
        if path == "/login":
            return httpx.Response(
                200,
                headers={
                    "x-frame-options": "DENY",
                    "x-content-type-options": "nosniff",
                    "content-security-policy": "frame-ancestors 'none'",
                },
            )
        if (
            method == "POST"
            and request.headers.get("origin", "http://web.test") != "http://web.test"
        ):
            return httpx.Response(403, json={"detail": "Yêu cầu gửi từ trang web khác bị chặn."})
        if path == "/api/auth/login":
            email = json.loads(request.content)["email"]
            if email not in self.roles:
                return httpx.Response(401, json={"detail": "sai"})
            cookie = uuid.uuid4().hex
            self.sessions[cookie] = self.roles[email]
            return httpx.Response(
                200, json={"role": self.roles[email]}, headers={"set-cookie": f"s={cookie}; Path=/"}
            )
        role = self.sessions.get(request.headers.get("cookie", "").removeprefix("s="))
        if role is None:
            return httpx.Response(401, json={"detail": "Chưa đăng nhập"})
        if path == "/api/auth/logout":
            self.sessions.pop(request.headers["cookie"].removeprefix("s="))
            return httpx.Response(204)
        if path == "/api/contracts":
            summary = {
                "id": 7,
                "latest_version": {"version_no": 1},
                "latest_review": {"id": 3, "status": "xong"},
            }
            return httpx.Response(200, json=[summary])
        if path == "/api/reviews/3":
            return httpx.Response(200, json={"findings": [{}, {}], "suspicious": []})
        if path == "/api/contracts/7/versions/1/content":
            return httpx.Response(200, json={"articles": [{}] * 20})
        if path == "/api/audit":
            allowed = role == "truong_phong" or self.audit_leak
            return httpx.Response(200 if allowed else 403, json=[])
        return httpx.Response(404)


def _smoke(site: FakeSite, pauses: list[float] | None = None):
    def new_web():
        return httpx.Client(base_url="http://web.test", transport=httpx.MockTransport(site.web))

    api = httpx.Client(base_url="http://api.test", transport=httpx.MockTransport(site.api))
    accounts = [Account("cv@x.example", "p1"), Account("tp@x.example", "p2")]
    return smoke(new_web, api, accounts, sleep=(pauses if pauses is not None else []).append)


def test_smoke_passes_on_a_healthy_deploy():
    pauses: list[float] = []
    checks = _smoke(FakeSite(warmup_polls=2), pauses)
    assert [c.ok for c in checks] == [True] * len(checks), [c for c in checks if not c.ok]
    assert pauses == [5, 5]  # đợi máy chủ khởi động xong
    detail = {c.name: c.detail for c in checks}
    assert detail["Kết quả rà soát và toàn văn"] == "2 đề xuất, 20 Điều"
    assert detail["Đăng xuất thu hồi phiên"] == "2 phiên đã thu hồi"


def test_smoke_reports_each_failure_and_keeps_going():
    checks = _smoke(FakeSite(audit_leak=True))
    failed = [c.name for c in checks if not c.ok]
    assert failed == ["Nhật ký và phân quyền"]
    assert checks[-1].name == "Đăng xuất thu hồi phiên" and checks[-1].ok
