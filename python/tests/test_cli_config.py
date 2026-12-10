from types import SimpleNamespace

from mts_mcp import cli, config, interactive


def _args(clear=False):
    return SimpleNamespace(clear=clear)


def test_config_command_shows_masked_status(tmp_path, monkeypatch, capsys):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "abcd1234efgh")

    rc = cli.config_command(_args(), ask=lambda _p: "n")

    out = capsys.readouterr().out
    assert rc == 0
    assert "abcd…efgh" in out
    assert "abcd1234efgh" not in out
    assert str(p) in out


def test_config_command_clear_removes_saved_key(tmp_path, monkeypatch, capsys):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "k")
    config.save_config_file({"oba_api_key": "k", "oba_base_url": "u"}, p)

    rc = cli.config_command(_args(clear=True), ask=lambda _p: "")

    assert rc == 0
    assert config.load_config_file(p) == {"oba_base_url": "u"}
    assert config.OBA_API_KEY == ""


def test_config_command_notes_env_override(tmp_path, monkeypatch, capsys):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "from-env")
    monkeypatch.setenv("OBA_API_KEY", "from-env")

    cli.config_command(_args(), ask=lambda _p: "n")

    out = capsys.readouterr().out
    assert "OBA_API_KEY" in out
    assert "environment" in out


def test_config_command_set_flow_calls_setup(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "")
    calls = []

    def fake_setup(**_kw):
        calls.append(True)
        return True

    monkeypatch.setattr(interactive, "setup_oba_key", fake_setup)

    rc = cli.config_command(_args(), ask=lambda _p: "y")

    assert rc == 0
    assert calls


def test_config_command_shows_proxy_and_masks_token(tmp_path, monkeypatch, capsys):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "PROXY_URL", "http://proxy.test:8080")
    monkeypatch.setattr(config, "PROXY_TOKEN", "abcd1234efgh")
    monkeypatch.setattr(config, "OBA_API_KEY", "")

    rc = cli.config_command(_args(), ask=lambda _p: "n")

    out = capsys.readouterr().out
    assert rc == 0
    assert "Proxy:" in out
    assert "http://proxy.test:8080" in out
    assert "abcd…efgh" in out
    assert "abcd1234efgh" not in out
    assert "proxy" in out.lower() and "managed" in out.lower()
