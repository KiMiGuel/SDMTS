from types import SimpleNamespace

from mts_mcp import config, interactive, oba, service, tui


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


def test_wizard_width_cap_and_animation_gate(monkeypatch):
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (140, 40))
    assert interactive._panel_width() == 72
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (50, 24))
    assert interactive._panel_width() <= 48


def test_trip_panels_empty_itineraries_show_message():
    data = SimpleNamespace(
        origin=SimpleNamespace(label="From A"),
        destination=SimpleNamespace(label="To B"),
        header="Departing 8:00 AM", itineraries=[],
    )
    assert len(tui.trip_panels(data, 60)) == 1
    assert "No route found" in tui.trip_panels(data, 60)[0]


def test_wizard_animation_requires_tty_utf8_and_no_animation(monkeypatch):
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.delenv("NO_ANIMATION", raising=False)
    monkeypatch.setattr(interactive, "_utf8_stdout", lambda: True)
    monkeypatch.setattr(interactive.sys.stdout, "isatty", lambda: True)
    assert interactive._animation_enabled()
    monkeypatch.setenv("NO_COLOR", "1")
    assert not interactive._animation_enabled()
    monkeypatch.delenv("NO_COLOR")
    monkeypatch.setenv("NO_ANIMATION", "1")
    assert not interactive._animation_enabled()


def test_run_uses_structured_planner_and_views(monkeypatch, capsys):
    data = SimpleNamespace(
        origin=SimpleNamespace(label="From A"),
        destination=SimpleNamespace(label="To B"),
        header="Departing 8:00 AM",
        itineraries=[object()],
        sketch="A....B",
        cells=[(0, 0), (0, 5)],
    )
    answers = iter(["From A", "To B", "08:00", "n", "n"])
    seen = {}

    def fake_data(*args, **kwargs):
        seen["plan"] = (args, kwargs)
        return data

    def fake_panels(result, width, *, border_color="", ascii_only=False):
        seen["panels"] = (result, width, border_color, ascii_only)
        return ["panel-1", "panel-2"]

    def fake_animate(sketch, cells, **kwargs):
        seen["animate"] = (sketch, cells, kwargs)
        print("ANIMATED")

    monkeypatch.setattr(oba, "configured", lambda: True)
    monkeypatch.setattr(interactive, "_ask", lambda _p: next(answers))
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (80, 24))
    monkeypatch.setattr(interactive, "_color_enabled", lambda stream=None: False)
    monkeypatch.setattr(interactive, "_utf8_stdout", lambda: True)
    monkeypatch.setattr(interactive, "_animation_enabled", lambda: True)
    monkeypatch.setattr(service, "plan_trip_data", fake_data)
    monkeypatch.setattr(tui, "trip_panels", fake_panels)
    monkeypatch.setattr(tui, "animate_route", fake_animate)

    assert interactive.run() == 0
    out = capsys.readouterr().out
    assert seen["plan"] == (("From A", "To B", "08:00", ""), {"sketch": True})
    assert seen["panels"][0] is data
    assert seen["panels"][1:] == (72, "", False)
    assert seen["animate"][0] is data.sketch
    assert seen["animate"][1] is data.cells
    assert seen["animate"][2]["enabled"] is True
    assert seen["animate"][2]["ascii_only"] is False
    # Header panel, then the route animation, then the option panels.
    assert out.index("panel-1") < out.index("ANIMATED") < out.index("panel-2")
    assert "q: quit at From" in out and "Enter: plan another" in out
