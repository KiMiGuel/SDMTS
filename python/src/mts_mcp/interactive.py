"""Interactive terminal wizard for planning MTS trips."""
from __future__ import annotations

import getpass
import os
import shutil
import subprocess
import sys

from . import config, oba, service, tui

# Plain-text fallback (NO_COLOR / non-TTY / TERM=dumb): same 27x11 footprint
# as the previous logo. The colored rendering samples INDP_LOGO_CLEAN.png
# (green #1DDC72 border and dot, white #FEFEFE glyph, background #030B13)
# onto a 27x22 pixel grid, drawn as half-block rows.
LOGO = r"""  .---------------------.
 /                   **  \
|                    **   |
|      #########          |
|        ### ########     |
|        ###   ######     |
|      ##########         |
|      #######            |
|                         |
 \                       /
  .---------------------."""

_LOGO_PIXELS = (
    "...GGGGGGGGGGGGGGGGGGGGG...",
    "..GG....................G..",
    ".G.......................G.",
    "G....................GG...G",
    "G....................GG...G",
    "G.........................G",
    "G......WWWWWWW............G",
    "G......WWWWWWWW...........G",
    "G........WWW.WWWWWW.......G",
    "G........WWW....WWWWW.....G",
    "G........WWW......WWW.....G",
    "G........WWW...WWWWW......G",
    "G........WWW.WWWW.........G",
    "G......WWWWWWW............G",
    "G......WWWWWWW............G",
    "G.........................G",
    "G.........................G",
    "G.........................G",
    "GG........................G",
    ".G.......................G.",
    "..GG...................GG..",
    "...GGGGGGGGGGGGGGGGGGGGG...",
)

_LOGO_RGB = {"G": (29, 220, 114), "W": (254, 254, 254), ".": (3, 11, 19)}
_LOGO_256 = {"G": 41, "W": 231, ".": 16}
_LOGO_16 = {"G": ("92", "102"), "W": ("97", "107"), ".": ("30", "40")}

TITLE = "Route Planner by KiMiGuEL"
COMPANY = "INDEPENTEST LLC"
WEBSITE = "https://www.indepentest.pro"

RED = "38;5;160"  # MTS red
GREEN = "32"
BOLD = "1"
DIM = "2"


def _color_enabled(stream=None) -> bool:
    stream = stream or sys.stdout
    return (
        stream.isatty()
        and not os.environ.get("NO_COLOR")
        and os.environ.get("TERM") != "dumb"
    )


def _c(text: str, code: str) -> str:
    if not _color_enabled():
        return text
    return f"\033[{code}m{text}\033[0m"


def _utf8_stdout() -> bool:
    return (getattr(sys.stdout, "encoding", "") or "").upper().startswith("UTF")


def _panel_width() -> int:
    """Cap panels at 72 columns and leave a two-column terminal margin."""
    # Indexing works for both os.terminal_size and a plain (columns, rows) tuple.
    columns = shutil.get_terminal_size((80, 24))[0]
    return max(48, min(72, columns - 2))


def _animation_enabled() -> bool:
    """Animate only on an interactive UTF-8 terminal without an explicit veto."""
    return (
        sys.stdout.isatty()
        and _utf8_stdout()
        and os.environ.get("TERM") != "dumb"
        and not os.environ.get("NO_COLOR")
        and not os.environ.get("NO_ANIMATION")
    )


def _logo_codes() -> dict[str, tuple[str, str]]:
    if os.environ.get("COLORTERM") in ("truecolor", "24bit"):
        return {
            k: (f"38;2;{r};{g};{b}", f"48;2;{r};{g};{b}")
            for k, (r, g, b) in _LOGO_RGB.items()
        }
    if "256color" in os.environ.get("TERM", ""):
        return {k: (f"38;5;{n}", f"48;5;{n}") for k, n in _LOGO_256.items()}
    return dict(_LOGO_16)


