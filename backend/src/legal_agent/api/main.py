"""Ứng dụng FastAPI.

Việc 2.0 (Sprint 2): khung tối giản để đo trên Cloud Run — nạp mô hình embedding (~2,3 GB) khi
khởi động và báo lại thời gian nạp, RAM đã dùng. Các API nghiệp vụ (đăng nhập, upload, rà soát…)
thêm ở các việc sau.

Chạy trên máy:  fastapi dev       (entrypoint khai báo trong pyproject.toml)
Chạy production: fastapi run --host 0.0.0.0 --port $PORT
"""

import logging
import sys
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Request
from pydantic import BaseModel

from legal_agent.config import get_settings
from legal_agent.retrieval import Embedder

logger = logging.getLogger("uvicorn.error")  # đã được uvicorn cấu hình in ra stdout (log Cloud Run)
_IMPORTED_AT = time.monotonic()  # gần với lúc tiến trình bắt đầu (trước khi nạp torch, mô hình)


class Health(BaseModel):
    status: str
    embedding_model: str
    embedding_dimension: int
    model_load_seconds: float  # nạp mô hình (kể cả import torch)
    startup_seconds: float  # từ lúc nạp ứng dụng tới lúc sẵn sàng nhận request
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


def create_app(load_embedder: Callable[[], Embedder] = _load_embedder) -> FastAPI:
    """load_embedder: test truyền mô hình giả để không phải nạp 2,3 GB."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        started = time.monotonic()
        embedder = load_embedder()
        embedder.embed(["khởi động"])  # lần nhúng đầu chậm hơn: làm trước khi nhận request
        loaded = time.monotonic()
        app.state.embedder = embedder
        app.state.model_load_seconds = round(loaded - started, 2)
        app.state.startup_seconds = round(loaded - _IMPORTED_AT, 2)
        logger.info(
            "Sẵn sàng: nạp mô hình %.1f s, khởi động %.1f s, RAM đỉnh %s MB",
            app.state.model_load_seconds,
            app.state.startup_seconds,
            _peak_memory_mb(),
        )
        yield

    app = FastAPI(title="Legal Contract Agent API", version="0.1.0", lifespan=lifespan)

    def get_embedder(request: Request) -> Embedder:
        return request.app.state.embedder

    EmbedderDep = Annotated[Embedder, Depends(get_embedder)]

    @app.get("/health", tags=["vận hành"])
    def health(request: Request, embedder: EmbedderDep) -> Health:
        """Trạng thái máy chủ; không gọi mô hình."""
        return Health(
            status="ok",
            embedding_model=get_settings().embedding_model,
            embedding_dimension=embedder.dimension,
            model_load_seconds=request.app.state.model_load_seconds,
            startup_seconds=request.app.state.startup_seconds,
            peak_memory_mb=_peak_memory_mb(),
            memory_mb=_memory_mb(),
        )

    @app.get("/health/embedding", tags=["vận hành"])
    def embedding_probe(embedder: EmbedderDep) -> EmbeddingProbe:
        """Nhúng thử một câu cố định — đo tốc độ mô hình trên máy chủ."""
        started = time.monotonic()
        vectors = embedder.embed(["Bên B chịu phạt 8% giá trị phần nghĩa vụ hợp đồng bị vi phạm."])
        return EmbeddingProbe(
            dimension=int(vectors.shape[1]), seconds=round(time.monotonic() - started, 3)
        )

    return app


app = create_app()
