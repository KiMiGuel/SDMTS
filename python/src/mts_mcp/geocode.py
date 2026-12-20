"""Geocoding via MTS stop names first, then OpenStreetMap Nominatim."""
from __future__ import annotations

from dataclasses import dataclass

from geopy.exc import GeopyError
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim

from . import config

# San Diego County bias as (lat, lon) corners; Nominatim treats it as a hint.
_VIEWBOX = [(32.40, -117.45), (33.25, -116.55)]

_geocoder = Nominatim(user_agent=config.USER_AGENT, timeout=20)
# Nominatim's usage policy: at most one request per second.
_geocode = RateLimiter(_geocoder.geocode, min_delay_seconds=1.1)
_nominatim_cache: dict[tuple[str, int], list[Place]] = {}


@dataclass
class Place:
    label: str
    lat: float
    lon: float
    kind: str  # "stop" | "address" | "coords"
    stop_id: str | None = None


def _nominatim(query: str, limit: int) -> list[Place]:
    key = (query.casefold(), limit)
    if key in _nominatim_cache:
        return list(_nominatim_cache[key])
    try:
        results = _geocode(query, exactly_one=False, limit=limit, viewbox=_VIEWBOX)
    except (GeopyError, OSError, ValueError):
        return []
    if not results:
        return []
    if not isinstance(results, list):
        results = [results]
    places = [
        Place(r.address, r.latitude, r.longitude, "address")
        for r in results
        if r.latitude is not None and r.longitude is not None
    ]
    if len(_nominatim_cache) >= 256:
        _nominatim_cache.pop(next(iter(_nominatim_cache)))
    _nominatim_cache[key] = places
    return list(places)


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
    exact: list[Place] = []
    if feed is not None:
        partial: list[Place] = []
        for stop_id, name, lat, lon in feed.search_stops(q, limit):
            place = Place(name, lat, lon, "stop", stop_id)
            if q.lower() == name.lower():
                exact.append(place)
            else:
                partial.append(place)
        out = exact + partial

    if not exact and len(out) < limit:
        out.extend(_nominatim(q, limit - len(out)))
    return out[:limit]
