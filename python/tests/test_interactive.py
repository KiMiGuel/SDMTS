import io
import re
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
    assert text.splitlines()[0].strip() == interactive.LOGO.splitlines()[0].strip()


def test_center_math_strips_ansi_and_never_pads_negatively():
    assert interactive._center("ab", 8) == "   ab"
    assert interactive._center("abcdef", 6) == "abcdef"
    assert interactive._center("abcdef", 4) == "abcdef"
    assert interactive._center("\033[1mab\033[0m", 8) == "   \033[1mab\033[0m"


def test_banner_centers_logo_and_branding(monkeypatch):
    monkeypatch.setattr(interactive, "_color_enabled", lambda _stream=None: False)
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (80, 24))
    lines = interactive.banner().splitlines()
    logo_line = interactive.LOGO.splitlines()[0]
    assert lines[0] == " " * ((80 - len(logo_line)) // 2) + logo_line
    assert lines[11] == ""
    assert lines[12] == " " * ((80 - len(interactive.TITLE)) // 2) + interactive.TITLE
    company = f"{interactive.COMPANY}  {interactive.WEBSITE}"
    assert lines[13] == " " * ((80 - len(company)) // 2) + company


def test_banner_left_aligns_when_terminal_is_narrow(monkeypatch):
    monkeypatch.setattr(interactive, "_color_enabled", lambda _stream=None: False)
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (10, 24))
    assert interactive.banner().splitlines()[0] == interactive.LOGO.splitlines()[0]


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


def test_logo_glyph_has_straight_stem_and_sharp_chevron():
    px = interactive._LOGO_PIXELS
    stem_rows = range(5, 18)
    # The I is a 3px vertical bar, same height, clear of the chevron.
    assert all(px[r][9:12] == "WWW" for r in stem_rows)
    assert all(px[r][8] == "." and px[r][12] == "." for r in stem_rows)
    assert px[4][9:12] == "..." and px[18][9:12] == "..."
    # The chevron is two equal diagonal arms meeting at the rightmost tip.
    assert [r for r in range(22) if px[r][17:19] == "WW"] == [11]
    for offset in range(1, 5):
        assert px[11 - offset][17 - offset:19 - offset] == "WW"
        assert px[11 + offset][17 - offset:19 - offset] == "WW"
        assert px[11 - offset] == px[11 + offset]
    # No blobs: each row holds at most the stem plus one chevron arm.
    assert all(len(re.findall(r"W+", row)) <= 2 for row in px)


def test_logo_ascii_glyph_matches_pixel_shapes():
    lines = interactive.LOGO.splitlines()
    assert len(lines) == 11
    assert max(len(line) for line in lines) <= 27
    # straight 3-wide I stem on every inner row
    assert all(line[9:12] == "###" for line in lines[2:9])
    # symmetric chevron with the tip on the middle row and a uniform diagonal
    assert lines[3] == lines[7] and lines[4] == lines[6]
    assert lines[5][17:19] == "##"
    assert [line.index("##", 13) for line in lines[3:8]] == [15, 16, 17, 16, 15]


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
    monkeypatch.delenv("NO_ANIMATION")
    monkeypatch.setattr(interactive, "_utf8_stdout", lambda: False)
    assert not interactive._animation_enabled()


def test_animate_banner_reveals_logo_in_quick_frames(monkeypatch):
    monkeypatch.setattr(interactive, "banner", lambda: "L1\nL2\nL3\nT\nC")
    monkeypatch.setattr(interactive, "LOGO", "L1\nL2\nL3")
    stream = io.StringIO()
    sleeps = []
    interactive.animate_banner(stream=stream, sleep=sleeps.append, enabled=True)
    out = stream.getvalue()
    assert sleeps == [interactive._BANNER_STEP] * 3
    assert sum(sleeps) < 1.0
    # cursor-up redraws for each further logo line, then the full banner
    assert "\033[1A" in out and "\033[2A" in out and "\033[3A" in out
    assert out.endswith("L1\nL2\nL3\nT\nC\n")
    assert out.count("L1") == 4  # 3 partial frames + final full banner


def test_animate_banner_falls_back_when_terminal_is_too_narrow(monkeypatch):
    monkeypatch.setattr(interactive, "banner", lambda: "L1\n" + "X" * 30)
    monkeypatch.setattr(interactive, "LOGO", "L1\nL2")
    monkeypatch.setattr(interactive.shutil, "get_terminal_size",
                        lambda fallback: (20, 24))
    stream = io.StringIO()
    sleeps = []
    interactive.animate_banner(stream=stream, sleep=sleeps.append, enabled=True)
    assert sleeps == []
    assert "\033[" not in stream.getvalue()
    assert stream.getvalue() == "L1\n" + "X" * 30 + "\n"


def test_animate_banner_disabled_prints_once_without_escapes(monkeypatch):
    monkeypatch.setattr(interactive, "banner", lambda: "L1\nL2\nT")
    stream = io.StringIO()
    sleeps = []
    interactive.animate_banner(stream=stream, sleep=sleeps.append, enabled=False)
    assert stream.getvalue() == "L1\nL2\nT\n"
    assert sleeps == []


def test_run_animates_banner_only_when_enabled(monkeypatch):
    calls = []
    monkeypatch.setattr(interactive, "animate_banner", lambda **kw: calls.append(kw))
    monkeypatch.setattr(interactive, "_animation_enabled", lambda: True)
    monkeypatch.setattr(oba, "configured", lambda: True)
    monkeypatch.setattr(interactive, "_ask", lambda _p: "q")
    assert interactive.run() == 0
    assert calls == [{"enabled": True}]


def test_run_with_proxy_skips_key_setup(monkeypatch, capsys):
    prompts = []

    def fake_ask(prompt):
        prompts.append(prompt)
        return "q"

    monkeypatch.setattr(config, "PROXY_URL", "http://proxy.test:8080")
    monkeypatch.setattr(interactive, "animate_banner", lambda **kw: None)
    monkeypatch.setattr(interactive, "_ask", fake_ask)

    assert interactive.run() == 0

    out = capsys.readouterr().out
    assert "proxy" in out.lower()
    assert prompts == ["From: "]
    assert not any("Set up your MTS API key" in p for p in prompts)


def test_run_uses_structured_planner_and_views(monkeypatch, capsys):
    data = SimpleNamespace(
        origin=SimpleNamespace(label="From A"),
        destination=SimpleNamespace(label="To B"),
        header="Departing 8:00 AM",
        itineraries=[object()],
        sketch="A....B",
        cells=[(0, 0), (0, 5)],
    )
    answers = iter(["From A", "To B", "1", "08:00", "n", "n"])
    seen = {}
    prompts = []

    def fake_ask(prompt):
        prompts.append(prompt)
        return next(answers)

    def fake_data(*args, **kwargs):
        seen["plan"] = (args, kwargs)
        return data

    def fake_panels(result, width, **kwargs):
        seen["panels"] = (result, width, kwargs)
        return ["panel-1", "panel-2"]

    def fake_animate(sketch, cells, **kwargs):
        seen["animate"] = (sketch, cells, kwargs)
        print("ANIMATED")

    monkeypatch.setattr(oba, "configured", lambda: True)
    monkeypatch.setattr(interactive, "_ask", fake_ask)
    monkeypatch.setattr(interactive, "animate_banner", lambda **kw: None)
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
    assert seen["panels"][1] == 72
    assert seen["panels"][2] == {"ascii_only": False, "color": False}
    assert seen["animate"][0] is data.sketch
    assert seen["animate"][1] is data.cells
    assert seen["animate"][2]["enabled"] is True
    assert seen["animate"][2]["ascii_only"] is False
    # The quit hint moved out of the From prompt into its own dim line.
    assert prompts[0] == "From: "
    assert "From (or q to quit)" not in "".join(prompts)
    assert "q: quit | Ctrl+C: exit" in out
    # Header panel, then the route animation, then the option panels.
    assert out.index("panel-1") < out.index("ANIMATED") < out.index("panel-2")
    assert "q: quit at From" in out and "Enter: plan another" in out


def test_from_prompt_still_accepts_quit_words(monkeypatch):
    monkeypatch.setattr(oba, "configured", lambda: True)
    monkeypatch.setattr(interactive, "animate_banner", lambda **kw: None)
    for word in ("q", "quit", "exit"):
        answers = iter([word])
        monkeypatch.setattr(
            interactive, "_ask", lambda _p, replies=answers: next(replies)
        )
        assert interactive.run() == 0


def _run_recording_plan(monkeypatch, answers):
    """Run one wizard trip, recording plan_trip_data args and every prompt.

    The planner raises ValueError so the loop takes its error path and asks
    only the map / plan-another questions afterwards (final two answers).
    """
    seen = {}
    prompts = []
    replies = iter(answers)

    def fake_ask(prompt):
        prompts.append(prompt)
        return next(replies)

    def fake_data(*args, **kwargs):
        seen["plan"] = (args, kwargs)
        raise ValueError("stop after plan")

    monkeypatch.setattr(oba, "configured", lambda: True)
    monkeypatch.setattr(interactive, "animate_banner", lambda **kw: None)
    monkeypatch.setattr(interactive, "_ask", fake_ask)
    monkeypatch.setattr(service, "plan_trip_data", fake_data)

    assert interactive.run() == 0
    return seen["plan"], prompts


def test_run_choice_one_asks_leave_at(monkeypatch):
    plan, prompts = _run_recording_plan(
        monkeypatch, ["From A", "To B", "1", "08:00", "n", "n"]
    )
    assert plan == (("From A", "To B", "08:00", ""), {"sketch": True})
    assert "Choice [1]: " in prompts
    assert "Leave at (blank = now, e.g. 8:00 or tomorrow 7:30): " in prompts
    assert not any(p.startswith("Arrive by") for p in prompts)


def test_run_choice_blank_defaults_to_leave_at(monkeypatch):
    plan, prompts = _run_recording_plan(
        monkeypatch, ["From A", "To B", "", "", "n", "n"]
    )
    assert plan == (("From A", "To B", "now", ""), {"sketch": True})
    assert "Leave at (blank = now, e.g. 8:00 or tomorrow 7:30): " in prompts


def test_run_unrecognized_choice_falls_back_to_leave_at(monkeypatch):
    plan, prompts = _run_recording_plan(
        monkeypatch, ["From A", "To B", "9", "tomorrow 7:30", "n", "n"]
    )
    assert plan == (("From A", "To B", "tomorrow 7:30", ""), {"sketch": True})
    assert not any(p.startswith("Arrive by") for p in prompts)


def test_run_choice_two_asks_arrive_by(monkeypatch):
    plan, prompts = _run_recording_plan(
        monkeypatch, ["From A", "To B", "2", "8:30", "n", "n"]
    )
    assert plan == (("From A", "To B", "now", "8:30"), {"sketch": True})
    assert "Arrive by (e.g. 8:30 or tomorrow 7:30): " in prompts
    assert not any(p.startswith("Leave at") for p in prompts)


def test_run_arrive_by_blank_falls_back_to_leaving_now(monkeypatch):
    plan, _prompts = _run_recording_plan(
        monkeypatch, ["From A", "To B", "2", "", "n", "n"]
    )
    assert plan == (("From A", "To B", "now", ""), {"sketch": True})
