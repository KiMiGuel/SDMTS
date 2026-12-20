"""Plain-Python service functions shared by the MCP server and the CLI."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from . import config, oba, router
from . import geocode as geo
from .fmt import fmt_itinerary, fmt_time
from .gtfs import Feed
from .mapviz import render_trip_ascii, render_trip_map, route_cells
from .router import StopIndex, haversine
from .timeutil import local_seconds, now, parse_when

MODE = {0: "Trolley", 1: "Trolley", 2: "Rail", 3: "Bus", 4: "Ferry", 11: "Trolley"}


@dataclass
class TripData:
    """Structured planner result for the TUI, including optional sketch geometry."""

    origin: geo.Place
    destination: geo.Place
    itineraries: list[router.Itinerary]
    header: str
    sketch: str
    cells: list[tuple[int, int]]


def _feed() -> Feed:
    return Feed.open()


def _resolve(query: str, feed: Feed) -> geo.Place:
    places = geo.geocode(query, feed, limit=5)
    if not places:
        raise ValueError(f"No match for {query!r}. Try a more specific address or MTS stop name.")
    return places[0]


def geocode_text(query: str) -> str:
    feed = _feed()
    try:
        places = geo.geocode(query, feed, limit=8)
    finally:
        feed.close()
    if not places:
        return f"No matches for {query!r}."
    return "\n".join(
        f"- {p.label}  ({p.lat:.5f}, {p.lon:.5f}) [{p.kind}]" for p in places
    )


def nearby_stops_text(location: str, radius_m: int = 800) -> str:
    feed = _feed()
    try:
        place = _resolve(location, feed)
        index = StopIndex(feed.stops())
        near = index.near(place.lat, place.lon, radius_m)
    finally:
        feed.close()
    best: dict[str, float] = {}
    for dist, stop in near:
        if stop[1] not in best or dist < best[stop[1]]:
            best[stop[1]] = dist
    if not best:
        return f"No stops within {radius_m} m of {place.label}."
    lines = [f"Stops within {radius_m} m of {place.label}:"]
    for name, dist in sorted(best.items(), key=lambda kv: kv[1])[:15]:
        lines.append(f"- {name}  ({dist:.0f} m)")
    return "\n".join(lines)


def routes_text(query: str = "") -> str:
    feed = _feed()
    try:
        rows = feed.routes()
    finally:
        feed.close()
    q = query.lower().strip()
    seen: dict[str, tuple[str, str, int]] = {}
    for _rid, short, long, rtype in rows:
        short, long = short or "", long or ""
        if q and q not in short.lower() and q not in long.lower():
            continue
        if short not in seen:
            seen[short] = (short, long, rtype)
    if not seen:
        return f"No routes matching {query!r}."
    lines = [f"{len(seen)} routes:" if not query else f"Routes matching {query!r}:"]
    for short, long, rtype in sorted(seen.values(), key=lambda r: (int(r[0]) if r[0].isdigit() else 9999, r[0])):
        lines.append(f"- {short}: {long} [{MODE.get(rtype, 'Transit')}]")
    return "\n".join(lines)


def _stop_ids(place: geo.Place, feed: Feed) -> list[str]:
    """All stop ids for a resolved place, busiest platform first.

    Station names span several stop entries (e.g. America Plaza has a bus stop
    with no service and two Trolley platforms), so departures must merge them.
    """
    if not place.stop_id:
        nearest = min(feed.stops(), key=lambda s: haversine(place.lat, place.lon, s[2], s[3]))
        return [nearest[0]]
    row = feed.stop(place.stop_id)
    if not row:
        return [place.stop_id]
    siblings = [
        r[0]
        for r in feed.conn.execute(
            """SELECT s.stop_id FROM stops s
               LEFT JOIN stop_times st ON st.stop_id = s.stop_id
               WHERE s.name=? GROUP BY s.stop_id
               ORDER BY COUNT(st.trip_id) DESC, s.stop_id""",
            (row[1],),
        )
    ]
    return siblings or [place.stop_id]


def departures_text(stop_query: str, route: str = "", at: str = "now", limit: int = 10) -> str:
    feed = _feed()
    try:
        place = _resolve(stop_query, feed)
        stop_ids = _stop_ids(place, feed)
        stop_id = stop_ids[0]
        stop_name = place.label if place.stop_id else feed.stop(stop_id)[1]
        d, secs = parse_when(at)
        rows: list[tuple] = []
        for sid in stop_ids:
            rows.extend(feed.departures(sid, d, secs, limit, route))
        rows.sort(key=lambda r: r[2])
        rows = rows[:limit]
        oba_ids = feed.oba_stop_ids(stop_name)
    finally:
        feed.close()
    lines = [f"Departures from {stop_name} on {d:%a %b %d} after {fmt_time(secs)}:"]
    if not rows:
        lines.append("- none found")
    for short, headsign, dep, _tid, _seq in rows:
        lines.append(f"- {fmt_time(dep)}  Route {short} toward {headsign}")
    if oba.configured():
        lines.append("")
        lines.append("Real-time:")
        try:
            realtime: list[dict] = []
            for oid in oba_ids:
                realtime.extend(oba.arrivals(oid))
            realtime.sort(
                key=lambda a: a.get("predictedArrivalTime") or a.get("scheduledArrivalTime") or 0
            )
            if not realtime:
                lines.append("- none reported")
            for a in realtime[:limit]:
                pred = a.get("predictedArrivalTime") or a.get("scheduledArrivalTime")
                mins = a.get("minutes")
                label = a.get("routeShortName") or a.get("routeId")
                head = a.get("tripHeadsign", "")
                secs_pred = int(pred) if pred else None
                when = fmt_time(local_seconds(secs_pred)) if secs_pred else "?"
                lines.append(f"- {label} toward {head}: {when}" + (f" ({mins} min)" if mins is not None else ""))
        except oba.OBAError as exc:
            lines.append(f"- unavailable: {exc}")
    else:
        lines.append("")
        lines.append("(Real-time off: add your MTS API key from the menu or with 'mts-mcp config'.)")
    return "\n".join(lines)


def _latest_feasible(plan_at, start: int, end: int, step: int = 300):
    """Latest time on the grid whose plan is feasible (feasibility must be monotone).

    Earliest-arrival is monotone non-decreasing in the departure time, so a
    binary search finds the latest departure that still makes the deadline.
    """
    lo, hi = 0, max(0, (end - start) // step)
    best = None
    while lo <= hi:
        k = (lo + hi) // 2
        it = plan_at(start + k * step)
        if it is None:
            hi = k - 1
        else:
            best = it
            lo = k + 1
    return best


def _plan_itineraries(
    feed: Feed,
    origin: str,
    destination: str,
    depart_at: str,
    arrive_by: str,
    alternatives: int,
) -> tuple[geo.Place, geo.Place, list[router.Itinerary], str]:
    o = _resolve(origin, feed)
    dst = _resolve(destination, feed)
    o_pt, d_pt = (o.lat, o.lon), (dst.lat, dst.lon)
    if arrive_by:
        target_date, target = parse_when(arrive_by)
        cutoff = max(0, target - config.ARRIVAL_BUFFER_S)
        index = StopIndex(feed.stops())

        def plan_at(t: int) -> router.Itinerary | None:
            it = router.plan_one(feed, o_pt, d_pt, target_date, t, index=index)
            return it if it is not None and it.arrive <= cutoff else None

        best = _latest_feasible(plan_at, max(0, target - 4 * 3600), target)
        itineraries = [best] if best else []
        header = f"Arrive by {fmt_time(target)} on {target_date:%a %b %d}"
    else:
        when_date, secs = parse_when(depart_at)
        itineraries = router.plan(feed, o_pt, d_pt, when_date, secs, limit=max(1, alternatives))
        header = f"Departing {fmt_time(secs)} on {when_date:%a %b %d}"
    return o, dst, itineraries, header


def plan_trip_data(
    origin: str,
    destination: str,
    depart_at: str = "now",
    arrive_by: str = "",
    alternatives: int = 4,
    sketch: bool = False,
) -> TripData:
    """Plan a trip once and return structured data for the wizard to render."""
    feed = _feed()
    try:
        o, dst, itineraries, header = _plan_itineraries(
            feed, origin, destination, depart_at, arrive_by, alternatives
        )
        sketch_text = ""
        cells: list[tuple[int, int]] = []
        if sketch and itineraries:
            sketch_text = render_trip_ascii(
                feed,
                itineraries[0],
                (o.label, o.lat, o.lon),
                (dst.label, dst.lat, dst.lon),
            )
            cells = route_cells(
                feed,
                itineraries[0],
                (o.label, o.lat, o.lon),
                (dst.label, dst.lat, dst.lon),
            )
    finally:
        feed.close()
    return TripData(
        origin=o,
        destination=dst,
        itineraries=itineraries,
        header=header,
        sketch=sketch_text,
        cells=cells,
    )


def plan_trip_text(
    origin: str,
    destination: str,
    depart_at: str = "now",
    arrive_by: str = "",
    alternatives: int = 4,
    sketch: bool = False,
) -> str:
    data = plan_trip_data(origin, destination, depart_at, arrive_by, alternatives, sketch)
    lines = [f"{data.origin.label} -> {data.destination.label}", data.header, ""]
    if not data.itineraries:
        lines.append("No route found. Try widening the walk radius or another time.")
        return "\n".join(lines)
    if data.sketch:
        lines.append(data.sketch)
        lines.append("")
    for n, it in enumerate(data.itineraries, 1):
        lines.append(fmt_itinerary(it, n))
        lines.append("")
    return "\n".join(lines).rstrip()


def plan_trip_map(
    origin: str,
    destination: str,
    depart_at: str = "now",
    arrive_by: str = "",
    out_path: str = "",
) -> tuple[Path, str]:
    """Plan a trip, render the first itinerary to an HTML map, return (path, summary)."""
    feed = _feed()
    try:
        o, dst, itineraries, header = _plan_itineraries(
            feed, origin, destination, depart_at, arrive_by, 1
        )
        if not itineraries:
            raise ValueError("No route found. Try widening the walk radius or another time.")
        path = render_trip_map(
            feed,
            itineraries[0],
            (o.label, o.lat, o.lon),
            (dst.label, dst.lat, dst.lon),
            out_path or None,
        )
    finally:
        feed.close()
    summary = f"{o.label} -> {dst.label}\n{header}\n\n{fmt_itinerary(itineraries[0])}"
    return path, summary


def status_text() -> str:
    feed = _feed()
    try:
        info = feed.feed_info()
        stops = len(feed.stops())
        routes = len({r[1] for r in feed.routes()})
        today = now().date()
        trips_today = len(feed.day_data(today).trips)
    finally:
        feed.close()
    from . import config

    lines = [
        "MTS GTFS index",
        f"- feed: {info[0] if info else 'MTS'} | version {info[1] if info else '?'} | valid {info[2] if info else '?'}-{info[3] if info else '?'}",
        f"- database: {config.DB_PATH}",
        f"- {stops} stops, {routes} routes, {trips_today} trips active today ({today})",
    ]
    if oba.configured():
        lines.append(f"- OneBusAway: configured ({config.OBA_BASE_URL})")
    else:
        lines.append("- OneBusAway: not configured (schedules only; run 'mts-mcp config')")
    return "\n".join(lines)
