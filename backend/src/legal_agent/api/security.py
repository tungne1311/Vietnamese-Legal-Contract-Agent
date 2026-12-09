"""Lớp bảo vệ chung cho mọi request (việc 4.5) — docs/security.md.

1. Header bảo mật trên mọi phản hồi. `Cache-Control: no-store` mặc định: phản hồi chứa nội dung
   hợp đồng không được lưu ở trình duyệt hay proxy (phản hồi tự đặt Cache-Control thì giữ nguyên).
2. Lỗi không lường trước: log chỉ ghi LOẠI lỗi và vị trí (file:dòng hàm), KHÔNG ghi thông điệp —
   thông điệp lỗi có thể chứa nội dung hợp đồng (vd lỗi kiểm tra dữ liệu in lại giá trị đầu vào).
   Người dùng nhận 500 với một câu chung.

Viết dạng ASGI thuần (không dùng BaseHTTPMiddleware) để không đệm luồng SSE của rà soát.
"""

import logging
import traceback
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("uvicorn.error")

SECURITY_HEADERS = {
    "x-content-type-options": "nosniff",
    "x-frame-options": "DENY",
    "referrer-policy": "no-referrer",
}
SERVER_ERROR = "Lỗi máy chủ — đã ghi lại. Thử lại sau; lặp lại thì báo quản trị."


def describe_error(exc: BaseException) -> str:
    """Ví dụ "ValueError tại contracts.py:312 upload_contract ← …" — không có thông điệp lỗi."""
    parts = []
    current: BaseException | None = exc
    while current is not None and len(parts) < 3:  # kèm lỗi gốc (raise … from …)
        frames = traceback.extract_tb(current.__traceback__)[-6:]
        where = " ← ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(frames))
        name = f"{type(current).__module__}.{type(current).__qualname__}"
        parts.append(f"{name} tại {where}" if where else name)
        current = current.__cause__ or current.__context__
    return " | do ".join(parts)


class SecurityMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                headers = MutableHeaders(scope=message)
                for name, value in SECURITY_HEADERS.items():
                    headers.setdefault(name, value)
                headers.setdefault("cache-control", "no-store")
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception as exc:
            # Đường dẫn chỉ có mã số (/contracts/12); không ghi query string
            logger.error(
                "Lỗi không lường trước ở %s %s: %s",
                scope.get("method"),
                scope.get("path"),
                describe_error(exc),
            )
            if started:  # đã gửi phần đầu phản hồi (vd luồng SSE): chỉ còn cách đóng kết nối
                return
            await JSONResponse({"detail": SERVER_ERROR}, status_code=500)(
                scope, receive, send_with_headers
            )
