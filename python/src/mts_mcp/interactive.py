"""Interactive terminal wizard for planning MTS trips."""
from __future__ import annotations

import getpass
import shutil
import subprocess
import sys

from . import config, oba, service

LOGO = r"""        ..::::::::::::::::::::::::::::::::::::::::::::..
      :-::..                                         .::-:.
    :-.                                                  .--
  .=:                                                      .=.
  =.                                              ::::      .=.
 -:                                              .++++:      :-
 =.                                               ====:       =
 =.                                                           =
 =.                                                           =
 =.             .***************=                             =
 =.             :@@@@@@@@@@@@@@@%-:                           =
 =.             .::::-%@%@%=::*@@@@%#+-:.                     =
 =.                   #@%@%.   :=+#%@@@@%#+=:.                =
 =.                   #@%@%.       .:=+#%@@@@%#*.             =
 =.                   #@%@%.             .-+#@@@-             =
 =.                   #@%@%.            .-=*%@@@-             =
 =.                   #@%@%.       :-+*%@@@@%#*=.             =
 =.                   #@%@%.  .-+*%@@@@%#*=:.                 =
 =.              .....#@%@%:  +@@@%#*=:.                      =
 =.             :%%%%%@@@@@%%%%@#:.                           =
 =.             :%##############+                             =
 =.                                                           =
 =.                                                           =
 =.                                                           =
 =.                                                           =
 =.                                                          .=
 --                                                          :-
  =:                                                        .=
   -:                                                      :-.
    :-:.                                                 :-:
      .--:...                                      ...::-:.
         ..:::::::::::::::::::::::::::::::::::::::::::."""

TITLE = "Route Planner by KiMiGuEL"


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
    print(LOGO)
    print(TITLE)
    print()
    print("Mode: Pedestrian (walking)   |   MTS data is fetched automatically if missing")
    print()
    print(service.status_text())
    print()
    if not oba.configured() and _ask(
        "OneBusAway real-time is not configured. Set up your MTS API key now? [Y/n] "
    ).lower() in ("", "y", "yes"):
        setup_oba_key()
        print()
    while True:
        origin = _ask("From: ")
        if not origin:
            return 0
        destination = _ask("To: ")
        if not destination:
            continue
        leave_at = _ask("Leave at (e.g. '8:00' or 'tomorrow 7:30', blank = now): ")
        arrive_by = ""
        if not leave_at:
            arrive_by = _ask("Arrive by (e.g. 'tomorrow 8:00', blank = depart now): ")
        print()
        try:
            print(service.plan_trip_text(origin, destination, leave_at or "now", arrive_by, sketch=True))
        except ValueError as exc:
            print(f"error: {exc}")
        print()
        if _ask("Open interactive map (mapscii)? [y/N] ").lower() in ("y", "yes"):
            open_mapscii()
        if _ask("Plan another trip? [y/N] ").lower() not in ("y", "yes"):
            return 0
