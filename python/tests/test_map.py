from datetime import date
from pathlib import Path

from mts_mcp import router
from mts_mcp.gtfs import Feed
from mts_mcp.mapviz import render_trip_map


def _plan():
    feed = Feed.open()
    by_name = {s[1]: s for s in feed.stops()}
    o = by_name["Otay Mesa Transit Center"]
    d = by_name["Iris Avenue Transit Center"]
    itineraries = router.plan(
        feed, (o[2], o[3]), (d[2], d[3]), date(2026, 12, 8), 8 * 3600, limit=1
    )
    return feed, o, d, itineraries


def test_render_trip_map(tmp_path: Path):
    feed, o, d, itineraries = _plan()
    try:
        assert itineraries
        out = render_trip_map(
            feed,
            itineraries[0],
            ("Otay Mesa Transit Center", o[2], o[3]),
            ("Iris Avenue Transit Center", d[2], d[3]),
            tmp_path / "trip.html",
        )
    finally:
        feed.close()

    assert out.exists()
    html = out.read_text()
    assert "<html" in html.lower()
    assert "Otay Mesa Transit Center" in html
    assert "Iris Avenue Transit Center" in html
    assert "polyline" in html.lower()
