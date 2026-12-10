"""Boxed panels for the interactive trip wizard (stdlib only).

Panels are poppy and colorful: rounded box glyphs, bright tiered accent colors
per panel role, and optional emoji markers on titles.

Fallbacks are explicit: ``ascii_only`` swaps box glyphs for ``+---+|`` and
drops emoji/color; color is only emitted when a color code is supplied,
stdout is a TTY, UTF-8 is available, and ``NO_COLOR`` is not set.
"""
from __future__ import annotations

import os
import re
import sys
import time

from . import fmt
from .router import Itinerary
from .service import TripData

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_NO_ROUTE = "No route found. Try widening the walk radius or another time."
_FRAME_DELAY = 0.12
_MAX_FRAMES = 80  # ~10s at 0.12s per frame

# Bright tiered accents as (truecolor rgb, 256-color index, 16-color code).
# Each role gets its own hue so panels are instant to tell apart at a glance.
_ACCENTS = {
    "header": ((29, 220, 114), 42, "92"),   # #1DDC72 green
    "route": ((0, 229, 255), 51, "96"),     # bright cyan
    "option": ((255, 120, 120), 210, "91"), # warm salmon-pink
    "event": ((255, 105, 180), 213, "91"),  # hot magenta
    "success": ((50, 205, 50), 40, "92"),   # lime green
    "warning": ((255, 215, 0), 226, "93"),  # gold
}

# Emoji markers per role so every panel kind is instant to spot without reading
# the text. Emojis are dropped in ascii_only / non-UTF-8 mode.
_EMOJIS = {
    "header": "🗺️",
    "route": "🚌",
    "option": "✨",
    "event": "📢",
    "success": "✅",
    "warning": "⚠️",
}


def accent(role: str = "option") -> str:
    """Foreground code for `role`, tiered truecolor -> 256 -> 16 like the logo."""
    rgb, c256, c16 = _ACCENTS.get(role, _ACCENTS["option"])
    if os.environ.get("COLORTERM") in ("truecolor", "24bit"):
        return "38;2;{};{};{}".format(*rgb)
    if "256color" in os.environ.get("TERM", ""):
        return f"38;5;{c256}"
    return c16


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
    emoji: str = "",
) -> str:
    """Render a bordered panel whose rows are exactly `width` columns wide.

    ``emoji`` is prepended to the title when color is on (it is not a width-safe
    glyph, so it is skipped in ascii_only / non-UTF-8 mode).
    """
    inner = width - 2
    text_width = max(0, inner - 2)
    ellipsis = "..." if ascii_only else "…"
    if ascii_only:
        top_left = top_right = bottom_left = bottom_right = "+"
        side = "|"
        horizontal = "-"
        divider = "+" + horizontal * inner + "+"
    else:
        top_left, top_right, bottom_left, bottom_right, side = "╭", "╮", "╰", "╯", "│"
        horizontal = "─"
        divider = "├" + horizontal * inner + "┤"

    title_text = _truncate(title.upper(), text_width, ellipsis)
    if emoji and not ascii_only:
        title_text = f"{emoji} {title_text}"
    title_text = title_text.ljust(text_width)
    if border_color and not ascii_only:
        title_text = f"\033[1m{title_text}"
    rows = [
        top_left + horizontal * inner + top_right,
        side + " " + title_text + " " + side,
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
    color: bool = False,
) -> list[str]:
    """Return the From/To header panel followed by one panel per option.

    With ``color`` the header uses the green accent and options cycle through
    the salmon/magenta/cyan accents so each option panel has its own mood.
    An explicit ``border_color`` still overrides both.
    """
    header_color = border_color or (accent("header") if color else "")
    header_lines = [data.header]
    if not data.itineraries:
        header_lines.append(_NO_ROUTE)
    panels = [
        panel(
            f"{data.origin.label} → {data.destination.label}",
            header_lines,
            width,
            border_color=header_color,
            ascii_only=ascii_only,
            emoji="🗺️",
        )
    ]
    roles = ["option", "event", "success", "warning"]
    for number, it in enumerate(data.itineraries, 1):
        role = roles[(number - 1) % len(roles)]
        option_color = border_color or (accent(role) if color else "")
        panels.append(
            panel(
                f"Option {number}",
                _option_lines(it),
                width,
                border_color=option_color,
                ascii_only=ascii_only,
                emoji="🚌",
            )
        )
    return panels


