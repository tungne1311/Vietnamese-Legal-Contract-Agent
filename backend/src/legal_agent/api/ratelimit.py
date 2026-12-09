"""Giới hạn đăng nhập sai theo địa chỉ IP (việc 2.7) — docs/auth.md; giới hạn tần suất theo tài
khoản (việc 4.5) — docs/security.md.

Khóa theo tài khoản (5 lần sai → khóa 15 phút) không chặn được người thử MỘT mật khẩu trên NHIỀU
email, hay gửi liên tục để bắt máy chủ băm mật khẩu (argon2 tốn CPU) và ghi nhật ký không bao giờ
xóa. Giới hạn theo IP chặn trước khi chạm tới cơ sở dữ liệu.

Đếm trong bộ nhớ của tiến trình: Cloud Run chạy tối đa 1–2 máy nên mỗi máy tự đếm là đủ; máy khởi
động lại thì bộ đếm về 0.
"""

import hmac
import ipaddress
import math
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Literal

from fastapi import HTTPException, Request, status

from legal_agent.config import Settings

# Giao diện Next.js (Cloud Run) chuyển tiếp /api/* tới backend và cho biết IP thật của người dùng
# qua CLIENT_IP_HEADER, kèm mã bí mật dùng chung — docs/auth.md, docs/frontend.md.
CLIENT_IP_HEADER = "x-lca-client-ip"
PROXY_SECRET_HEADER = "x-lca-proxy-secret"


class SlidingWindow:
    """Đếm sự kiện theo khóa (vd địa chỉ IP) trong `window` giây gần nhất."""

    def __init__(
        self,
        limit: int,
        window_seconds: float,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_keys: int = 10_000,
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._max_keys = max_keys  # chặn bộ nhớ phình ra khi bị gửi từ rất nhiều IP
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def _prune(self, key: str, now: float) -> deque[float] | None:
        hits = self._hits.get(key)
        if hits is None:
            return None
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if not hits:
            del self._hits[key]
            return None
        return hits

    def blocked_for(self, key: str) -> int | None:
        """Số giây còn phải chờ nếu khóa này đã chạm giới hạn; None nếu chưa."""
        with self._lock:
            now = self._clock()
            hits = self._prune(key, now)
            if hits is None or len(hits) < self.limit:
                return None
            # được thử lại khi lần cũ nhất trong cửa sổ hết hạn
            return max(1, math.ceil(hits[0] + self.window - now))

    def hit(self, key: str) -> None:
        with self._lock:
            self._append(key, self._clock())

    def try_hit(self, key: str) -> int | None:
        """Đếm thêm một lần nếu chưa chạm giới hạn (kiểm tra và đếm trong cùng một lần khóa, hai
        request song song không cùng lọt). Trả số giây phải chờ nếu đã chạm; None: được làm."""
        with self._lock:
            now = self._clock()
            hits = self._prune(key, now)
            if hits is not None and len(hits) >= self.limit:
                return max(1, math.ceil(hits[0] + self.window - now))
            self._append(key, now)
            return None

    def _append(self, key: str, now: float) -> None:
        hits = self._prune(key, now)
        if hits is None:
            if len(self._hits) >= self._max_keys:
                for old in list(self._hits):  # dọn các khóa đã hết hạn
                    self._prune(old, now)
                if len(self._hits) >= self._max_keys:
                    self._hits.pop(next(iter(self._hits)))  # bỏ khóa cũ nhất
            hits = self._hits[key] = deque()
        hits.append(now)


# --- Giới hạn theo tài khoản (việc 4.5) — docs/security.md -----------------------------------

# Việc tốn tiền hoặc tốn máy: đếm riêng theo giờ
LimitedAction = Literal["tai_len", "ra_soat", "ocr"]
ACTION_NAMES: dict[LimitedAction, str] = {
    "tai_len": "tải hợp đồng lên",
    "ra_soat": "rà soát",
    "ocr": "gửi bản scan đi đọc",
}


class RateLimits:
    """Bộ đếm của một ứng dụng: mọi request của một tài khoản (theo phút) và từng việc tốn kém
    (theo giờ). Khóa là mã tài khoản, không phải IP: cả phòng có thể dùng chung một IP, còn
    giao diện gọi API từ máy chủ của nó."""

    def __init__(self, settings: Settings, *, clock: Callable[[], float] = time.monotonic) -> None:
        self.requests = SlidingWindow(settings.rate_requests_per_minute, 60, clock=clock)
        self.actions: dict[LimitedAction, SlidingWindow] = {
            "tai_len": SlidingWindow(settings.rate_uploads_per_hour, 3600, clock=clock),
            "ra_soat": SlidingWindow(settings.rate_reviews_per_hour, 3600, clock=clock),
            "ocr": SlidingWindow(settings.rate_ocr_per_hour, 3600, clock=clock),
        }


def wait_text(seconds: int) -> str:
    """Ví dụ "45 giây", "12 phút"."""
    return f"{seconds} giây" if seconds < 60 else f"{math.ceil(seconds / 60)} phút"


def too_many_requests(detail: str, wait: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        f"{detail} Thử lại sau {wait_text(wait)}.",
        headers={"Retry-After": str(wait)},
    )


def _from_trusted_proxy(request: Request, proxy_secret: str | None) -> str | None:
    """IP do giao diện gửi kèm, chỉ khi mã bí mật khớp (so sánh thời gian hằng)."""
    if not proxy_secret:
        return None
    sent = request.headers.get(PROXY_SECRET_HEADER)
    if sent is None or not hmac.compare_digest(sent.encode(), proxy_secret.encode()):
        return None
    try:
        return str(ipaddress.ip_address((request.headers.get(CLIENT_IP_HEADER) or "").strip()))
    except ValueError:
        return None


def client_ip(request: Request, trusted_proxy_hops: int, proxy_secret: str | None = None) -> str:
    """Địa chỉ IP của người dùng.

    Request do giao diện chuyển tiếp (kèm `proxy_secret` đúng) → IP giao diện ghi trong
    `x-lca-client-ip`. Giao diện đứng giữa nên X-Forwarded-For không còn phân biệt được người gọi
    qua giao diện với người gọi thẳng API và tự điền tiêu đề giả; mã bí mật thì chỉ giao diện có.

    Còn lại (gọi thẳng API, Swagger): trusted_proxy_hops = số proxy phía trước có thêm IP vào
    X-Forwarded-For. 0: không có proxy (chạy trên máy) → địa chỉ kết nối. 1: Cloud Run → phần tử
    cuối của X-Forwarded-For. Các phần tử bên trái do người gửi tự điền được nên không tin.
    """
    forwarded_by_frontend = _from_trusted_proxy(request, proxy_secret)
    if forwarded_by_frontend is not None:
        return forwarded_by_frontend
    peer = request.client.host if request.client else "unknown"
    if trusted_proxy_hops <= 0:
        return peer
    forwarded = [
        part.strip()
        for header in request.headers.getlist("x-forwarded-for")
        for part in header.split(",")
        if part.strip()
    ]
    if len(forwarded) < trusted_proxy_hops:
        return peer  # thiếu phần tử do proxy thêm vào: cấu hình sai, không tin tiêu đề
    return forwarded[-trusted_proxy_hops]
