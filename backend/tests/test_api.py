"""API (việc 2.0, 2.4): nạp mô hình ở luồng nền, /health báo số đo.

Dùng mô hình giả, không nạp 2,3 GB.
"""

import threading

from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient

from legal_agent.api.main import create_app


def test_health_answers_while_the_model_is_still_loading():
    """Máy chủ trả lời ngay khi khởi động; mô hình nạp ở luồng nền (trước đây phải chờ ~44 giây)."""
    release = threading.Event()
    loaded = []

    def slow_load():
        release.wait(5)
        loaded.append(1)
        return FakeEmbedder()

    app = create_app(slow_load, load_toolkit=lambda settings, embedder: object())
    with TestClient(app) as client:  # lifespan chạy khi vào khối with
        starting = client.get("/health").json()
        assert starting["status"] == "dang_khoi_dong" and not starting["reviews_ready"]
        assert starting["embedding_dimension"] is None and starting["model_load_seconds"] is None

        release.set()
        assert app.state.warmup.wait_toolkit(5) is not None
        ready = client.get("/health").json()
        assert ready["status"] == "san_sang" and ready["reviews_ready"]
        assert ready["embedding_dimension"] == FakeEmbedder.dimension
        assert ready["startup_seconds"] >= ready["model_load_seconds"] >= 0
        assert ready["toolkit_seconds"] >= 0
        client.get("/health")
        assert loaded == [1]  # nạp đúng một lần, request không nạp lại
        # nhúng thử tốn CPU → phải đăng nhập (test có đăng nhập: test_auth.py)
        assert client.get("/health/embedding").status_code == 401


def test_health_reports_a_failed_warmup():
    def broken():
        raise RuntimeError("hết RAM")

    app = create_app(broken)
    with TestClient(app) as client:
        assert app.state.warmup.wait(5)
        body = client.get("/health").json()
    assert body["status"] == "loi" and not body["reviews_ready"]
    assert body["error"] == "RuntimeError"  # chỉ tên loại lỗi, không có chi tiết
    assert "RAM" not in str(body)


def test_reviews_are_off_without_a_toolkit():
    app = create_app(FakeEmbedder)
    with TestClient(app) as client:
        assert app.state.warmup.wait(5)
        body = client.get("/health").json()
    assert body["status"] == "san_sang" and not body["reviews_ready"]


def test_openapi_schema_is_generated():
    with TestClient(create_app(FakeEmbedder)) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/health/embedding", "/reviews/{run_id}"} <= set(paths)
