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
    assert utf8.splitlines()[0] == "┌" + "─" * 22 + "┐"
    assert ascii_.splitlines()[0] == "+" + "-" * 22 + "+"
    assert all(len(line) == 24 for line in utf8.splitlines())
    assert "A . . B" in utf8


def test_panel_truncates_long_line_to_width():
    out = tui.panel("T", ["x" * 100], 20)
    assert all(len(line) == 20 for line in out.splitlines())
    assert "…" in out


def test_fit_truncates_with_ellipsis_and_drops_ansi():
    assert tui.fit("x" * 10, 5) == "xxxx…"
    assert tui.fit("abc", 3) == "abc"
    assert tui.fit("\033[31mred\033[0m", 10) == "red"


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
    assert "From A" in out and "To B" in out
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
    assert "From A" in panels[0] and "To B" in panels[0]
