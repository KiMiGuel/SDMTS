import os
import stat
import subprocess
import sys

from mts_mcp import config


def test_load_config_file_missing_returns_empty(tmp_path):
    assert config.load_config_file(tmp_path / "config.json") == {}


def test_load_config_file_corrupt_returns_empty(tmp_path):
    p = tmp_path / "config.json"
    p.write_text("{not json")
    assert config.load_config_file(p) == {}


def test_save_and_load_roundtrip_with_private_permissions(tmp_path):
    p = tmp_path / "conf" / "config.json"
    config.save_config_file({"oba_api_key": "secret-key"}, p)
    assert config.load_config_file(p) == {"oba_api_key": "secret-key"}
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert stat.S_IMODE(p.parent.stat().st_mode) == 0o700


def test_update_config_preserves_other_values(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    config.save_config_file({"oba_base_url": "https://example.test/api"}, p)
    config.update_config(oba_api_key="k")
    assert config.load_config_file(p) == {
        "oba_base_url": "https://example.test/api",
        "oba_api_key": "k",
    }


def test_resolve_prefers_env_then_file_then_default(monkeypatch):
    monkeypatch.setenv("MTS_TEST_VALUE", "from-env")
    assert config._resolve("MTS_TEST_VALUE", {"v": "from-file"}, "v", "d") == "from-env"
    monkeypatch.delenv("MTS_TEST_VALUE")
    assert config._resolve("MTS_TEST_VALUE", {"v": "from-file"}, "v", "d") == "from-file"
    assert config._resolve("MTS_TEST_VALUE", {}, "v", "d") == "d"


def test_env_file_reads_known_keys_and_never_overrides(tmp_path, monkeypatch):
    p = tmp_path / ".env"
    p.write_text(
        "# comment\n"
        "export MTS_PROXY_URL='http://proxy.test:8080'\n"
        'OBA_API_KEY="from-file"\n'
        "PATH=/evil\n"
        "MTS_PROXY_TOKEN=plain # trailing comment\n"
    )
    monkeypatch.setenv("OBA_API_KEY", "from-env")
    monkeypatch.delenv("MTS_PROXY_URL", raising=False)
    monkeypatch.delenv("MTS_PROXY_TOKEN", raising=False)
    real_path = os.environ["PATH"]

    config._load_env_file(p)

    assert os.environ["MTS_PROXY_URL"] == "http://proxy.test:8080"
    assert os.environ["MTS_PROXY_TOKEN"] == "plain"
    assert os.environ["OBA_API_KEY"] == "from-env"
    assert os.environ["PATH"] == real_path


def test_mask_secret():
    assert config.mask_secret("") == "(not set)"
    assert config.mask_secret("short") == "*****"
    masked = config.mask_secret("abcd1234efgh")
    assert masked == "abcd…efgh"
    assert "1234" not in masked


def _config_probe(tmp_path, extra_env):
    """Import config in a clean subprocess and report proxy/base resolution."""
    env = os.environ.copy()
    for name in ("MTS_PROXY_URL", "MTS_PROXY_TOKEN", "OBA_BASE_URL", "OBA_API_KEY"):
        env.pop(name, None)
    env["XDG_CONFIG_HOME"] = str(tmp_path)
    env.update(extra_env)
    code = (
        "from mts_mcp import config\n"
        "print(config.PROXY_URL)\n"
        "print(config.PROXY_TOKEN)\n"
        "print(config.OBA_BASE_URL)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60, check=False
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.splitlines()


def test_proxy_url_becomes_base_url_when_no_explicit_base(tmp_path):
    assert _config_probe(
        tmp_path, {"MTS_PROXY_URL": "http://proxy.test:8080", "MTS_PROXY_TOKEN": "tok"}
    ) == ["http://proxy.test:8080", "tok", "http://proxy.test:8080"]


def test_explicit_base_url_wins_over_proxy(tmp_path):
    assert _config_probe(
        tmp_path,
        {"MTS_PROXY_URL": "http://proxy.test", "OBA_BASE_URL": "https://oba.test/api"},
    ) == ["http://proxy.test", "", "https://oba.test/api"]