def _logo_colored() -> str:
    codes = _logo_codes()
    lines = []
    for r in range(0, len(_LOGO_PIXELS), 2):
        top, bottom = _LOGO_PIXELS[r], _LOGO_PIXELS[r + 1]
        parts, cur = [], None
        for a, b in zip(top, bottom):
            ch = "█" if a == b else "▀"
            style = (codes[a][0], codes[b][1], ch)
            if style != cur:
                parts.append(f"\033[{style[0]};{style[1]}m")
                cur = style
            parts.append(ch)
        parts.append("\033[0m")
        lines.append("".join(parts))
    return "\n".join(lines)


def banner() -> str:
    logo = _logo_colored() if _color_enabled() and _utf8_stdout() else LOGO
    return "\n".join(
        [
            logo,
            "",
            _c(TITLE, BOLD),
            _c(f"{COMPANY}  {WEBSITE}", DIM),
        ]
    )


def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def _ask_secret(prompt: str) -> str:
    try:
        return getpass.getpass(prompt)
    except EOFError:
        return ""


def setup_oba_key(ask=_ask, ask_secret=_ask_secret) -> bool:
    """Ask for the MTS OneBusAway key, validate it, and save it to the config file."""
    print("MTS OneBusAway API key (input is hidden):")
    for _attempt in range(3):
        key = ask_secret("API key: ").strip()
        if not key:
            return False
        ok, msg = oba.check_key(key)
        if ok:
            config.OBA_API_KEY = key
            config.update_config(oba_api_key=key)
            print(f"Real-time enabled. Saved to {config.CONFIG_PATH}")
            return True
        print(f"Key not accepted: {msg}")
        if ask("Try again? [Y/n] ").lower() not in ("", "y", "yes"):
            return False
    return False


def open_mapscii() -> int:
    """Launch the interactive mapscii terminal map (installs via npx on first run)."""
    if not shutil.which("npx"):
        print("npx not found - install Node.js to use mapscii.", file=sys.stderr)
        return 1
    return subprocess.call(["npx", "--yes", "mapscii"])


def run() -> int:
    print(banner())
    print()
    if oba.configured():
        print(f"San Diego MTS, walking directions, {_c('real-time arrivals on', GREEN)}.")
    else:
        print(_c("San Diego MTS, walking directions, schedules only.", DIM))
    print()
    if not oba.configured() and _ask(
        "Set up your MTS API key now? [Y/n] "
    ).lower() in ("", "y", "yes"):
        setup_oba_key()
        print()
    while True:
        origin = _ask("From (or q to quit): ")
        if not origin or origin.lower() in ("q", "quit", "exit"):
            return 0
        destination = _ask("To: ")
        if not destination:
            print(_c("Trip cancelled.", DIM))
            continue
        leave_at = _ask("Leave at (blank = now, e.g. 8:00 or tomorrow 7:30): ")
        arrive_by = ""
        if not leave_at:
            arrive_by = _ask("Arrive by (blank = depart now): ")
        print()
        try:
            data = service.plan_trip_data(
                origin, destination, leave_at or "now", arrive_by, sketch=True
            )
        except ValueError as exc:
            print(_c(f"error: {exc}", RED))
        else:
            width = _panel_width()
            border_color = RED if _color_enabled() else ""
            ascii_only = not _utf8_stdout()
            panels = tui.trip_panels(
                data, width, border_color=border_color, ascii_only=ascii_only
            )
            print(panels[0])
            if data.sketch:
                tui.animate_route(
                    data.sketch,
                    data.cells,
                    width=width,
                    enabled=_animation_enabled(),
                    border_color=border_color,
                    ascii_only=ascii_only,
                )
            for result_panel in panels[1:]:
                print(result_panel)
            print(_c("q: quit at From   y: open map   Enter: plan another", DIM))
        print()
        if _ask("Open the map in your terminal? [y/N] ").lower() in ("y", "yes"):
            open_mapscii()
        if _ask("Plan another trip? [Y/n] ").lower() in ("n", "no"):
            return 0
