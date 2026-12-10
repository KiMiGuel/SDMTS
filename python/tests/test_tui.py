import io
import re
from types import SimpleNamespace

from mts_mcp import router, tui


def _stub_itinerary() -> router.Itinerary:
    """Small real Itinerary so column alignment is tested against real legs."""
    depart = 8 * 3600 + 10 * 60
    arrive = 8 * 3600 + 35 * 60
    return router.Itinerary(
        [
            router.Leg(
                "ride", "From A", "Old Town", depart, arrive,
                route="905", headsign="Santa Fe Depot",
                from_stop_id="a", to_stop_id="b",
            ),
            router.Leg("walk", "Old Town", "destination", arrive, arrive + 300, distance_m=300),
        ]
    )


def _stub_data(itineraries) -> SimpleNamespace:
    return SimpleNamespace(
        origin=SimpleNamespace(label="From A"),
        destination=SimpleNamespace(label="To B"),
        header="Departing 8:00 AM",
        itineraries=itineraries,
    )


def test_panel_utf8_and_ascii_fallback():
    utf8 = tui.panel("ROUTE", ["A . . B"], 24)
    ascii_ = tui.panel("ROUTE", ["A . . B"], 24, ascii_only=True)
    assert utf8.splitlines()[0] == "╭" + "─" * 22 + "╮"
    assert utf8.splitlines()[-1] == "╰" + "─" * 22 + "╯"
    assert ascii_.splitlines()[0] == "+" + "-" * 22 + "+"
    assert ascii_.splitlines()[-1] == "+" + "-" * 22 + "+"
    assert all(len(line) == 24 for line in utf8.splitlines())
    assert "A . . B" in utf8


def test_panel_title_is_uppercase_and_bold_only_with_color():
    plain = tui.panel("route", ["x"], 20)
    colored = tui.panel("route", ["x"], 20, border_color="32")
    assert "ROUTE" in plain and "route" not in plain
    assert "\033[" not in plain
    assert "\033[1mROUTE" in colored
    # The bold must not reset inside the row: the trailing border glyph stays
    # inside the border color span.
    title_row = colored.splitlines()[1]
    assert title_row.startswith("\033[32m│")
    assert title_row.endswith("│\033[0m")
    assert title_row.count("\033[0m") == 1


def test_accent_tiers_truecolor_256_and_16(monkeypatch):
    monkeypatch.setenv("COLORTERM", "truecolor")
    monkeypatch.setenv("TERM", "xterm-256color")
    assert tui.accent("header") == "38;2;29;220;114"
    assert tui.accent("route") == "38;2;0;229;255"
    assert tui.accent("option") == "38;2;255;120;120"
    monkeypatch.delenv("COLORTERM")
    assert tui.accent("header") == "38;5;42"
    assert tui.accent("route") == "38;5;51"
    monkeypatch.setenv("TERM", "xterm")
    assert tui.accent("header") == "92"
    assert tui.accent("route") == "96"
    assert tui.accent("option") == "91"


def test_trip_panels_color_roles_header_green_options_neutral(monkeypatch):
    monkeypatch.setenv("COLORTERM", "truecolor")
    panels = tui.trip_panels(_stub_data([_stub_itinerary()]), 60, color=True)
    assert panels[0].splitlines()[0].startswith("\033[38;2;29;220;114m")
    assert panels[1].splitlines()[0].startswith("\033[38;2;255;120;120m")
    # No color requested: no escape sequences anywhere.
    plain = "\n".join(tui.trip_panels(_stub_data([_stub_itinerary()]), 60))
    assert "\033[" not in plain


def test_panel_truncates_long_line_to_width():
    out = tui.panel("T", ["x" * 100], 20)
    assert all(len(line) == 20 for line in out.splitlines())
    assert "…" in out


def test_fit_truncates_with_ellipsis_and_drops_ansi():
    assert tui._truncate("x" * 10, 5, "…") == "xxxx…"
    assert tui._truncate("abc", 3, "…") == "abc"
    assert tui._truncate("\033[31mred\033[0m", 10, "…") == "red"


def test_panel_colors_only_the_frame_rows():
    lines = tui.panel("T", ["content"], 20, border_color="32").splitlines()
    assert all(len(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line)) == 20 for line in lines)
    assert lines[0].startswith("\033[32m")
    assert lines[-1].endswith("\033[0m")
    content = [line for line in lines if "content" in line]
    assert len(content) == 1 and "\033[" not in content[0]


def test_panel_ascii_only_skips_color():
    out = tui.panel("T", ["x"], 12, border_color="32", ascii_only=True)
    assert "\033[" not in out
    assert all(len(line) == 12 for line in out.splitlines())


def test_panel_default_width_is_72():
    assert all(len(line) == 72 for line in tui.panel("T", ["x"]).splitlines())


