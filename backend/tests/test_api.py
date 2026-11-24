"""API (việc 2.0): khởi động nạp mô hình, /health báo số đo — dùng mô hình giả, không nạp 2,3 GB."""

from fake_retrieval import FakeEmbedder
from fastapi.testclient import TestClient

from legal_agent.api.main import create_app


def test_health_reports_model_and_startup():
    loaded = []

    def load():
        loaded.append(1)
        return FakeEmbedder()

    with TestClient(create_app(load)) as client:  # lifespan chạy khi vào khối with
        assert loaded == [1]  # nạp đúng một lần, khi khởi động
        body = client.get("/health").json()
        assert body["status"] == "ok"
        assert body["embedding_dimension"] == FakeEmbedder.dimension
        assert (
            body["model_load_seconds"] >= 0
            and body["startup_seconds"] >= body["model_load_seconds"]
        )
        assert loaded == [1]  # request không nạp lại mô hình
        # nhúng thử tốn CPU → phải đăng nhập (test có đăng nhập: test_auth.py)
        assert client.get("/health/embedding").status_code == 401


def test_openapi_schema_is_generated():
    with TestClient(create_app(FakeEmbedder)) as client:
        paths = client.get("/openapi.json").json()["paths"]
    assert {"/health", "/health/embedding"} <= set(paths)
