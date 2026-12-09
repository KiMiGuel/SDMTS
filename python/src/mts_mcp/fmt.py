"""Small formatting helpers shared by the CLI and MCP tools."""
from __future__ import annotations

from . import config
from .router import Itinerary


def fmt_time(secs: int) -> str:
    day, s = divmod(secs, 86400)
    h, m = divmod(s // 60, 60)
    h12 = h % 12 or 12
    out = f"{h12}:{m:02d} {'AM' if h < 12 else 'PM'}"
    if day:
        out += f" (+{day}d)"
    return out


def fmt_walk(meters: float) -> str:
    return f"{meters / 1000:.1f} km" if meters >= 1000 else f"{int(meters)} m"


def fmt_itinerary(it: Itinerary, number: int | None = None) -> str:
    head = f"Option {number}:" if number else "Option:"
    lines = [head]
    for leg in it.legs:
        if leg.kind == "walk":
            dest = "your destination" if leg.to_name == "destination" else leg.to_name
            lines.append(f"  {fmt_time(leg.depart)}  walk {fmt_walk(leg.distance_m)} -> {dest}")
        else:
            lines.append(
                f"  {fmt_time(leg.depart)}  Route {leg.route} toward {leg.headsign}"
                f"  (arrive {fmt_time(leg.arrive)} at {leg.to_name})"
            )
    arrive = f"  Arrive {fmt_time(it.arrive)}"
    if config.ARRIVAL_BUFFER_S:
        arrive += (
            f" (allow {config.ARRIVAL_BUFFER_S // 60} min buffer"
            f" -> {fmt_time(it.arrive + config.ARRIVAL_BUFFER_S)})"
        )
    lines.append(
        f"{arrive} | {it.duration // 60} min total"
        f" | {it.transfers} transfer(s) | walk {fmt_walk(it.walk_m)}"
    )
    return "\n".join(lines)
