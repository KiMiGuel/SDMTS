"""Interactive HTML trip maps rendered with folium."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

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


def _trip_stop_ids(feed: Feed, trip_id: str) -> list[str]:
    rows = feed.conn.execute(
        "SELECT stop_id FROM stop_times WHERE trip_id=? ORDER BY seq", (trip_id,)
    )
    return [r[0] for r in rows]


def _default_path() -> Path:
    maps = config.DATA_DIR / "maps"
    maps.mkdir(parents=True, exist_ok=True)
    return maps / f"trip-{datetime.now():%Y%m%d-%H%M%S}.html"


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

        ids = _trip_stop_ids(feed, leg.trip_id)
        if leg.from_stop_id not in ids or leg.to_stop_id not in ids:
            continue
        i, j = ids.index(leg.from_stop_id), ids.index(leg.to_stop_id)
        segment = ids[i : j + 1] if i <= j else ids[j : i + 1]
        coords = [c for c in (_stop_coord(feed, sid) for sid in segment) if c]
        if len(coords) < 2:
            continue
        points += coords
        folium.PolyLine(
            coords,
            color=RIDE_COLOR,
            weight=5,
            tooltip=f"Route {leg.route} toward {leg.headsign}",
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
