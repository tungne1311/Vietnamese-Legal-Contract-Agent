"""PoliteClient: robots.txt, thử lại, Retry-After — chạy với transport giả, không cần mạng."""

import httpx
import pytest

from legal_agent.legal_corpus.fetch import PoliteClient, RobotsDisallowedError
from legal_agent.legal_corpus.fetch import client as client_module

UA = "LegalContractAgent/0.1 (test)"


def _client(handler) -> PoliteClient:
    return PoliteClient(UA, delay_seconds=0, max_retries=2, transport=httpx.MockTransport(handler))


def test_sends_user_agent_and_respects_robots():
    seen_agents = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_agents.append(request.headers["User-Agent"])
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\nDisallow: /api/\n")
        return httpx.Response(200, text="ok")

    with _client(handler) as http:
        assert http.get("https://vbpl.vn/van-ban/chi-tiet/x--1").text == "ok"
        with pytest.raises(RobotsDisallowedError):
            http.get("https://vbpl.vn/api/document/1")
    assert set(seen_agents) == {UA}


def test_robots_is_fetched_once_per_host():
    robots_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal robots_calls
        if request.url.path == "/robots.txt":
            robots_calls += 1
            return httpx.Response(404)
        return httpx.Response(200)

    with _client(handler) as http:
        http.get("https://x.vn/a")
        http.get("https://x.vn/b")
    assert robots_calls == 1


def test_retries_server_errors_and_honours_retry_after(monkeypatch):
    sleeps: list[float] = []
    monkeypatch.setattr(client_module.time, "sleep", sleeps.append)
    statuses = iter([503, 200])

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(next(statuses), headers={"Retry-After": "7"})

    with _client(handler) as http:
        assert http.get("https://x.vn/a").status_code == 200
    assert 7.0 in sleeps


def test_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr(client_module.time, "sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404) if request.url.path == "/robots.txt" else httpx.Response(500)

    with _client(handler) as http, pytest.raises(httpx.HTTPStatusError):
        http.get("https://x.vn/a")


def test_unreachable_robots_blocks_the_host(monkeypatch):
    monkeypatch.setattr(client_module.time, "sleep", lambda _: None)

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("TLS failed", request=request)

    with _client(handler) as http, pytest.raises(RobotsDisallowedError, match="coi như cấm"):
        http.get("https://x.vn/a")


def test_download_writes_file(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        return (
            httpx.Response(404)
            if request.url.path == "/robots.txt"
            else httpx.Response(200, content=b"%PDF")
        )

    with _client(handler) as http:
        dest = http.download("https://cdn.x.vn/f.pdf", tmp_path / "files" / "f.pdf")
    assert dest.read_bytes() == b"%PDF"
    assert not list(tmp_path.rglob("*.part"))
