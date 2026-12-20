"""Self-hostable OneBusAway key proxy for mts-mcp.

The proxy holds the MTS OneBusAway API key and forwards ``/api/...`` requests
to the upstream server, so public clients can use real-time data without
shipping a key. Stdlib only: ``ThreadingHTTPServer`` + ``urllib``.

Environment:
    MTS_OBA_KEY          MTS OneBusAway key (required)
    MTS_OBA_UPSTREAM     upstream base URL (default https://realtime.sdmts.com/api)
    MTS_PROXY_HOST       listen address (default 127.0.0.1)
    MTS_PROXY_PORT       listen port (default 8080)
    MTS_PROXY_RATE_LIMIT requests per minute per client IP (default 120, 0 = off)
    MTS_PROXY_TOKEN      optional shared secret required in X-Proxy-Token
"""
from __future__ import annotations

import hmac
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config  # loads .env into os.environ on import

DEFAULT_UPSTREAM = "https://realtime.sdmts.com/api"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8080
DEFAULT_RATE_LIMIT = 120
UPSTREAM_TIMEOUT_S = 20.0
USER_AGENT = "mts-oba-proxy/0.1"

# key=... query values, in URLs or log lines. \b keeps "monkey=" untouched.
_KEY_VALUE = re.compile(r"(?i)(\bkey=)[^&\s\"'#]+")

# A path is forwarded only after full decoding, and only if it is plain ASCII
# path text. Encoded slashes are rejected: they can change segmentation at the
# upstream server.
_ENCODED_SLASH = re.compile(r"%2f", re.IGNORECASE)
_SAFE_PATH = re.compile(r"^/api/[A-Za-z0-9._~/-]*$")
_MAX_DECODE_DEPTH = 5


def redact(text: str) -> str:
    """Mask OneBusAway ``key=...`` values in a URL or log line."""
    return _KEY_VALUE.sub(r"\1[redacted]", str(text))


