"""Interactive terminal wizard for planning MTS trips.

The interface is intentionally loud and friendly: colored box panels, emoji
markers on every input, and a plain-text fallback that keeps the same shape
for ``NO_COLOR`` / non-TTY / ``TERM=dumb`` / non-UTF-8 stdout.
"""
from __future__ import annotations

import getpass
import os
import re
import shutil
import subprocess
import sys
import time

from . import config, oba, service, tui

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_BANNER_STEP = 0.04  # seconds per revealed logo line (11 lines -> 0.44s)

# Plain-text fallback (NO_COLOR / non-TTY / TERM=dumb): same 27x11 footprint
# as the previous logo. The colored rendering samples INDP_LOGO_CLEAN.png
# (green #1DDC72 border and dot, white #FEFEFE glyph, background #030B13)
# onto a 27x22 pixel grid, drawn as half-block rows.
LOGO = r"""  .---------------------.  
 /                   **  \ 
|        ###              |
|        ###   ##         |
|        ###    ##        |
|        ###     ##       |
|        ###    ##        |
|        ###   ##         |
|        ###              |
 \                       / 
  .---------------------.  """

_LOGO_PIXELS = (
    "...GGGGGGGGGGGGGGGGGGGGG...",
    "..GG....................G..",
    ".G.......................G.",
    "G....................GG...G",
    "G....................GG...G",
    "G........WWW..............G",
    "G........WWW..............G",
    "G........WWW.WW...........G",
    "G........WWW..WW..........G",
    "G........WWW...WW.........G",
    "G........WWW....WW........G",
    "G........WWW.....WW.......G",
    "G........WWW....WW........G",
    "G........WWW...WW.........G",
    "G........WWW..WW..........G",
    "G........WWW.WW...........G",
    "G........WWW..............G",
    "G........WWW..............G",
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

RED = "38;5;160"   # MTS red - errors
GREEN = "32"
BOLD = "1"
DIM = "2"

# Poppy accent codes used for prompts and status lines.
PINK = "38;5;213"   # hot magenta
CYAN = "38;5;51"    # bright cyan
YELLOW = "38;5;226" # gold
MAGENTA = "38;5;201" # orchid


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
        _color_enabled()
        and _utf8_stdout()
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


def _display_width(text: str) -> int:
    return len(_ANSI.sub("", text))


def _center(line: str, width: int) -> str:
    """Center one display line, never padding left when the line is too wide."""
    pad = (width - _display_width(line)) // 2
    return " " * pad + line if pad > 0 and line else line


def banner() -> str:
    # Indexing works for both os.terminal_size and a plain (columns, rows) tuple.
    width = shutil.get_terminal_size((80, 24))[0]
    logo = _logo_colored() if _color_enabled() and _utf8_stdout() else LOGO
    lines = [
        *logo.splitlines(),
        "",
        _c(TITLE, BOLD),
        _c(f"{COMPANY}  {WEBSITE}", DIM),
    ]
    return "\n".join(_center(line, width) for line in lines)


def animate_banner(stream=None, sleep=None, enabled: bool = True) -> None:
    """Reveal the logo line by line, or print the whole banner in one shot.

    ``enabled`` is decided by the caller (:func:`_animation_enabled`); when it is
    false the banner is written once with no cursor-motion escapes and no
    sleeps (SGR color codes may still be present if color is enabled).
    Animation is also skipped when the terminal is narrower than the widest
    banner line, because wrapped lines would break the cursor-up redraw.
    """
    out = sys.stdout if stream is None else stream
    nap = time.sleep if sleep is None else sleep
    lines = banner().splitlines()
    logo_lines = len(LOGO.splitlines())
    if enabled:
        widest = max((_display_width(line) for line in lines), default=0)
        if shutil.get_terminal_size((80, 24))[0] < widest:
            enabled = False
    if not enabled:
        out.write("\n".join(lines) + "\n")
        out.flush()
        return
    for count in range(1, logo_lines + 1):
        if count > 1:
            out.write(f"\033[{count - 1}A\033[J")
        out.write("\n".join(lines[:count]) + "\n")
        out.flush()
        nap(_BANNER_STEP)
    out.write(f"\033[{logo_lines}A\033[J")
    out.write("\n".join(lines) + "\n")
    out.flush()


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
    print(f"{_c('🔑', MAGENTA)} MTS OneBusAway API key (input is hidden):")
    for _attempt in range(3):
        key = ask_secret(f"{_c('API key:', CYAN)} ").strip()
        if not key:
            return False
        ok, msg = oba.check_key(key)
        if ok:
            config.OBA_API_KEY = key
            config.update_config(oba_api_key=key)
            print(f"{_c('✅', GREEN)} Real-time enabled. Saved to {config.CONFIG_PATH}")
            return True
        print(f"{_c('❌', RED)} Key not accepted: {msg}")
        if ask("Try again? [Y/n] ").lower() not in ("", "y", "yes"):
            return False
    return False


def open_mapscii() -> int:
    """Launch the interactive mapscii terminal map (installs via npx on first run)."""
    if not shutil.which("npx"):
        print(f"{_c('⚠️', YELLOW)} npx not found - install Node.js to use mapscii.", file=sys.stderr)
        return 1
    return subprocess.call(["npx", "--yes", "mapscii"])


def run() -> int:
    animate_banner(enabled=_animation_enabled())
    print()
    if oba.configured():
        print(f"🚌 San Diego MTS, walking directions, {_c('real-time arrivals on', GREEN)}.")
    else:
        print(_c("📴 San Diego MTS, walking directions, schedules only.", DIM))
    print()
    if config.PROXY_URL:
        print(_c(f"🔌 Real-time runs through the proxy at {config.PROXY_URL}.", DIM))
        print()
    elif not oba.configured() and _ask(
        f"{_c('Set up your MTS API key now?', CYAN)} [Y/n] "
    ).lower() in ("", "y", "yes"):
        setup_oba_key()
        print()
    print(_c("q: quit | Ctrl+C: exit", DIM))
    while True:
        origin = _ask(f"{_c('📍 From:', CYAN)} ")
        if not origin or origin.lower() in ("q", "quit", "exit"):
            return 0
        destination = _ask(f"{_c('🎯 To:', MAGENTA)} ")
        if not destination:
            print(_c("🚫 Trip cancelled.", DIM))
            continue
        print(f"{_c('🕐 When are you travelling?', CYAN)}")
        print(f"  {_c('1)', CYAN)} Leave at a time (default)")
        print(f"  {_c('2)', MAGENTA)} Arrive by a time")
        choice = _ask(f"{_c('Choice [1]:', CYAN)} ")
        leave_at = ""
        arrive_by = ""
        if choice == "2":
            arrive_by = _ask(f"{_c('🏁 Arrive by (e.g. 8:30 or tomorrow 7:30):', MAGENTA)} ")
        else:
            leave_at = _ask(f"{_c('🕘 Leave at (blank = now, e.g. 8:00 or tomorrow 7:30):', CYAN)} ")
        print()
        try:
            data = service.plan_trip_data(
                origin, destination, leave_at or "now", arrive_by, sketch=True
            )
        except ValueError as exc:
            print(_c(f"💥 error: {exc}", RED))
        else:
            width = _panel_width()
            color = _color_enabled()
            ascii_only = not _utf8_stdout()
            panels = tui.trip_panels(
                data, width, ascii_only=ascii_only, color=color
            )
            print(panels[0])
            if data.sketch:
                tui.animate_route(
                    data.sketch,
                    data.cells,
                    width=width,
                    enabled=_animation_enabled(),
                    border_color=tui.accent("route") if color else "",
                    ascii_only=ascii_only,
                )
            for result_panel in panels[1:]:
                print(result_panel)
            print(_c("q: quit at From   y: open map   Enter: plan another", DIM))
        print()
        if _ask(_c("🗺️  Open the map in your terminal? [y/N] ", CYAN)).lower() in ("y", "yes"):
            open_mapscii()
        if _ask(_c("🔄 Plan another trip? [Y/n] ", CYAN)).lower() in ("n", "no"):
            return 0
