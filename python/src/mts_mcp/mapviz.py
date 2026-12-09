"""Interactive HTML trip maps rendered with folium."""
from __future__ import annotations

import itertools
import math
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import folium

from . import config
from .fmt import fmt_time
from .gtfs import Feed
from .router import Itinerary

WALK_COLOR = "#6b7280"
RIDE_COLOR = "#d81e05"  # MTS red


def _stop_coord(feed: Feed, stop_id: str) -> tuple[float, float] | None:
    row = feed.stop(stop_id)
    return (row[2], row[3]) if row else None


def _trip_stops(feed: Feed, trip_id: str) -> list[tuple[str, int | None, int | None]]:
    rows = feed.conn.execute(
        "SELECT stop_id, arr, dep FROM stop_times WHERE trip_id=? ORDER BY seq", (trip_id,)
    )
    return list(rows)


def _default_path() -> Path:
    maps = config.DATA_DIR / "maps"
    maps.mkdir(parents=True, exist_ok=True)
    return maps / f"trip-{datetime.now(ZoneInfo(config.TIMEZONE)):%Y%m%d-%H%M%S}.html"


def render_trip_map(
    feed: Feed,
    itinerary: Itinerary,
    origin: tuple[str, float, float],
    destination: tuple[str, float, float],
    out_path: str | Path | None = None,
) -> Path:
    """Render one itinerary to an interactive Leaflet map and return the file path."""
    o_label, o_lat, o_lon = origin
    d_label, d_lat, d_lon = destination
    m = folium.Map(
        location=((o_lat + d_lat) / 2, (o_lon + d_lon) / 2),
        zoom_start=12,
        tiles="OpenStreetMap",
    )
    folium.Marker(
        (o_lat, o_lon), tooltip="Origin", popup=f"Origin: {o_label}", icon=folium.Icon(color="green")
    ).add_to(m)
    folium.Marker(
        (d_lat, d_lon),
        tooltip="Destination",
        popup=f"Destination: {d_label}",
        icon=folium.Icon(color="red"),
    ).add_to(m)

    points: list[tuple[float, float]] = [(o_lat, o_lon), (d_lat, d_lon)]
    for leg in itinerary.legs:
        if leg.kind == "walk":
            start = _stop_coord(feed, leg.from_stop_id) if leg.from_stop_id else (o_lat, o_lon)
            end = _stop_coord(feed, leg.to_stop_id) if leg.to_stop_id else (d_lat, d_lon)
            if not start or not end:
                continue
            points += [start, end]
            folium.PolyLine(
                [start, end],
                color=WALK_COLOR,
                weight=3,
                opacity=0.8,
                tooltip=f"{fmt_time(leg.depart)} walk {leg.distance_m:.0f} m",
            ).add_to(m)
            continue

        trip = _trip_stops(feed, leg.trip_id)
        ids = [r[0] for r in trip]
        if leg.from_stop_id not in ids or leg.to_stop_id not in ids:
            continue
        i, j = ids.index(leg.from_stop_id), ids.index(leg.to_stop_id)
        segment = trip[i : j + 1] if i <= j else trip[j : i + 1]
        coords = [c for c in (_stop_coord(feed, r[0]) for r in segment) if c]
        if len(coords) < 2:
            continue
        points += coords
        folium.PolyLine(
            coords,
            color=RIDE_COLOR,
            weight=5,
            tooltip=f"Route {leg.route} toward {leg.headsign}",
        ).add_to(m)
        for sid, arr, dep in segment[1:-1]:
            pt = _stop_coord(feed, sid)
            t = arr if arr is not None else dep
            if not pt or t is None:
                continue
            folium.CircleMarker(
                pt,
                radius=3,
                color=RIDE_COLOR,
                weight=1,
                fill=True,
                fill_opacity=0.7,
                popup=f"{fmt_time(t)} - {feed.stop(sid)[1]}",
            ).add_to(m)
        folium.CircleMarker(
            coords[0],
            radius=6,
            color=RIDE_COLOR,
            fill=True,
            popup=f"Board {fmt_time(leg.depart)}: {leg.from_name}",
        ).add_to(m)
        folium.CircleMarker(
            coords[-1],
            radius=6,
            color=RIDE_COLOR,
            fill=True,
            popup=f"Alight {fmt_time(leg.arrive)}: {leg.to_name}",
        ).add_to(m)

    lats = [p[0] for p in points]
    lons = [p[1] for p in points]
    m.fit_bounds([[min(lats), min(lons)], [max(lats), max(lons)]])

    path = Path(out_path) if out_path else _default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(path))
    return path


def _leg_points(
    feed: Feed,
    leg,
    origin_pt: tuple[float, float],
    destination_pt: tuple[float, float],
) -> list[tuple[float, float]]:
    """Coordinates along one leg, from the origin/destination or the stop sequence."""
    if leg.kind == "walk":
        start = _stop_coord(feed, leg.from_stop_id) if leg.from_stop_id else origin_pt
        end = _stop_coord(feed, leg.to_stop_id) if leg.to_stop_id else destination_pt
        return [p for p in (start, end) if p]

    trip = _trip_stops(feed, leg.trip_id)
    ids = [r[0] for r in trip]
    if leg.from_stop_id not in ids or leg.to_stop_id not in ids:
        return []
    i, j = ids.index(leg.from_stop_id), ids.index(leg.to_stop_id)
    segment = trip[i : j + 1] if i <= j else trip[j : i + 1]
    return [p for p in (_stop_coord(feed, r[0]) for r in segment) if p]


