"""Interactive terminal wizard for planning MTS trips."""
from __future__ import annotations

import shutil
import subprocess
import sys

from . import service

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
    while True:
        origin = _ask("From: ")
        if not origin:
            return 0
        destination = _ask("To: ")
        if not destination:
            continue
        arrive_by = _ask("Arrive by (e.g. 'tomorrow 8:00', blank = depart now): ")
        print()
        try:
            print(service.plan_trip_text(origin, destination, "now", arrive_by, sketch=True))
        except ValueError as exc:
            print(f"error: {exc}")
        print()
        if _ask("Open interactive map (mapscii)? [y/N] ").lower() in ("y", "yes"):
            open_mapscii()
        if _ask("Plan another trip? [y/N] ").lower() not in ("y", "yes"):
            return 0
