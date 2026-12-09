from mts_mcp import config, interactive, oba


def test_setup_oba_key_saves_valid_key(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "")
    monkeypatch.setattr(oba, "check_key", lambda k: (True, "key accepted"))

    ok = interactive.setup_oba_key(ask=lambda _p: "", ask_secret=lambda _p: "new-key")

    assert ok
    assert config.OBA_API_KEY == "new-key"
    assert config.load_config_file(p) == {"oba_api_key": "new-key"}


def test_setup_oba_key_retries_after_invalid_key(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "")
    answers = iter(["bad", "good"])
    replies = iter(["y", ""])
    results = {"bad": (False, "Invalid key"), "good": (True, "key accepted")}
    monkeypatch.setattr(oba, "check_key", lambda k: results[k])

    ok = interactive.setup_oba_key(
        ask=lambda _p: next(replies), ask_secret=lambda _p: next(answers)
    )

    assert ok
    assert config.load_config_file(p) == {"oba_api_key": "good"}


def test_setup_oba_key_declined_saves_nothing(tmp_path, monkeypatch):
    p = tmp_path / "config.json"
    monkeypatch.setattr(config, "CONFIG_PATH", p)
    monkeypatch.setattr(config, "OBA_API_KEY", "")
    monkeypatch.setattr(oba, "check_key", lambda k: (False, "Invalid key"))

    ok = interactive.setup_oba_key(ask=lambda _p: "n", ask_secret=lambda _p: "bad")

    assert not ok
    assert not p.exists()
