"""Boxed panels for the interactive trip wizard (stdlib only).

Fallbacks are explicit: ``ascii_only`` swaps box glyphs for ``+---+|`` and
uses ASCII truncation; color is only emitted by :func:`panel` when a color
code is supplied and ASCII mode is off.
"""
from __future__ import annotations

import re

from . import fmt
from .router import Itinerary
from .service import TripData

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NO_ROUTE = "No route found. Try widening the walk radius or another time."


def _truncate(line: str, width: int, ellipsis: str) -> str:
    clean = _ANSI.sub("", line)
    if width <= 0:
        return ""
    if len(clean) <= width:
        return clean
    if width < len(ellipsis):
        return clean[:width]
    return clean[: width - len(ellipsis)] + ellipsis


def fit(line: str, width: int) -> str:
    """Trim `line` to `width` display chars with a trailing ellipsis."""
    return _truncate(line, width, "…")


def panel(
    title: str,
    lines: list[str],
    width: int = 72,
    *,
    border_color: str = "",
    ascii_only: bool = False,
) -> str:
    """Render a bordered panel whose rows are exactly `width` columns wide."""
    inner = width - 2
    text_width = max(0, inner - 2)
    ellipsis = "..." if ascii_only else "…"
    if ascii_only:
        top_left = top_right = bottom_left = bottom_right = "+"
        side = "|"
        horizontal = "-"
        divider = "+" + horizontal * inner + "+"
    else:
        top_left, top_right, bottom_left, bottom_right, side = "┌", "┐", "└", "┘", "│"
        horizontal = "─"
        divider = "├" + horizontal * inner + "┤"

    rows = [
        top_left + horizontal * inner + top_right,
        side + " " + _truncate(title, text_width, ellipsis).ljust(text_width) + " " + side,
        divider,
    ]
    for line in lines:
        rows.append(side + " " + _truncate(line, text_width, ellipsis).ljust(text_width) + " " + side)
    rows.append(bottom_left + horizontal * inner + bottom_right)

    if border_color and not ascii_only:
        for index in (0, 1, 2, len(rows) - 1):
            rows[index] = f"\033[{border_color}m{rows[index]}\033[0m"
    return "\n".join(rows)


def _option_lines(it: Itinerary) -> list[str]:
    lines: list[str] = []
    for leg in it.legs:
        when = fmt.fmt_time(leg.depart)
        if leg.kind == "walk":
            dest = "your destination" if leg.to_name == "destination" else leg.to_name
            detail = f"walk {fmt.fmt_walk(leg.distance_m)} -> {dest}"
        else:
            detail = (
                f"Route {leg.route} toward {leg.headsign}"
                f"  (arrive {fmt.fmt_time(leg.arrive)} at {leg.to_name})"
            )
        lines.append(f"{when:<11}  {detail}")
    lines.append(
        f"{fmt.fmt_time(it.arrive):<11}  Arrive | {it.duration // 60} min total"
        f" | {it.transfers} transfer(s) | walk {fmt.fmt_walk(it.walk_m)}"
    )
    return lines


def trip_panels(
    data: TripData,
    width: int,
    *,
    border_color: str = "",
    ascii_only: bool = False,
) -> list[str]:
    """Return the From/To header panel followed by one panel per option."""
    header_lines = [data.header]
    if not data.itineraries:
        header_lines.append(_NO_ROUTE)
    panels = [
        panel(
            f"{data.origin.label} -> {data.destination.label}",
            header_lines,
            width,
            border_color=border_color,
            ascii_only=ascii_only,
        )
    ]
    for number, it in enumerate(data.itineraries, 1):
        panels.append(
            panel(
                f"Option {number}",
                _option_lines(it),
                width,
                border_color=border_color,
                ascii_only=ascii_only,
            )
        )
    return panels
