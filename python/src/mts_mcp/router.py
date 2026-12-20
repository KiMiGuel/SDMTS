"""Earliest-arrival trip planning over MTS GTFS.

A lightweight RAPTOR-style search: board each trip at most once, relax all
downstream stops, and allow walking transfers between nearby stops. Good
enough for personal trip planning without running an OpenTripPlanner server.
"""
from __future__ import annotations

import heapq
import math
from dataclasses import dataclass
from datetime import date

from . import config
from .gtfs import DayData, Feed

EARTH_R_M = 6371000.0
INF = float("inf")


def haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_R_M * math.asin(math.sqrt(a))


class StopIndex:
    """Spatial grid for fast 'stops within X meters' queries."""

    def __init__(self, stops: list[tuple[str, str, float, float]], cell_deg: float = 0.005):
        self.cell = cell_deg
        self.grid: dict[tuple[int, int], list[tuple[str, str, float, float]]] = {}
        for s in stops:
            self.grid.setdefault((int(s[2] // cell_deg), int(s[3] // cell_deg)), []).append(s)
        self._near_cache: dict[tuple[float, float, float], list[tuple[float, tuple[str, str, float, float]]]] = {}

    def near(self, lat: float, lon: float, radius_m: float) -> list[tuple[float, tuple[str, str, float, float]]]:
        cache_key = (lat, lon, radius_m)
        cached = self._near_cache.get(cache_key)
        if cached is not None:
            return cached
        deg_lat = radius_m / 111320.0
        deg_lon = radius_m / (111320.0 * max(math.cos(math.radians(lat)), 1e-6))
        n_lat = int(deg_lat // self.cell) + 1
        n_lon = int(deg_lon // self.cell) + 1
        c_lat, c_lon = int(lat // self.cell), int(lon // self.cell)
        out = []
        for i in range(c_lat - n_lat, c_lat + n_lat + 1):
            for j in range(c_lon - n_lon, c_lon + n_lon + 1):
                for s in self.grid.get((i, j), ()):
                    d = haversine(lat, lon, s[2], s[3])
                    if d <= radius_m:
                        out.append((d, s))
        out.sort(key=lambda x: x[0])
        self._near_cache[cache_key] = out
        return out


@dataclass
class Leg:
    kind: str  # "walk" | "ride"
    from_name: str
    to_name: str
    depart: int
    arrive: int
    distance_m: float = 0.0
    route: str = ""
    headsign: str = ""
    trip_id: str = ""
    from_stop_id: str = ""
    to_stop_id: str = ""


@dataclass
class Itinerary:
    legs: list[Leg]

    @property
    def depart(self) -> int:
        return self.legs[0].depart

    @property
    def arrive(self) -> int:
        return self.legs[-1].arrive

    @property
    def duration(self) -> int:
        return self.arrive - self.depart

    @property
    def rides(self) -> int:
        return sum(1 for leg in self.legs if leg.kind == "ride")

    @property
    def transfers(self) -> int:
        return max(0, self.rides - 1)

    @property
    def walk_m(self) -> float:
        return sum(leg.distance_m for leg in self.legs if leg.kind == "walk")

    def signature(self) -> str:
        return "|".join(leg.trip_id for leg in self.legs if leg.kind == "ride")


def _search(
    day: DayData,
    index: StopIndex,
    origin: tuple[float, float],
    dest: tuple[float, float],
    depart: int,
    max_walk_m: float,
    transfer_walk_m: float,
    max_rides: int,
) -> Itinerary | None:
    access = index.near(origin[0], origin[1], max_walk_m)
    egress = index.near(dest[0], dest[1], max_walk_m)
    if not access or not egress:
        return None

    name = day.stop_name
    best: dict[str, int] = {}
    rides: dict[str, int] = {}
    parent: dict[str, tuple] = {}
    pq: list[tuple[int, str]] = []

    for dist, stop in access:
        walk = int(dist / config.WALK_SPEED_MPS)
        arrive = depart + walk
        if arrive < best.get(stop[0], INF):
            best[stop[0]] = arrive
            rides[stop[0]] = 0
            parent[stop[0]] = ("origin", stop[0], int(dist))
            heapq.heappush(pq, (arrive, stop[0]))

    boarded: set[str] = set()
    neighbors: dict[str, list] = {}

    while pq:
        t, sid = heapq.heappop(pq)
        if t > best.get(sid, INF):
            continue

        # walking transfers
        if sid not in neighbors:
            neighbors[sid] = index.near(*day.stop_coord[sid], transfer_walk_m)
        for dist, other in neighbors[sid]:
            if other[0] == sid:
                continue
            nt = t + int(dist / config.WALK_SPEED_MPS)
            if nt < best.get(other[0], INF):
                best[other[0]] = nt
                rides[other[0]] = rides[sid]
                parent[other[0]] = ("walk", sid, int(dist))
                heapq.heappush(pq, (nt, other[0]))

        # board trips (keep a buffer when changing vehicles)
        if rides.get(sid, 0) >= max_rides:
            continue
        board_buffer = config.TRANSFER_BUFFER_S if rides.get(sid, 0) else 0
        for tid, idx in day.stop_trips.get(sid, ()):
            if tid in boarded or tid not in day.trip_stops:
                continue
            trip = day.trip_stops[tid]
            _, _, dep = trip[idx]
            if dep is None or dep < t + board_buffer:
                continue
            boarded.add(tid)
            for j in range(idx + 1, len(trip)):
                nsid, narr, _ = trip[j]
                if narr is None:
                    continue
                if narr < best.get(nsid, INF):
                    best[nsid] = narr
                    rides[nsid] = rides[sid] + 1
                    parent[nsid] = ("ride", tid, sid, dep)
                    heapq.heappush(pq, (narr, nsid))

    chosen = None
    for dist, stop in egress:
        if stop[0] in best:
            total = best[stop[0]] + int(dist / config.WALK_SPEED_MPS)
            if chosen is None or total < chosen[0]:
                chosen = (total, stop[0], int(dist))
    if chosen is None:
        return None

    arrive, sid, egress_m = chosen
    legs: list[Leg] = [
        Leg("walk", name[sid], "destination", best[sid], arrive, egress_m, from_stop_id=sid)
    ]
    while sid in parent:
        p = parent[sid]
        if p[0] == "ride":
            _, tid, board_stop, board_dep = p
            meta = day.trips[tid]
            legs.append(
                Leg(
                    "ride", name[board_stop], name[sid], board_dep, best[sid],
                    route=meta["route_short"], headsign=meta["headsign"], trip_id=tid,
                    from_stop_id=board_stop, to_stop_id=sid,
                )
            )
            sid = board_stop
        elif p[0] == "walk":
            _, from_stop, dist = p
            legs.append(
                Leg(
                    "walk", name[from_stop], name[sid], best[from_stop], best[sid], dist,
                    from_stop_id=from_stop, to_stop_id=sid,
                )
            )
            sid = from_stop
        else:  # origin
            _, to_stop, dist = p
            legs.append(
                Leg("walk", "origin", name[to_stop], depart, best[to_stop], dist, to_stop_id=to_stop)
            )
            break
    legs.reverse()

    merged: list[Leg] = []
    for leg in legs:
        if merged and leg.kind == "walk" and merged[-1].kind == "walk":
            merged[-1].to_name = leg.to_name
            merged[-1].arrive = leg.arrive
            merged[-1].distance_m += leg.distance_m
            merged[-1].to_stop_id = leg.to_stop_id
        else:
            merged.append(leg)
    return Itinerary(merged)


def plan_one(
    feed: Feed,
    origin: tuple[float, float],
    dest: tuple[float, float],
    service_date: date,
    depart: int,
    max_walk_m: float = 800,
    transfer_walk_m: float = 400,
    max_rides: int = 4,
    index: StopIndex | None = None,
) -> Itinerary | None:
    """Earliest-arrival itinerary from `depart`, including walk-only options.

    `index` can be reused across calls; arrival is monotone non-decreasing in
    `depart`, which makes this safe to binary-search.
    """
    day = feed.day_data(service_date)
    idx = index or StopIndex(feed.stops())
    return _search(day, idx, origin, dest, depart, max_walk_m, transfer_walk_m, max_rides)


def plan(
    feed: Feed,
    origin: tuple[float, float],
    dest: tuple[float, float],
    service_date: date,
    depart: int,
    max_walk_m: float = 800,
    transfer_walk_m: float = 400,
    max_rides: int = 4,
    limit: int = 3,
) -> list[Itinerary]:
    """Return up to `limit` successive earliest-arrival itineraries."""
    day = feed.day_data(service_date)
    index = StopIndex(feed.stops())
    results: list[Itinerary] = []
    seen: set[str] = set()
    t = depart
    for _ in range(limit * 3):
        if len(results) >= limit:
            break
        it = _search(day, index, origin, dest, t, max_walk_m, transfer_walk_m, max_rides)
        if it is None:
            break
        sig = it.signature()
        if sig and sig not in seen:
            seen.add(sig)
            results.append(it)
        first_ride = next((leg for leg in it.legs if leg.kind == "ride"), None)
        if first_ride is None:
            break
        t = first_ride.depart + 60
    return results