def _bresenham(a: tuple[int, int], b: tuple[int, int]):
    (r0, c0), (r1, c1) = a, b
    dr, dc = abs(r1 - r0), abs(c1 - c0)
    sr = 1 if r0 < r1 else -1
    sc = 1 if c0 < c1 else -1
    err = dr - dc
    r, c = r0, c0
    while True:
        yield r, c
        if r == r1 and c == c1:
            return
        e2 = 2 * err
        if e2 > -dc:
            err -= dc
            r += sr
        if e2 < dr:
            err += dr
            c += sc


def _sketch_grid(
    feed: Feed,
    itinerary: Itinerary,
    origin: tuple[str, float, float],
    destination: tuple[str, float, float],
    width: int = 64,
    height: int = 16,
) -> tuple[list[list[str]], list[tuple[int, int]]]:
    """Return the untrimmed sketch grid and its ordered (row, col) marker cells."""
    _, o_lat, o_lon = origin
    _, d_lat, d_lon = destination
    o_pt, d_pt = (o_lat, o_lon), (d_lat, d_lon)

    legs: list[tuple[str, list[tuple[float, float]]]] = []
    for leg in itinerary.legs:
        pts = _leg_points(feed, leg, o_pt, d_pt)
        if pts:
            legs.append((leg.kind, pts))
    all_pts = [p for _, pts in legs for p in pts] + [o_pt, d_pt]
    if len(all_pts) < 2:
        return [], []

    lat_min, lat_max = min(p[0] for p in all_pts), max(p[0] for p in all_pts)
    lon_min, lon_max = min(p[1] for p in all_pts), max(p[1] for p in all_pts)
    mid = math.radians((lat_min + lat_max) / 2)
    span_x = max((lon_max - lon_min) * math.cos(mid), 1e-9)
    span_y = max(lat_max - lat_min, 1e-9)
    scale = min((width - 1) / span_x, (height - 1) / span_y)
    pad_x = (width - span_x * scale) / 2
    pad_y = (height - span_y * scale) / 2

    def to_cell(lat: float, lon: float) -> tuple[int, int]:
        col = round((lon - lon_min) * math.cos(mid) * scale + pad_x)
        row = round((lat_max - lat) * scale + pad_y)
        return row, col

    grid = [[" "] * width for _ in range(height)]

    def in_grid(cell: tuple[int, int]) -> bool:
        row, col = cell
        return 0 <= row < height and 0 <= col < width

    def put(row: int, col: int, ch: str, overwrite: bool = False) -> bool:
        if in_grid((row, col)) and (overwrite or grid[row][col] == " "):
            grid[row][col] = ch
            return True
        return False

    o_cell = to_cell(*o_pt)
    d_cell = to_cell(*d_pt)
    cells: list[tuple[int, int]] = []

    def record(row: int, col: int) -> None:
        """Append a marker cell in path order: in-grid and not a repeat."""
        if in_grid((row, col)) and (not cells or cells[-1] != (row, col)):
            cells.append((row, col))

    # The origin opens the path; the first Bresenham step repeats it and is
    # deduplicated by `record`.
    record(*o_cell)
    for kind, pts in legs:
        leg_cells = [to_cell(*p) for p in pts]
        ch = "." if kind == "walk" else "*"
        for a, b in itertools.pairwise(leg_cells):
            for row, col in _bresenham(a, b):
                put(row, col, ch)
                record(row, col)

    # Intermediate stops are segment endpoints, so they are already recorded in
    # path order above; this pass only paints the `o` glyph over the route.
    for kind, pts in legs:
        if kind != "ride":
            continue
        for p in pts[1:-1]:
            row, col = to_cell(*p)
            put(row, col, "o", overwrite=True)

    # The destination closes the path; it is deduplicated when the last leg
    # already ended there.
    record(*d_cell)
    put(*o_cell, "A", overwrite=True)
    put(*d_cell, "B", overwrite=True)
    return grid, cells


def render_trip_ascii(
    feed: Feed,
    itinerary: Itinerary,
    origin: tuple[str, float, float],
    destination: tuple[str, float, float],
    width: int = 64,
    height: int = 16,
) -> str:
    """Draw the route on a character grid: A=start, B=end, o=stop, *=transit, .=walk."""
    o_label, _, _ = origin
    d_label, _, _ = destination
    grid, _ = _sketch_grid(feed, itinerary, origin, destination, width, height)
    if not grid:
        return ""

    lines = ["".join(r).rstrip() for r in grid]
    while lines and not lines[0]:
        lines.pop(0)
    while lines and not lines[-1]:
        lines.pop()
    lines += [
        "",
        f"A  {o_label}",
        f"B  {d_label}",
        "o  MTS stop   *  transit   .  walk",
    ]
    return "\n".join(lines)


def route_cells(
    feed: Feed,
    itinerary: Itinerary,
    origin: tuple[str, float, float],
    destination: tuple[str, float, float],
    width: int = 64,
    height: int = 16,
) -> list[tuple[int, int]]:
    """Ordered (row, col) marker cells along the ASCII sketch: origin first, destination last."""
    return _sketch_grid(feed, itinerary, origin, destination, width, height)[1]
