"""Giới hạn đăng nhập sai theo IP (việc 2.7), theo tài khoản (việc 4.5): bộ đếm cửa sổ trượt, lấy IP
sau proxy."""

from starlette.requests import Request

from legal_agent.api.ratelimit import SlidingWindow, client_ip


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def test_window_blocks_after_the_limit_then_recovers() -> None:
    clock = Clock()
    window = SlidingWindow(3, 60, clock=clock)
    for _ in range(3):
        assert window.blocked_for("6.6.6.6") is None
        window.hit("6.6.6.6")
    assert window.blocked_for("6.6.6.6") == 60  # chờ tới khi lần cũ nhất hết hạn
    clock.now = 45
    assert window.blocked_for("6.6.6.6") == 15
    assert window.blocked_for("7.7.7.7") is None  # IP khác không bị ảnh hưởng
    clock.now = 60.5  # lần đầu tiên đã ra khỏi cửa sổ
    assert window.blocked_for("6.6.6.6") is None


def test_try_hit_checks_and_counts_at_once() -> None:
    clock = Clock()
    window = SlidingWindow(2, 60, clock=clock)
    assert window.try_hit("u1") is None
    clock.now = 10
    assert window.try_hit("u1") is None
    assert window.try_hit("u1") == 50  # lần bị chặn không được đếm thêm
    assert window.try_hit("u2") is None
    clock.now = 60.5
    assert window.try_hit("u1") is None


def test_window_memory_is_bounded() -> None:
    window = SlidingWindow(5, 60, clock=Clock(), max_keys=3)
    for n in range(10):
        window.hit(f"10.0.0.{n}")
    assert len(window._hits) <= 3


def _request(peer: str, *forwarded: str, extra: dict[str, str] | None = None) -> Request:
    headers = [(b"x-forwarded-for", value.encode()) for value in forwarded]
    headers += [(name.encode(), value.encode()) for name, value in (extra or {}).items()]
    return Request({"type": "http", "client": (peer, 1234), "headers": headers})


SECRET = "s" * 40


def _from_frontend(client_ip_value: str, secret: str = SECRET) -> dict[str, str]:
    return {"x-lca-client-ip": client_ip_value, "x-lca-proxy-secret": secret}


def test_client_ip_without_proxy_uses_the_connection() -> None:
    # Chạy trên máy: tiêu đề do người gửi tự điền → không tin
    assert client_ip(_request("192.168.1.5", "1.2.3.4"), 0) == "192.168.1.5"


def test_client_ip_behind_proxies_ignores_spoofed_entries() -> None:
    # Kẻ tấn công tự điền 9.9.9.9; proxy thứ nhất thêm IP thật 1.1.1.1; Cloud Run thêm IP của proxy
    request = _request("169.254.1.1", "9.9.9.9, 1.1.1.1", "2.2.2.2")
    assert client_ip(request, 1) == "2.2.2.2"  # chỉ có Cloud Run phía trước
    assert client_ip(request, 2) == "1.1.1.1"  # proxy → Cloud Run
    # Thiếu phần tử proxy thêm vào → cấu hình sai, dùng địa chỉ kết nối
    assert client_ip(_request("169.254.1.1", "1.1.1.1"), 2) == "169.254.1.1"


def test_client_ip_from_the_frontend_needs_the_shared_secret() -> None:
    # Giao diện (Cloud Run) chuyển tiếp: Cloud Run thêm IP của giao diện vào X-Forwarded-For
    via_frontend = _request("169.254.1.1", "1.1.1.1, 35.0.0.9", extra=_from_frontend("1.1.1.1"))
    assert client_ip(via_frontend, 1, SECRET) == "1.1.1.1"

    # Gọi thẳng API, tự điền IP + đoán mã → không tin, dùng IP Cloud Run thấy
    guessed = _request("169.254.1.1", "6.6.6.6", extra=_from_frontend("9.9.9.9", "s" * 39 + "x"))
    assert client_ip(guessed, 1, SECRET) == "6.6.6.6"
    no_secret_sent = _request("169.254.1.1", "6.6.6.6", extra={"x-lca-client-ip": "9.9.9.9"})
    assert client_ip(no_secret_sent, 1, SECRET) == "6.6.6.6"

    # Backend chưa cấu hình mã (chạy trên máy) → bỏ qua header của giao diện
    assert client_ip(via_frontend, 0, None) == "169.254.1.1"


def test_client_ip_from_the_frontend_must_be_an_ip_address() -> None:
    bad = _request("169.254.1.1", "6.6.6.6", extra=_from_frontend("không phải IP"))
    assert client_ip(bad, 1, SECRET) == "6.6.6.6"
    ipv6 = _request("169.254.1.1", extra=_from_frontend(" 2001:DB8::1 "))
    assert client_ip(ipv6, 1, SECRET) == "2001:db8::1"  # chuẩn hóa: một người, một khóa đếm
