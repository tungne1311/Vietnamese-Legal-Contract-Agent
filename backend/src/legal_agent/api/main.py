"""Ứng dụng FastAPI.

Việc 2.0 (Sprint 2): khung tối giản để đo trên Cloud Run — nạp mô hình embedding (~2,3 GB) khi
khởi động và báo lại thời gian nạp, RAM đã dùng. Việc 2.2: đăng nhập, kiểm quyền (docs/auth.md).
Việc 2.3: upload hợp đồng (docs/upload.md). Rà soát, quyết định… thêm ở các việc sau.

Chạy trên máy:  fastapi dev       (entrypoint khai báo trong pyproject.toml)
Chạy production: fastapi run --host 0.0.0.0 --port $PORT
"""

import functools
import json
import logging
import sys
import threading
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from pydantic import BaseModel
from sqlalchemy import Engine

from legal_agent.api import (
    approvals,
    audit,
    auth,
    contracts,
    decisions,
    drafts,
    item_notes,
    library,
    reviews,
    style,
    users,
    versions,
)
from legal_agent.api.deps import current_user
from legal_agent.api.ratelimit import RateLimits, SlidingWindow
from legal_agent.api.security import SecurityMiddleware
from legal_agent.api.warmup import NotReady, ToolkitLoader, Warmup
from legal_agent.config import REPO_ROOT, Settings, get_settings
from legal_agent.contract_reader import OcrEngine
from legal_agent.contract_reader.ocr import ocr_from_settings
from legal_agent.db import make_engine
from legal_agent.llm import StructuredLlm
from legal_agent.retrieval import Embedder
from legal_agent.review.service import load_review_toolkit, make_llm
from legal_agent.storage import Storage, storage_from_settings

logger = logging.getLogger("uvicorn.error")  # đã được uvicorn cấu hình in ra stdout (log Cloud Run)
_IMPORTED_AT = time.monotonic()  # gần với lúc tiến trình bắt đầu (trước khi nạp torch, mô hình)
EMBEDDER_WAIT_SECONDS = 60  # /health/embedding chờ mô hình tối đa ngần này


class Health(BaseModel):
    status: Literal["dang_khoi_dong", "san_sang", "loi"]  # dang_khoi_dong: đang nạp mô hình
    # Loại lỗi khi status = loi, vd "QdrantUnavailableError", "TemplateStoreError". Chỉ tên loại:
    # /health công khai, chi tiết (địa chỉ dịch vụ…) chỉ ghi vào log máy chủ
    error: str | None
    reviews_ready: bool  # bộ công cụ rà soát đã nạp xong
    embedding_model: str
    embedding_dimension: int | None
    model_load_seconds: float | None  # nạp mô hình (kể cả import torch)
    toolkit_seconds: float | None  # dựng bộ công cụ rà soát (checklist, bộ xếp loại Điều…)
    startup_seconds: float | None  # từ lúc nạp ứng dụng tới lúc nạp xong mọi thứ
    peak_memory_mb: float | None  # RAM đỉnh của tiến trình (chỉ đo được trên Linux)
    memory_mb: float | None  # RAM hiện tại


class EmbeddingProbe(BaseModel):
    dimension: int
    seconds: float  # thời gian nhúng một câu khi mô hình đã nạp


def _peak_memory_mb() -> float | None:
    if sys.platform == "win32":
        return None
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # Linux: KB


def _memory_mb() -> float | None:
    try:
        with open("/proc/self/status", encoding="ascii") as status:
            for line in status:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1]) / 1024
    except OSError:
        return None
    return None


