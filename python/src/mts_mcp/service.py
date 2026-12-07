"""Plain-Python service functions shared by the MCP server and the CLI."""
from __future__ import annotations

from datetime import date

from . import geocode as geo
from . import oba
from . import router
from .fmt import fmt_time, fmt_walk, fmt_itinerary
from .gtfs import Feed
from .router import StopIndex, haversine
from .timeutil import now, parse_when

MODE = {0: "Trolley", 1: "Trolley", 2: "Rail", 3: "Bus", 4: "Ferry", 11: "Trolley"}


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


def departures_text(stop_query: str, route: str = "", at: str = "now", limit: int = 10) -> str:
    feed = _feed()
    try:
        place = _resolve(stop_query, feed)
        stop_id = place.stop_id
        stop_name = place.label
        if not stop_id:
            nearest = min(feed.stops(), key=lambda s: haversine(place.lat, place.lon, s[2], s[3]))
            stop_id, stop_name = nearest[0], nearest[1]
        d, secs = parse_when(at)
        rows = feed.departures(stop_id, d, secs, limit, route)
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
            for a in oba.arrivals(stop_id)[:limit]:
                pred = a.get("predictedArrivalTime") or a.get("scheduledArrivalTime")
                mins = a.get("minutes")
                label = a.get("routeShortName") or a.get("routeId")
                head = a.get("tripHeadsign", "")
                secs_pred = int(pred) // 1000 if pred else None
                when = fmt_time(secs_pred % 86400) if secs_pred else "?"
                lines.append(f"- {label} toward {head}: {when}" + (f" ({mins} min)" if mins is not None else ""))
        except oba.OBAError as exc:
            lines.append(f"- unavailable: {exc}")
    else:
        lines.append("")
        lines.append("(Real-time off: set OBA_BASE_URL and OBA_API_KEY once your MTS key arrives.)")
    return "\n".join(lines)


def plan_trip_text(
    origin: str,
    destination: str,
    depart_at: str = "now",
    arrive_by: str = "",
    alternatives: int = 3,
) -> str:
    feed = _feed()
    try:
        o = _resolve(origin, feed)
        dst = _resolve(destination, feed)
        o_pt, d_pt = (o.lat, o.lon), (dst.lat, dst.lon)
        if arrive_by:
            target_date, target = parse_when(arrive_by)
            best = None
            t = max(0, target - 4 * 3600)
            while t <= target:
                its = router.plan(feed, o_pt, d_pt, target_date, t, limit=1)
                if its and its[0].arrive <= target:
                    best = its[0]
                t += 300
            itineraries = [best] if best else []
            header = f"Arrive by {fmt_time(target)} on {target_date:%a %b %d}"
        else:
            when_date, secs = parse_when(depart_at)
            itineraries = router.plan(feed, o_pt, d_pt, when_date, secs, limit=max(1, alternatives))
            header = f"Departing {fmt_time(secs)} on {when_date:%a %b %d}"
    finally:
        feed.close()

    lines = [f"{o.label} -> {dst.label}", header, ""]
    if not itineraries:
        lines.append("No route found. Try widening the walk radius or another time.")
        return "\n".join(lines)
    for n, it in enumerate(itineraries, 1):
        lines.append(fmt_itinerary(it, n))
        lines.append("")
    return "\n".join(lines).rstrip()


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
        lines.append("- OneBusAway: not configured (schedules only)")
    return "\n".join(lines)
