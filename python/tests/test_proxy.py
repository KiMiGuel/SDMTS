"""Tests for the OneBusAway key proxy. Fake keys only; every server is daemon-threaded."""
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from mts_mcp import proxy

FAKE_SERVER_KEY = "fake-server-key"
FAKE_PROXY_TOKEN = "fake-proxy-token"


class _UpstreamHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.seen.append(self.path)
        if self.path.startswith("/api/boom"):
            body = f"upstream exploded for {self.path}".encode()
            self.send_response(500)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps({"code": 200, "data": {"path": self.path}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class _Upstream(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self):
        super().__init__(("127.0.0.1", 0), _UpstreamHandler)
        self.seen: list[str] = []


def _serve(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread


@pytest.fixture
def upstream():
    server = _Upstream()
    thread = _serve(server)
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def make_proxy(upstream):
    servers = []

    def factory(token="", rate_limit=0):
        server = proxy.ProxyServer(
            ("127.0.0.1", 0),
            upstream=f"http://127.0.0.1:{upstream.server_address[1]}",
            key=FAKE_SERVER_KEY,
            token=token,
            rate_limit=rate_limit,
        )
        servers.append((server, _serve(server)))
        return f"http://127.0.0.1:{server.server_address[1]}"

    yield factory
    for server, thread in servers:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _request(url, headers=None):
    request = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=5) as resp:
            return resp.status, resp.headers.get("Content-Type", ""), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.headers.get("Content-Type", ""), exc.read()


def test_forwards_path_and_query_and_injects_server_key(make_proxy, upstream):
    base = make_proxy()
    status, content_type, body = _request(
        base + "/api/where/arrivals-and-departures-for-stop.json?stopId=123&foo=bar"
    )

    assert status == 200
    assert content_type.startswith("application/json")
    forwarded = json.loads(body)["data"]["path"]
    assert forwarded == (
        "/api/where/arrivals-and-departures-for-stop.json"
        f"?stopId=123&foo=bar&key={FAKE_SERVER_KEY}"
    )
    assert upstream.seen == [forwarded]


def test_client_supplied_key_is_replaced(make_proxy, upstream):
    base = make_proxy()
    status, _, _ = _request(base + "/api/where/config.json?key=client-key&stopId=1")

    assert status == 200
    forwarded = upstream.seen[0]
    assert f"key={FAKE_SERVER_KEY}" in forwarded
    assert "client-key" not in forwarded
    assert "stopId=1" in forwarded


def test_token_required_when_configured(make_proxy):
    base = make_proxy(token=FAKE_PROXY_TOKEN)
    status, content_type, body = _request(base + "/api/where/config.json")

    assert status == 401
    assert content_type.startswith("application/json")
    assert json.loads(body)["error"]


def test_wrong_token_is_rejected(make_proxy):
    base = make_proxy(token=FAKE_PROXY_TOKEN)
    status, _, _ = _request(base + "/api/where/config.json", {"X-Proxy-Token": "wrong"})
    assert status == 401


def test_correct_token_is_accepted(make_proxy):
    base = make_proxy(token=FAKE_PROXY_TOKEN)
    status, _, _ = _request(
        base + "/api/where/config.json", {"X-Proxy-Token": FAKE_PROXY_TOKEN}
    )
    assert status == 200


def test_rate_limit_returns_429(make_proxy):
    base = make_proxy(rate_limit=2)

    assert _request(base + "/api/where/config.json")[0] == 200
    assert _request(base + "/api/where/config.json")[0] == 200
    status, content_type, body = _request(base + "/api/where/config.json")

    assert status == 429
    assert content_type.startswith("application/json")
    assert json.loads(body)["error"]


def test_rate_limiter_fixed_window_is_thread_safe_by_design():
    limiter = proxy.RateLimiter(2)

    assert limiter.allow("ip", now=0)
    assert limiter.allow("ip", now=1)
    assert not limiter.allow("ip", now=2)
    assert limiter.allow("ip", now=60)  # next window resets
    assert limiter.allow("other-ip", now=3)
    assert proxy.RateLimiter(0).allow("ip", now=0)  # 0 disables


def test_non_api_path_is_404_and_not_forwarded(make_proxy, upstream):
    status, content_type, body = _request(make_proxy() + "/health")

    assert status == 404
    assert content_type.startswith("application/json")
    assert json.loads(body)["error"]
    assert upstream.seen == []


def test_path_traversal_is_404_and_not_forwarded(make_proxy, upstream):
    status, _, _ = _request(make_proxy() + "/api/../secret")
    assert status == 404
    assert upstream.seen == []


@pytest.mark.parametrize(
    "path",
    [
        "/api/%2e%2e/admin",
        "/api/%252e%252e/admin",
        "/api/where%2fadmin",
        "/api/where%252fadmin",
    ],
)
def test_encoded_traversal_and_slashes_are_404(make_proxy, upstream, path):
    status, _, _ = _request(make_proxy() + path)
    assert status == 404
    assert upstream.seen == []


def test_main_requires_key(monkeypatch, capsys):
    monkeypatch.delenv("MTS_OBA_KEY", raising=False)
    monkeypatch.setattr(proxy.config, "OBA_API_KEY", "")
    assert proxy.main() == 2
    assert "MTS_OBA_KEY" in capsys.readouterr().err


def test_proxy_key_prefers_explicit_key_then_public_fallback(monkeypatch):
    monkeypatch.setattr(proxy.config, "OBA_API_KEY", "public-key")
    monkeypatch.setenv("MTS_OBA_KEY", "server-key")
    assert proxy.proxy_key() == "server-key"

    monkeypatch.delenv("MTS_OBA_KEY")
    assert proxy.proxy_key() == "public-key"


def test_upstream_error_is_json_without_any_key(make_proxy):
    base = make_proxy()
    status, content_type, body = _request(base + "/api/boom?key=client-key")

    assert status == 500
    assert content_type.startswith("application/json")
    text = body.decode()
    assert json.loads(text)["error"]
    assert FAKE_SERVER_KEY not in text
    assert "client-key" not in text


def test_redact_masks_key_values():
    text = (
        "GET https://realtime.sdmts.com/api/api/where/config.json"
        "?key=SECRETVALUE&stopId=1"
    )
    masked = proxy.redact(text)

    assert "SECRETVALUE" not in masked
    assert "key=[redacted]" in masked
    assert "stopId=1" in masked
    assert proxy.redact("key=abc123") == "key=[redacted]"
    assert proxy.redact("no secrets here") == "no secrets here"
