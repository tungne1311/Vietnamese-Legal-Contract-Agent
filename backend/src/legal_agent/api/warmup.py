"""Nạp mô hình nhúng và bộ công cụ rà soát trong luồng nền (việc 2.4).

Trước đây máy chủ chỉ nhận request sau khi nạp xong mô hình (~30–44 giây trên Cloud Run). Giờ máy
chủ trả lời ngay: đăng nhập, upload, xem hợp đồng không phải chờ; chỉ rà soát và /health/embedding
chờ mô hình.
"""

import logging
import threading
import time
from collections.abc import Callable

from legal_agent.config import Settings
from legal_agent.retrieval import Embedder
from legal_agent.review.service import ReviewToolkit

logger = logging.getLogger("uvicorn.error")

ToolkitLoader = Callable[[Settings, Embedder], ReviewToolkit]


class NotReady(Exception):
    """Mô hình chưa nạp xong (hoặc nạp lỗi)."""


class Warmup:
    def __init__(
        self,
        load_embedder: Callable[[], Embedder],
        load_toolkit: ToolkitLoader | None,
        settings: Settings,
        *,
        process_started: float,
    ) -> None:
        self._load_embedder = load_embedder
        self._load_toolkit = load_toolkit
        self._settings = settings
        self._process_started = process_started
        self._embedder_done = threading.Event()
        self._all_done = threading.Event()
        self.embedder: Embedder | None = None
        self.toolkit: ReviewToolkit | None = None
        self.error: BaseException | None = None
        self.model_load_seconds: float | None = None
        self.toolkit_seconds: float | None = None
        self.startup_seconds: float | None = None

    @property
    def status(self) -> str:
        if self.error is not None:
            return "loi"
        return "san_sang" if self._all_done.is_set() else "dang_khoi_dong"

    @property
    def reviews_enabled(self) -> bool:
        return self._load_toolkit is not None

    def start(self) -> None:
        threading.Thread(target=self._run, name="warmup", daemon=True).start()

    def _run(self) -> None:
        try:
            started = time.monotonic()
            embedder = self._load_embedder()
            embedder.embed(["khởi động"])  # lần nhúng đầu chậm hơn: làm trước khi có request
            self.embedder = embedder
            self.model_load_seconds = round(time.monotonic() - started, 2)
            self._embedder_done.set()
            if self._load_toolkit is not None:
                started = time.monotonic()
                self.toolkit = self._load_toolkit(self._settings, embedder)
                self.toolkit_seconds = round(time.monotonic() - started, 2)
            self.startup_seconds = round(time.monotonic() - self._process_started, 2)
            logger.info(
                "Sẵn sàng: nạp mô hình %.1f s, bộ công cụ rà soát %s s, từ lúc khởi động %.1f s",
                self.model_load_seconds,
                self.toolkit_seconds,
                self.startup_seconds,
            )
        except Exception as exc:  # thiếu file dữ liệu, hết RAM… — báo qua /health
            self.error = exc
            logger.exception("Nạp mô hình / bộ công cụ rà soát lỗi")
        finally:
            self._embedder_done.set()
            self._all_done.set()

    def wait(self, timeout: float | None) -> bool:
        """Chờ nạp xong (thành công hay lỗi). False nếu hết thời gian chờ."""
        return self._all_done.wait(timeout)

    def wait_embedder(self, timeout: float | None) -> Embedder:
        self._embedder_done.wait(timeout)
        if self.embedder is None:
            raise NotReady("Mô hình nhúng chưa sẵn sàng")
        return self.embedder

    def wait_toolkit(self, timeout: float | None) -> ReviewToolkit:
        self._all_done.wait(timeout)
        if self.toolkit is None:
            raise NotReady("Bộ công cụ rà soát chưa sẵn sàng")
        return self.toolkit

    def toolkit_ready(self) -> bool:
        return self.toolkit is not None
