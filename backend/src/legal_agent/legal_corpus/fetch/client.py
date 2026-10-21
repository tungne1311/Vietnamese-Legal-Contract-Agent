"""HTTP client "lịch sự" cho crawler.

- Tôn trọng robots.txt theo RFC 9309 (xem robots.py).
- Giãn cách tối thiểu giữa 2 request tới cùng một host.
- Thử lại có backoff khi lỗi mạng, 429 hoặc 5xx; tôn trọng header Retry-After.
- Khai danh tính bằng User-Agent riêng của dự án, không giả làm trình duyệt.
- Xác thực TLS bằng kho chứng chỉ của hệ điều hành (truststore): một số máy chủ nhà nước
  gửi thiếu chứng chỉ trung gian — bộ CA của certifi báo lỗi, hệ điều hành thì tự bổ sung được.
"""

import logging
import ssl
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import truststore

from legal_agent.legal_corpus.fetch.robots import RobotsRules

logger = logging.getLogger(__name__)

RETRYABLE_STATUS = frozenset({429, 500, 502, 503, 504})
MAX_RETRY_AFTER_SECONDS = 120.0


class RobotsDisallowedError(Exception):
    """robots.txt của trang không cho phép truy cập URL này."""


class PoliteClient:
    def __init__(
        self,
        user_agent: str,
        *,
        delay_seconds: float = 2.0,
        timeout_seconds: float = 60.0,
        max_retries: int = 3,
        transport: httpx.BaseTransport | None = None,  # để test thay mạng thật bằng MockTransport
    ) -> None:
        self._product_token = user_agent.split("/")[0]
        self._delay = delay_seconds
        self._max_retries = max_retries
        self._client = httpx.Client(
            headers={"User-Agent": user_agent},
            timeout=timeout_seconds,
            follow_redirects=True,
            verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
            transport=transport,
        )
        self._robots: dict[str, RobotsRules] = {}
        self._last_request_at: dict[str, float] = {}

    def __enter__(self) -> "PoliteClient":
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def get(self, url: str) -> httpx.Response:
        """GET có kiểm tra robots.txt, giãn cách và thử lại. Mã lỗi HTTP → raise."""
        rules = self._robots_for(url)
        if not rules.allows(url):
            raise RobotsDisallowedError(f"Không được phép truy cập ({rules.reason}): {url}")
        return self._send(url)

    def download(self, url: str, dest: Path) -> Path:
        """Tải về file; ghi qua file tạm để không để lại file dở dang khi lỗi."""
        content = self.get(url).content
        dest.parent.mkdir(parents=True, exist_ok=True)
        partial = dest.with_suffix(dest.suffix + ".part")
        partial.write_bytes(content)
        partial.replace(dest)
        return dest

    def _robots_for(self, url: str) -> RobotsRules:
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            try:
                response = self._send(f"{origin}/robots.txt", check_status=False)
                rules = RobotsRules.from_response(
                    response.status_code, response.text, product_token=self._product_token
                )
            except httpx.HTTPError as exc:
                logger.warning("Không tải được robots.txt của %s (%s) → coi như cấm", origin, exc)
                rules = RobotsRules.from_response(None, error=str(exc))
            self._robots[origin] = rules
        return self._robots[origin]

    def _send(self, url: str, *, check_status: bool = True) -> httpx.Response:
        attempt = 0
        while True:
            self._throttle(url)
            try:
                response = self._client.get(url)
            except httpx.TransportError as exc:
                if attempt >= self._max_retries:
                    raise
                wait = self._backoff(attempt)
                logger.warning("Lỗi mạng khi tải %s (%s), thử lại sau %.0fs", url, exc, wait)
            else:
                if response.status_code not in RETRYABLE_STATUS or attempt >= self._max_retries:
                    if check_status:
                        response.raise_for_status()
                    return response
                wait = max(self._backoff(attempt), _retry_after_seconds(response))
                logger.warning(
                    "HTTP %s khi tải %s, thử lại sau %.0fs", response.status_code, url, wait
                )
            time.sleep(wait)
            attempt += 1

    def _backoff(self, attempt: int) -> float:
        return self._delay * 2**attempt

    def _throttle(self, url: str) -> None:
        host = urlsplit(url).netloc
        wait = self._last_request_at.get(host, 0.0) + self._delay - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        self._last_request_at[host] = time.monotonic()


def _retry_after_seconds(response: httpx.Response) -> float:
    """Header Retry-After dạng số giây (dạng ngày giờ ít gặp → bỏ qua)."""
    try:
        return min(float(response.headers.get("Retry-After", 0)), MAX_RETRY_AFTER_SECONDS)
    except ValueError:
        return 0.0