def _load_embedder() -> Embedder:
    from legal_agent.retrieval import SentenceTransformerEmbedder

    settings = get_settings()
    return SentenceTransformerEmbedder(
        settings.embedding_model,
        revision=settings.embedding_revision,
        cache_dir=settings.models_dir,
        device=settings.embedding_device,
        max_seq_length=settings.embedding_max_seq_length,
        batch_size=settings.embedding_batch_size,
    )


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(
    load_embedder: Callable[[], Embedder] = _load_embedder,
    *,
    settings: Settings | None = None,
    engine: Engine | None = None,
    storage: Storage | None = None,
    ocr_factory: Callable[[], OcrEngine | None] | None = None,
    load_toolkit: ToolkitLoader | None = None,
    llm_factory: Callable[[], StructuredLlm | None] | None = None,
) -> FastAPI:
    """Các tham số để test thay phần nặng / phần gọi ra ngoài:
    load_embedder — mô hình giả (không nạp 2,3 GB); engine — database tạm (mặc định từ
    LCA_DATABASE_URL, chưa kết nối cho tới request đầu tiên); storage — thư mục tạm; ocr_factory —
    OCR giả (mặc định Document AI theo LCA_DOCAI_*, tạo lần đầu khi có người đồng ý OCR);
    load_toolkit — bộ công cụ rà soát (None: tắt rà soát; ứng dụng thật truyền
    load_review_toolkit, đọc dữ liệu trong data/); llm_factory — LLM giả (mặc định Claude theo
    LCA_ANTHROPIC_API_KEY, mỗi lần rà soát một client)."""
    settings = settings or get_settings()
    owns_engine = engine is None
    engine = engine or make_engine(settings.database_url.get_secret_value())
    storage = storage or storage_from_settings(settings)
    ocr_factory = ocr_factory or functools.cache(lambda: ocr_from_settings(settings))
    warmup = Warmup(load_embedder, load_toolkit, settings, process_started=_IMPORTED_AT)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        warmup.start()  # nạp mô hình ở luồng nền: máy chủ nhận request ngay
        yield
        if owns_engine:
            engine.dispose()

    app = FastAPI(
        title="Legal Contract Agent API",
        version="0.1.0",
        lifespan=lifespan,
        # Mặc định mọi request tối đa 1 MiB; riêng upload hợp đồng nâng lên (api/contracts.py)
        max_body_size=1024 * 1024,
        # operationId = tên hàm ("upload_contract" thay cho "upload_contract_contracts_post") →
        # tên gọn trong OpenAPI và trong kiểu TypeScript sinh ra (docs/api-client.md)
        generate_unique_id_function=_operation_id,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.storage = storage
    app.state.ocr_factory = ocr_factory
    app.state.warmup = warmup
    app.state.llm_factory = llm_factory or (lambda: make_llm(settings))
    # Số lần rà soát chạy cùng lúc trên một máy (1 vCPU): quá thì trả 429
    app.state.review_slots = threading.BoundedSemaphore(settings.review_max_concurrent)
    # Đăng nhập sai theo địa chỉ IP (api/ratelimit.py)
    app.state.login_ip_limiter = SlidingWindow(
        settings.login_ip_max_failures, settings.login_ip_window_minutes * 60
    )
    # Giới hạn tần suất theo tài khoản (việc 4.5): api/deps.py
    app.state.rate_limits = RateLimits(settings)
    # Header bảo mật; lỗi không lường trước không ghi thông điệp vào log — api/security.py
    app.add_middleware(SecurityMiddleware)
    if settings.cors_origins:
        # Mặc định tắt: trình duyệt gọi qua /api của giao diện (cùng tên miền). Thêm sau cùng →
        # ngoài cùng, trả lời được preflight trước mọi lớp khác
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=["Authorization", "Content-Type"],
        )
    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(contracts.router)
    app.include_router(versions.router)
    app.include_router(reviews.router)
    app.include_router(decisions.router)
    app.include_router(approvals.router)
    app.include_router(library.router)
    app.include_router(item_notes.router)
    app.include_router(drafts.router)
    app.include_router(style.router)
    app.include_router(audit.router)

    def get_embedder(request: Request) -> Embedder:
        try:
            return request.app.state.warmup.wait_embedder(timeout=EMBEDDER_WAIT_SECONDS)
        except NotReady:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "Mô hình đang nạp, thử lại sau ít giây",
                headers={"Retry-After": "10"},
            ) from None

    EmbedderDep = Annotated[Embedder, Depends(get_embedder)]

    @app.get("/health", tags=["vận hành"])
    def health(request: Request) -> Health:
        """Trạng thái máy chủ; không chờ mô hình, không gọi mô hình."""
        current: Warmup = request.app.state.warmup
        return Health(
            status=current.status,
            error=type(current.error).__name__ if current.error is not None else None,
            reviews_ready=current.toolkit_ready(),
            embedding_model=settings.embedding_model,
            embedding_dimension=current.embedder.dimension if current.embedder else None,
            model_load_seconds=current.model_load_seconds,
            toolkit_seconds=current.toolkit_seconds,
            startup_seconds=current.startup_seconds,
            peak_memory_mb=_peak_memory_mb(),
            memory_mb=_memory_mb(),
        )

    @app.get("/health/embedding", tags=["vận hành"], dependencies=[Depends(current_user)])
    def embedding_probe(embedder: EmbedderDep) -> EmbeddingProbe:
        """Nhúng thử một câu cố định — đo tốc độ mô hình trên máy chủ. Cần đăng nhập (tốn CPU)."""
        started = time.monotonic()
        vectors = embedder.embed(["Bên B chịu phạt 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm."])
        return EmbeddingProbe(
            dimension=int(vectors.shape[1]), seconds=round(time.monotonic() - started, 3)
        )

    return app


app = create_app(load_toolkit=load_review_toolkit)

OPENAPI_PATH = REPO_ROOT / "backend" / "openapi.json"


def openapi_document() -> str:
    """OpenAPI của API dạng JSON — nguồn để sinh kiểu TypeScript cho giao diện (docs/api-client.md).

    Lưu ở backend/openapi.json và commit; test_api.py kiểm tra file luôn khớp với code.
    """
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n"
