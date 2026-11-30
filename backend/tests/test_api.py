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


# --- OpenAPI: nguồn sinh kiểu TypeScript cho giao diện (việc 2.8, docs/api-client.md) ---------


def test_openapi_file_is_up_to_date():
    """backend/openapi.json (đã commit) phải khớp với code — đổi API mà quên xuất lại thì đỏ."""
    from legal_agent.api.main import OPENAPI_PATH, openapi_document

    assert OPENAPI_PATH.read_text(encoding="utf-8") == openapi_document(), (
        "backend/openapi.json đã cũ — chạy: legal-agent openapi, rồi npm run gen:api (frontend/)"
    )


def test_operation_ids_are_short_and_unique():
    spec = create_app(FakeEmbedder).openapi()
    ids = [op["operationId"] for path in spec["paths"].values() for op in path.values()]
    assert len(ids) == len(set(ids))
    assert "upload_contract" in ids and "run_review" in ids
    assert all(op.isidentifier() and not op.endswith(("_get", "_post")) for op in ids)


def test_review_events_are_described_in_openapi():
    spec = create_app(FakeEmbedder).openapi()
    review = spec["paths"]["/contracts/{contract_id}/versions/{version_no}/reviews"]["post"]
    stream = review["responses"]["200"]["content"]["text/event-stream"]["itemSchema"]
    data = stream["properties"]["data"]["contentSchema"]
    assert data["discriminator"]["mapping"] == {
        "run": "#/components/schemas/RunEvent",
        "step": "#/components/schemas/StepEvent",
        "done": "#/components/schemas/DoneEvent",
        "error": "#/components/schemas/ErrorEvent",
    }
    step = spec["components"]["schemas"]["StepEvent"]["properties"]["step"]
    assert "plan" in step["enum"] and "nap_mo_hinh" in step["enum"]


def test_every_graph_step_has_a_label():
    from legal_agent.review.graph import NODES
    from legal_agent.review.runs import STEP_LABELS

    # "read" chỉ chạy ở CLI (đọc file); qua API hợp đồng đã đọc sẵn khi upload
    assert set(NODES) - {"read"} <= set(STEP_LABELS)