def _grid_row_count(lines: list[str]) -> int:
    """Count sketch rows that belong to the map, excluding the legend trailer."""
    for index in range(len(lines) - 1, -1, -1):
        if not lines[index].strip():
            return index
    return len(lines)


def _display_cells(
    sketch: str, cells: list[tuple[int, int]]
) -> tuple[list[str], list[tuple[int, int]]]:
    """Map route cells onto the trimmed sketch rows actually shown to the user.

    ``route_cells`` reports coordinates in the untrimmed 64x16 grid while
    ``render_trip_ascii`` trims blank rows off both ends. The topmost painted
    cell sits in the first displayed row, so its row is the leading trim count.
    Cells landing past the displayed grid are dropped rather than drawn over a
    legend row.
    """
    lines = sketch.splitlines()
    grid_rows = _grid_row_count(lines)
    offset = min((row for row, _ in cells), default=0)
    placed = [
        (row - offset, col)
        for row, col in cells
        if 0 <= row - offset < grid_rows and col >= 0
    ]
    return lines, placed


def _sample_indices(total: int) -> list[int]:
    """Pick at most ``_MAX_FRAMES`` cell indices, always ending on the destination."""
    if total <= 0:
        return []
    if total <= _MAX_FRAMES:
        return list(range(total))
    return sorted(
        {round(i * (total - 1) / (_MAX_FRAMES - 1)) for i in range(_MAX_FRAMES)}
    )


def _route_frame(
    lines: list[str],
    cell: tuple[int, int] | None,
    marker: str,
    index: int,
    count: int,
    width: int,
    border_color: str,
    ascii_only: bool,
) -> tuple[str, int]:
    """Render one panel frame and its display-line count for cursor-up redraws."""
    rows = list(lines)
    if cell is not None:
        row, col = cell
        line = rows[row].ljust(col)
        rows[row] = line[:col] + marker + line[col + 1 :]
    rows.append(f"marker {index}/{count}")
    text = panel(
        "Route", rows, width, border_color=border_color, ascii_only=ascii_only, emoji="🚌"
    )
    raw_rows = text.splitlines()
    clean = [_ANSI.sub("", row) for row in raw_rows]
    rows = [row + " " * max(0, width - len(c)) for row, c in zip(raw_rows, clean)]
    return "\n".join(rows), len(rows)


def animate_route(
    sketch: str,
    cells: list[tuple[int, int]],
    *,
    width: int = 72,
    stream=None,
    sleep=None,
    enabled: bool = True,
    marker: str = "◉",
    border_color: str = "",
    ascii_only: bool = False,
) -> None:
    """Draw the route panel and rewrite it in place while a marker travels it.

    When ``enabled`` is false (piped output, NO_COLOR, TERM=dumb or non-UTF-8
    stdout) only the final frame is written: no cursor escapes and no sleeps.
    """
    out = sys.stdout if stream is None else stream
    nap = time.sleep if sleep is None else sleep
    if ascii_only:
        marker = "@"
    lines, placed = _display_cells(sketch, cells)
    animate = enabled and bool(placed)
    if animate:
        stops = [placed[i] for i in _sample_indices(len(placed))]
        count, start = len(stops), 1
    else:
        stops = [placed[-1] if placed else None]
        count = len(placed)
        start = count
    for number, cell in enumerate(stops, start):
        text, row_count = _route_frame(
            lines, cell, marker, number, count, width, border_color, ascii_only
        )
        if animate and number > 1:
            out.write(f"\033[{row_count}A")
        out.write(text + "\n")
        out.flush()
        if animate and number < start + len(stops) - 1:
            nap(_FRAME_DELAY)
