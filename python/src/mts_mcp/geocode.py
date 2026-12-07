"""Geocoding via MTS stop names first, then OpenStreetMap Nominatim."""
from __future__ import annotations

import json
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass

from . import config

_last_call = 0.0


@dataclass
class Place:
    label: str
    lat: float
    lon: float
    kind: str  # "stop" | "address" | "coords"
    stop_id: str | None = None


def _nominatim(query: str, limit: int) -> list[Place]:
    global _last_call
    wait = 1.1 - (time.monotonic() - _last_call)
    if wait > 0:
        time.sleep(wait)
    params = {
        "format": "jsonv2",
        "q": query,
        "limit": str(limit),
        # bias results toward San Diego county without hard-bounding
        "viewbox": "-117.45,32.40,-116.55,33.25",
    }
    url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": config.USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
    except Exception:
        return []
    _last_call = time.monotonic()
    return [Place(r["display_name"], float(r["lat"]), float(r["lon"]), "address") for r in data]


def geocode(query: str, feed=None, limit: int = 5) -> list[Place]:
    """Resolve free text to candidate places: 'lat,lon', MTS stops, or addresses."""
    q = query.strip()
    if not q:
        return []

    if "," in q:
        parts = q.split(",")
        try:
            lat, lon = float(parts[0]), float(parts[1])
        except ValueError:
            pass
        else:
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return [Place(f"{lat:.5f}, {lon:.5f}", lat, lon, "coords")]

    out: list[Place] = []
    if feed is not None:
        exact, partial = [], []
        for stop_id, name, lat, lon in feed.search_stops(q, limit):
            place = Place(name, lat, lon, "stop", stop_id)
            if q.lower() == name.lower():
                exact.append(place)
            else:
                partial.append(place)
        out = exact + partial

    if len(out) < limit:
        out.extend(_nominatim(q, limit - len(out)))
    return out[:limit]
