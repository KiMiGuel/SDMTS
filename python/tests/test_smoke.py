from datetime import date

from mts_mcp import router
from mts_mcp.fmt import fmt_time
from mts_mcp.router import StopIndex, haversine
from mts_mcp.timeutil import parse_when


def test_haversine_one_degree_latitude():
    d = haversine(32.0, -117.0, 33.0, -117.0)
    assert abs(d - 111195) < 1112  # ~111.2 km per degree, within 1%


def test_stop_index_radius():
    stops = [
        ("a", "A", 32.7000, -117.0000),
        ("b", "B", 32.7005, -117.0000),  # ~56 m north
        ("c", "C", 32.8000, -117.0000),  # ~11 km north
    ]
    index = StopIndex(stops)
    names = [s[1] for _, s in index.near(32.7, -117.0, 300)]
    assert "A" in names and "B" in names and "C" not in names


def test_parse_when():
    d, secs = parse_when("08:30")
    assert secs == 8 * 3600 + 30 * 60
    d, secs = parse_when("2026-12-08T08:00")
    assert d == date(2026, 12, 8) and secs == 8 * 3600
    d, secs = parse_when("2026-12-08")  # date-only defaults to 8 AM
    assert d == date(2026, 12, 8) and secs == 8 * 3600


def test_fmt_time():
    assert fmt_time(8 * 3600 + 5 * 60) == "8:05 AM"
    assert fmt_time(25 * 3600) == "1:00 AM (+1d)"


def test_plan_otay_mesa_to_iris():
    """Integration test against the real MTS feed."""
    from mts_mcp.gtfs import Feed

    feed = Feed.open()
    try:
        by_name = {s[1]: s for s in feed.stops()}
        o = by_name["Otay Mesa Transit Center"]
        d = by_name["Iris Avenue Transit Center"]
        itineraries = router.plan(
            feed, (o[2], o[3]), (d[2], d[3]), date(2026, 12, 8), 8 * 3600, limit=1
        )
    finally:
        feed.close()
    assert itineraries
    it = itineraries[0]
    assert it.rides >= 1
    assert it.duration > 0