def test_trip_panels_align_time_and_route_columns():
    out = "\n".join(tui.trip_panels(_stub_data([_stub_itinerary()]), 60))
    assert "FROM A → TO B" in out
    assert "Route 905" in out
    assert re.search(r"\d{1,2}:\d{2} (?:AM|PM) {2,}Route 905", out), out
    assert all(len(line) == 60 for line in out.splitlines())


def test_trip_panels_walk_row_uses_fmt_walk():
    out = "\n".join(tui.trip_panels(_stub_data([_stub_itinerary()]), 60))
    assert re.search(r"\d{1,2}:\d{2} (?:AM|PM) {2,}walk 300 m", out), out


def test_trip_panels_no_itineraries_shows_single_header_panel():
    panels = tui.trip_panels(_stub_data([]), 60)
    assert len(panels) == 1
    assert "No route found" in panels[0]
    assert "FROM A → TO B" in panels[0]


def test_animate_route_places_marker_and_redraws():
    # Cells use UNTRIMMED grid rows: two blank rows were trimmed off the sketch.
    sketch = (
        "A....B\n\n"
        "A  From A\nB  To B\no  MTS stop   *  transit   .  walk"
    )
    cells = [(2, col) for col in range(6)]
    stream = io.StringIO()
    sleeps = []
    tui.animate_route(
        sketch, cells, stream=stream, sleep=sleeps.append, marker="@", width=30
    )
    out = stream.getvalue()
    assert "\033[" in out and "@" in out
    assert "@....B" in out          # first frame: marker on the origin cell
    assert "A....@" in out          # final frame: marker on the destination cell
    assert "B  To B" in out         # legend survives the destination overwrite
    assert sleeps and all(s == 0.12 for s in sleeps)
    assert len(sleeps) == len(cells) - 1  # never sleep after the final frame
    assert out.count("\033[") == len(sleeps)  # one cursor-up per redraw


def test_animate_route_skips_escape_codes_when_disabled():
    stream = io.StringIO()
    tui.animate_route(
        "A....B", [(0, 0), (0, 5)], stream=stream,
        sleep=lambda _: 1 / 0, enabled=False, marker="@", width=30,
    )
    out = stream.getvalue()
    assert "\033[" not in out and out.count("@") == 1
    assert "A....@" in out


def test_animate_route_normalizes_trimmed_rows_and_ignores_cells_past_grid():
    sketch = (
        "A...\n....B\n\n"
        "A  From A\nB  To B\no  MTS stop   *  transit   .  walk"
    )
    cells = [(3, 0), (3, 1), (4, 2), (4, 3), (4, 4), (7, 9)]
    stream = io.StringIO()
    tui.animate_route(sketch, cells, stream=stream, enabled=False, marker="@", width=30)
    out = stream.getvalue()
    assert "....@" in out           # row 4 -> displayed row 1, col 4
    assert "marker 5/5" in out      # row 7 is past the two displayed grid rows
    assert out.count("@") == 1


def test_animate_route_caps_frames_for_long_paths():
    sketch = "\n".join(["." * 60] * 16 + ["", "A  From", "B  To", "o  legend"])
    cells = [(i % 16, i % 60) for i in range(200)]
    stream = io.StringIO()
    sleeps = []
    tui.animate_route(sketch, cells, stream=stream, sleep=sleeps.append, marker="@")
    out = stream.getvalue()
    assert 2 <= len(sleeps) <= 80   # ~10s cap at 0.12s per frame
    assert all(s == 0.12 for s in sleeps)
    frames = len(sleeps) + 1  # the final frame is not followed by a sleep
    assert f"marker {frames}/{frames}" in out
    assert "." * 19 + "@" in out   # sampled path ends on the last cell


def test_animate_route_redraw_count_strips_color_escapes():
    sketch = "A....B\n\nA  From\nB  To\no  legend"
    cells = [(0, col) for col in range(6)]
    stream = io.StringIO()
    tui.animate_route(
        sketch, cells, stream=stream, sleep=lambda _: None,
        marker="@", width=30, border_color="32",
    )
    out = stream.getvalue()
    first_panel = re.split(r"\033\[\d+A", out, maxsplit=1)[0]
    line_count = len(re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", first_panel).rstrip("\n").splitlines())
    assert f"\033[{line_count}A" in out
    assert len(re.findall(r"\033\[\d+A", out)) == len(cells) - 1


def test_animate_route_ascii_only_uses_ascii_marker_and_no_color():
    stream = io.StringIO()
    tui.animate_route(
        "A....B", [(0, 0), (0, 5)], stream=stream, enabled=False,
        width=30, ascii_only=True, border_color="32",
    )
    out = stream.getvalue()
    assert "\033[" not in out
    assert "@" in out and "◉" not in out
    assert all(ord(ch) < 128 for ch in out)
