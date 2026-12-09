"""Interactive terminal wizard for planning MTS trips."""
from __future__ import annotations

import getpass
import os
import shutil
import subprocess
import sys

from . import config, oba, service

LOGO = r"""   .-==================-.
  /                      \
 |   .::::::::::::::.     |
 |   :  @@@@@@@@@@  :     |
 | .::   @@ :: @@   ::.   |
 | : #   @@ :: @@   # :   |
 | '::   @@ :: @@   ::'   |
 |   :  @@@@@@@@@@  :     |
 |   '::::::::::::::'     |
  \                      /
   '-==================-'"""

TITLE = "Route Planner by KiMiGuEL"
COMPANY = "INDEPENTEST LLC"
WEBSITE = "https://www.indepentest.pro"

RED = "38;5;160"  # MTS red
GREEN = "32"
BOLD = "1"
DIM = "2"


def _color_enabled(stream=None) -> bool:
    stream = stream or sys.stdout
    return stream.isatty() and not os.environ.get("NO_COLOR")


def _c(text: str, code: str) -> str:
    if not _color_enabled():
        return text
    return f"\033[{code}m{text}\033[0m"


def banner() -> str:
    return "\n".join(
        [
            _c(LOGO, RED),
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
            print(service.plan_trip_text(origin, destination, leave_at or "now", arrive_by, sketch=True))
        except ValueError as exc:
            print(_c(f"error: {exc}", RED))
        print()
        if _ask("Open the map in your terminal? [y/N] ").lower() in ("y", "yes"):
            open_mapscii()
        if _ask("Plan another trip? [Y/n] ").lower() in ("n", "no"):
            return 0
