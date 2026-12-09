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

    oba._get("config", key="candidate-key")

    assert seen["url"].startswith("https://example.test/api/api/where/config.json?")
    assert "key=candidate-key" in seen["url"]
    assert "global-key" not in seen["url"]
    assert seen["timeout"] == 20


def test_check_key_accepts_valid_key(monkeypatch):
    monkeypatch.setattr(oba, "_get", lambda method, key=None, **params: {"entry": {}})
    ok, _msg = oba.check_key("good-key")
    assert ok


def test_check_key_reports_api_error(monkeypatch):
    def boom(method, key=None, **params):
        raise oba.OBAError("Invalid API key")

    monkeypatch.setattr(oba, "_get", boom)
    ok, msg = oba.check_key("bad-key")
    assert not ok
    assert "Invalid API key" in msg


def test_check_key_reports_network_error(monkeypatch):
    def boom(method, key=None, **params):
        raise OSError("network down")

    monkeypatch.setattr(oba, "_get", boom)
    ok, msg = oba.check_key("any-key")
    assert not ok
    assert "network down" in msg
