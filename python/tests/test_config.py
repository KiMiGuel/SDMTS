import stat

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


def test_mask_secret():
    assert config.mask_secret("") == "(not set)"
    assert config.mask_secret("short") == "*****"
    masked = config.mask_secret("abcd1234efgh")
    assert masked == "abcd…efgh"
    assert "1234" not in masked
