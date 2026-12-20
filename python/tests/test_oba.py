import urllib.request

from mts_mcp import oba


class _FakeResponse:
    def __init__(self, body: bytes):
        self._body = body

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_get_uses_candidate_key_and_base_url(monkeypatch):
    seen = {}

    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["timeout"] = timeout
        return _FakeResponse(b'{"code": 200, "data": {"entry": {}}}')

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "https://example.test/api")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "global-key")
    monkeypatch.setattr(oba.config, "PROXY_URL", "")

    oba._get("config", key="candidate-key")

    assert seen["url"].startswith("https://example.test/api/api/where/config.json?")
    assert "key=candidate-key" in seen["url"]
    assert "global-key" not in seen["url"]
    assert seen["timeout"] == 20


def _record_request(monkeypatch, payload=b'{"code": 200, "data": {"ok": true}}'):
    seen = {}

    def fake_urlopen(req, timeout=0):
        seen["url"] = req.full_url
        seen["headers"] = {k.lower(): v for k, v in req.header_items()}
        seen["timeout"] = timeout
        return _FakeResponse(payload)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return seen


def test_get_in_proxy_mode_needs_no_key_and_sends_token(monkeypatch):
    seen = _record_request(monkeypatch)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "http://proxy.test:8080")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "")
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test:8080")
    monkeypatch.setattr(oba.config, "PROXY_TOKEN", "fake-proxy-token")

    assert oba._get("config") == {"ok": True}
    assert seen["url"].startswith("http://proxy.test:8080/api/where/config.json?")
    assert "key=" not in seen["url"]
    assert seen["headers"]["x-proxy-token"] == "fake-proxy-token"
    assert seen["timeout"] == 20


def test_get_in_proxy_mode_without_token_sends_no_token_header(monkeypatch):
    seen = _record_request(monkeypatch)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "")
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "PROXY_TOKEN", "")

    oba._get("config")
    assert "x-proxy-token" not in seen["headers"]
    assert "key=" not in seen["url"]


def test_get_in_proxy_mode_ignores_stale_key(monkeypatch):
    seen = _record_request(monkeypatch)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "stale-key")
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "PROXY_TOKEN", "")

    oba._get("config")
    assert "stale-key" not in seen["url"]
    assert "key=" not in seen["url"]


def test_get_with_explicit_base_ignores_proxy(monkeypatch):
    seen = _record_request(monkeypatch)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "https://example.test/api")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "global-key")
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "PROXY_TOKEN", "fake-proxy-token")

    oba._get("config")

    assert seen["url"].startswith("https://example.test/api/api/where/config.json?")
    assert "key=global-key" in seen["url"]
    assert "x-proxy-token" not in seen["headers"]


def test_get_with_explicit_key_ignores_proxy(monkeypatch):
    seen = _record_request(monkeypatch)
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "https://example.test/api")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "global-key")
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "PROXY_TOKEN", "fake-proxy-token")

    oba._get("config", key="candidate-key")

    assert seen["url"].startswith("https://example.test/api/api/where/config.json?")
    assert "key=candidate-key" in seen["url"]
    assert "x-proxy-token" not in seen["headers"]


def test_arrivals_uses_path_style_stop_resource(monkeypatch):
    seen = _record_request(
        monkeypatch,
        payload=b'{"code": 200, "data": {"entry": {"arrivalsAndDepartures": [{"routeShortName": "1"}]}}}',
    )
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "https://example.test/api")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "global-key")
    monkeypatch.setattr(oba.config, "PROXY_URL", "")

    assert oba.arrivals("MTS_75060") == [{"routeShortName": "1"}]
    assert "/api/where/arrivals-and-departures-for-stop/MTS_75060.json?" in seen["url"]


def test_configured_true_with_proxy_alone(monkeypatch):
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "")
    assert oba.configured()


def test_configured_false_without_proxy_base_or_key(monkeypatch):
    monkeypatch.setattr(oba.config, "PROXY_URL", "")
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "")
    monkeypatch.setattr(oba.config, "OBA_API_KEY", "")
    assert not oba.configured()


def test_check_key_accepts_valid_key(monkeypatch):
    monkeypatch.setattr(oba.config, "PROXY_URL", "")
    monkeypatch.setattr(oba, "_get", lambda method, key=None, **params: {"entry": {}})
    ok, _msg = oba.check_key("good-key")
    assert ok


def test_check_key_reports_api_error(monkeypatch):
    def boom(method, key=None, **params):
        raise oba.OBAError("Invalid API key")

    monkeypatch.setattr(oba.config, "PROXY_URL", "")
    monkeypatch.setattr(oba, "_get", boom)
    ok, msg = oba.check_key("bad-key")
    assert not ok
    assert "Invalid API key" in msg


def test_check_key_reports_network_error(monkeypatch):
    def boom(method, key=None, **params):
        raise OSError("network down")

    monkeypatch.setattr(oba.config, "PROXY_URL", "")
    monkeypatch.setattr(oba, "_get", boom)
    ok, msg = oba.check_key("any-key")
    assert not ok
    assert "network down" in msg


def test_check_key_short_circuits_in_proxy_mode(monkeypatch):
    monkeypatch.setattr(oba.config, "PROXY_URL", "http://proxy.test")
    monkeypatch.setattr(oba.config, "OBA_BASE_URL", "http://proxy.test")
    called = []
    monkeypatch.setattr(oba, "_get", lambda *a, **k: called.append(True))

    ok, msg = oba.check_key("garbage-key")

    assert not ok
    assert "proxy" in msg
    assert called == []
