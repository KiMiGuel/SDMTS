from datetime import date
from pathlib import Path

from mts_mcp import router
from mts_mcp.gtfs import Feed
from mts_mcp.mapviz import render_trip_ascii, render_trip_map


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


def test_render_trip_ascii_sketch():
    feed, o, d, itineraries = _plan()
    try:
        text = render_trip_ascii(
            feed,
            itineraries[0],
            ("Otay Mesa Transit Center", o[2], o[3]),
            ("Iris Avenue Transit Center", d[2], d[3]),
        )
    finally:
        feed.close()
    assert "Otay Mesa Transit Center" in text
    assert "Iris Avenue Transit Center" in text
    assert "A" in text and "B" in text
    assert any(ch in text for ch in "*.")
    assert "o" in text


def test_render_trip_map_shows_intermediate_arrivals(tmp_path: Path):
    feed, o, d, itineraries = _plan()
    try:
        ride = next(leg for leg in itineraries[0].legs if leg.kind == "ride")
        ids = [
            r[0]
            for r in feed.conn.execute(
                "SELECT stop_id FROM stop_times WHERE trip_id=? ORDER BY seq", (ride.trip_id,)
            )
        ]
        i, j = ids.index(ride.from_stop_id), ids.index(ride.to_stop_id)
        between = ids[i + 1 : j]
        assert between, "demo trip should have intermediate stops"
        names = {feed.stop(sid)[1] for sid in between}
        out = render_trip_map(
            feed,
            itineraries[0],
            ("Otay Mesa Transit Center", o[2], o[3]),
            ("Iris Avenue Transit Center", d[2], d[3]),
            tmp_path / "trip.html",
        )
    finally:
        feed.close()

    html = out.read_text()
    assert any(name in html for name in names)