class RateLimiter:
    """Fixed one-minute-window request counter, keyed by client IP."""

    def __init__(self, limit_per_minute: int):
        self.limit = max(0, int(limit_per_minute))
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[int, int]] = {}

    def allow(self, client: str, now: float | None = None) -> bool:
        if self.limit <= 0:
            return True
        minute = int((time.time() if now is None else now) // 60)
        with self._lock:
            start, count = self._windows.setdefault(client, (minute, 0))
            if start != minute:
                start, count = minute, 0
            count += 1
            self._windows[client] = (start, count)
            if len(self._windows) > 4096:
                self._windows = {k: v for k, v in self._windows.items() if v[0] == minute}
            return count <= self.limit


def _allowed_path(raw_path: str) -> str | None:
    """Return the fully decoded path to forward, or None when it is unsafe.

    Decoding repeats until stable (depth-capped) so double-encoded escapes
    cannot pass the check and then be normalized by the upstream server.
    Encoded slashes are rejected outright, and the decoded form must be a
    plain ``/api/...`` path with no ``..`` segments.
    """
    path = urllib.parse.urlsplit(raw_path).path
    for _ in range(_MAX_DECODE_DEPTH):
        if _ENCODED_SLASH.search(path):
            return None
        decoded = urllib.parse.unquote(path)
        if decoded == path:
            if not _SAFE_PATH.match(decoded) or ".." in decoded.split("/"):
                return None
            return decoded
        path = decoded
    return None


class ProxyHandler(BaseHTTPRequestHandler):
    server: ProxyServer
    server_version = "mts-oba-proxy/0.1"
    sys_version = ""

    def log_message(self, format, *args):
        """Silence the default stderr log; do_GET writes one line per request."""

    def do_GET(self):
        started = time.monotonic()
        status = 500
        try:
            status = self._handle_get()
        except Exception:  # noqa: BLE001  # defensive: never leak a traceback carrying the key
            status = 500
            try:
                self._send_json(500, {"error": "internal proxy error"})
            except OSError:
                pass
        finally:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            path = urllib.parse.urlsplit(self.path).path
            print(
                f"{self.command} {path} {self.client_address[0]} {status} {elapsed_ms}ms",
                flush=True,
            )

    def _handle_get(self) -> int:
        server = self.server
        client = self.client_address[0]
        if not server.rate_limiter.allow(client):
            self._send_json(429, {"error": "rate limit exceeded"})
            return 429
        if server.token and not _token_matches(self.headers.get("X-Proxy-Token", ""), server.token):
            self._send_json(401, {"error": "invalid or missing X-Proxy-Token"})
            return 401
        path = _allowed_path(self.path)
        if path is None:
            self._send_json(404, {"error": "not found"})
            return 404

        query = urllib.parse.urlsplit(self.path).query
        target = server.upstream_url(path, query)
        request = urllib.request.Request(target, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=server.upstream_timeout) as resp:
                body = resp.read()
                content_type = (resp.headers.get("Content-Type") or "application/json").splitlines()[0]
                status = getattr(resp, "status", 200)
        except urllib.error.HTTPError as exc:
            # Never relay the upstream body: it may echo the keyed URL.
            self._send_json(exc.code, {"error": f"upstream returned HTTP {exc.code}"})
            return exc.code
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            reason = redact(str(getattr(exc, "reason", exc)))
            self._send_json(502, {"error": f"upstream unavailable: {reason}"})
            return 502
        self._send(status, content_type, body)
        return status

    def _send(self, status: int, content_type: str, body: bytes) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _send_json(self, status: int, payload: dict) -> None:
        self._send(status, "application/json", json.dumps(payload).encode())


def _token_matches(supplied: str, expected: str) -> bool:
    return hmac.compare_digest(
        supplied.encode("utf-8", "replace"), expected.encode("utf-8", "replace")
    )


class ProxyServer(ThreadingHTTPServer):
    """Threading HTTP server that forwards /api/ requests with the server key."""

    daemon_threads = True

    def __init__(
        self,
        server_address,
        upstream: str,
        key: str,
        token: str = "",
        rate_limit: int = DEFAULT_RATE_LIMIT,
        upstream_timeout: float = UPSTREAM_TIMEOUT_S,
    ):
        super().__init__(server_address, ProxyHandler)
        self.upstream = upstream.rstrip("/")
        self.key = key
        self.token = token
        self.rate_limiter = RateLimiter(rate_limit)
        self.upstream_timeout = upstream_timeout

    def upstream_url(self, path: str, query: str) -> str:
        pairs = [
            (name, value)
            for name, value in urllib.parse.parse_qsl(query, keep_blank_values=True)
            if name.lower() != "key"
        ]
        pairs.append(("key", self.key))
        return f"{self.upstream}{path}?{urllib.parse.urlencode(pairs)}"


def proxy_key() -> str:
    """Upstream key: MTS_OBA_KEY, else the shared public key from config/.env."""
    return os.environ.get("MTS_OBA_KEY", "").strip() or config.OBA_API_KEY.strip()


def main() -> int:
    key = proxy_key()
    if not key:
        print(
            "mts-mcp-proxy: MTS_OBA_KEY is not set; export the MTS OneBusAway API key and retry",
            file=sys.stderr,
        )
        return 2
    upstream = os.environ.get("MTS_OBA_UPSTREAM", DEFAULT_UPSTREAM)
    host = os.environ.get("MTS_PROXY_HOST", DEFAULT_HOST)
    token = os.environ.get("MTS_PROXY_TOKEN", "")
    try:
        port = int(os.environ.get("MTS_PROXY_PORT", str(DEFAULT_PORT)))
        rate_limit = int(os.environ.get("MTS_PROXY_RATE_LIMIT", str(DEFAULT_RATE_LIMIT)))
    except ValueError as exc:
        print(f"mts-mcp-proxy: invalid numeric setting: {exc}", file=sys.stderr)
        return 2

    server = ProxyServer(
        (host, port), upstream=upstream, key=key, token=token, rate_limit=rate_limit
    )
    limit = f"{rate_limit}/min" if rate_limit > 0 else "off"
    print(
        f"mts-mcp-proxy listening on http://{host}:{server.server_address[1]} "
        f"(upstream {upstream}, rate limit {limit})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nmts-mcp-proxy stopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
