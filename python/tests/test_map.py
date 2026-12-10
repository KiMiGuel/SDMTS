from datetime import date
from itertools import pairwise
from pathlib import Path

from mts_mcp import router
from mts_mcp.gtfs import Feed
from mts_mcp.mapviz import _sketch_grid, render_trip_ascii, render_trip_map, route_cells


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


def test_route_cells_matches_the_sketch():
    feed, o, d, itineraries = _plan()
    origin = ("Otay Mesa Transit Center", o[2], o[3])
    dest = ("Iris Avenue Transit Center", d[2], d[3])
    try:
        cells = route_cells(feed, itineraries[0], origin, dest)
        grid, _ = _sketch_grid(feed, itineraries[0], origin, dest)
        text = render_trip_ascii(feed, itineraries[0], origin, dest)
    finally:
        feed.close()

    assert len(cells) >= 2 and cells[0] != cells[-1]
    assert grid[cells[0][0]][cells[0][1]] == "A"
    assert grid[cells[-1][0]][cells[-1][1]] == "B"
    for r, c in cells:
        assert 0 <= r < len(grid) and 0 <= c < len(grid[0])
        assert grid[r][c] in "Ao*.B"
    assert any(grid[r][c] == "o" for r, c in cells)

    assert "Otay Mesa Transit Center" in text
    assert "Iris Avenue Transit Center" in text
    assert "A" in text and "B" in text
    assert "o  MTS stop   *  transit   .  walk" in text


def test_route_cells_cover_every_painted_cell_in_path_order():
    feed, o, d, itineraries = _plan()
    origin = ("Otay Mesa Transit Center", o[2], o[3])
    dest = ("Iris Avenue Transit Center", d[2], d[3])
    try:
        grid, cells = _sketch_grid(feed, itineraries[0], origin, dest)
    finally:
        feed.close()

    painted = {
        (r, c) for r, row in enumerate(grid) for c, ch in enumerate(row) if ch != " "
    }
    # Overlapping stops/backtracking segments are not dropped.
    assert set(cells) == painted
    # No cell is repeated back-to-back.
    assert all(a != b for a, b in pairwise(cells))
    # _display_cells infers the trimmed-row offset from the topmost cell, so it
    # must be the topmost painted row.
    assert min(r for r, _ in cells) == min(r for r, _ in painted)


def test_route_cells_stay_inside_degenerate_grid():
    feed, o, d, itineraries = _plan()
    origin = ("Otay Mesa Transit Center", o[2], o[3])
    dest = ("Iris Avenue Transit Center", d[2], d[3])
    try:
        cells = route_cells(feed, itineraries[0], origin, dest, width=8, height=2)
        grid, _ = _sketch_grid(feed, itineraries[0], origin, dest, width=8, height=2)
        text = render_trip_ascii(feed, itineraries[0], origin, dest, width=8, height=2)
    finally:
        feed.close()

    # height=2 rounds the bottom-most point onto row 2, which is off-grid: the
    # origin endpoint must be omitted instead of clamped into the grid.
    flat = "".join("".join(row) for row in grid)
    assert "A" not in flat
    assert "B" in flat

    assert cells
    for r, c in cells:
        assert 0 <= r < len(grid), (r, c)
        assert 0 <= c < len(grid[0]), (r, c)
        assert grid[r][c] in "Ao*.B"
    assert "B" in text
    assert "o  MTS stop   *  transit   .  walk" in text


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
