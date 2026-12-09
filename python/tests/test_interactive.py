from mts_mcp import config, interactive, oba


def test_color_rules(monkeypatch):
    from types import SimpleNamespace

    tty = SimpleNamespace(isatty=lambda: True)
    not_tty = SimpleNamespace(isatty=lambda: False)
    monkeypatch.delenv("NO_COLOR", raising=False)
    assert interactive._color_enabled(tty)
    assert not interactive._color_enabled(not_tty)
    monkeypatch.setenv("NO_COLOR", "1")
    assert not interactive._color_enabled(tty)


def test_c_wraps_only_when_color_enabled(monkeypatch):
    monkeypatch.setattr(interactive, "_color_enabled", lambda _stream=None: True)
    assert interactive._c("x", "1") == "\033[1mx\033[0m"
    monkeypatch.setattr(interactive, "_color_enabled", lambda _stream=None: False)
    assert interactive._c("x", "1") == "x"


def test_banner_includes_branding(monkeypatch):
    monkeypatch.setattr(interactive, "_color_enabled", lambda _stream=None: False)
    text = interactive.banner()
    assert "Route Planner by KiMiGuEL" in text
    assert "INDEPENTEST LLC" in text
    assert "https://www.indepentest.pro" in text
    assert text.splitlines()[0] == interactive.LOGO.splitlines()[0]


def test_logo_is_compact():
    assert len(interactive.LOGO.splitlines()) <= 12
    assert max(len(line) for line in interactive.LOGO.splitlines()) <= 30


def test_logo_matches_previous_size():
    lines = interactive.LOGO.splitlines()
    assert len(lines) == 11
    assert max(len(line) for line in lines) == 27


def test_logo_pixels_well_formed():
    px = interactive._LOGO_PIXELS
    assert len(px) == 22
    assert all(len(row) == 27 for row in px)
    assert set("".join(px)) <= {"G", "W", "."}
    # green border ring and isolated dot (rows 3-4, cols 21-22)
    assert px[0].count("G") >= 20
    assert px[3][21:23] == "GG" and px[4][21:23] == "GG"
    assert px[3][23] == "." and px[2][21:23] == ".."
    # white glyph: I stem with a dark counter before the chevron
    assert px[10][9:12] == "WWW"
    assert px[10][12] == "."


def test_logo_colored_truecolor(monkeypatch):
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setattr(interactive, "_color_enabled", lambda _s=None: True)
    monkeypatch.setattr(interactive, "_utf8_stdout", lambda: True)
    text = interactive.banner()
    assert "38;2;29;220;114" in text  # green border/dot
    assert "38;2;254;254;254" in text  # white glyph
    assert "48;2;3;11;19" in text  # dark background
    assert len(text.splitlines()) == 11 + 3


def test_logo_colored_256(monkeypatch):
    monkeypatch.delenv("COLORTERM", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setattr(interactive, "_color_enabled", lambda _s=None: True)
    monkeypatch.setattr(interactive, "_utf8_stdout", lambda: True)
    text = interactive.banner()
    assert "38;5;41" in text  # nearest 256-color green
    assert "48;5;16" in text


def test_term_dumb_disables_color(monkeypatch):
    from types import SimpleNamespace

    tty = SimpleNamespace(isatty=lambda: True)
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "dumb")
    assert not interactive._color_enabled(tty)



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
