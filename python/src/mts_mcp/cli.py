"""Command-line interface for quick use without an MCP client."""
from __future__ import annotations

import argparse
import os
import sys

from . import service


def _clear_saved_key() -> None:
    from . import config

    data = config.load_config_file()
    data.pop("oba_api_key", None)
    config.save_config_file(data)
    config.OBA_API_KEY = ""


def config_command(args, ask=None, ask_secret=None) -> int:
    """Show saved settings and offer to set or clear the MTS API key."""
    from . import config
    from .interactive import _ask, _ask_secret, setup_oba_key

    ask = ask or _ask
    ask_secret = ask_secret or _ask_secret

    print(f"Config file: {config.CONFIG_PATH}")
    print(f"Base URL:    {config.OBA_BASE_URL}")
    print(f"Proxy:       {config.PROXY_URL or '(not set)'}")
    if config.PROXY_URL:
        print(f"Proxy token: {config.mask_secret(config.PROXY_TOKEN)}")
        print("note: real-time runs through the proxy; the MTS API key is managed there.")
    print(f"API key:     {config.mask_secret(config.OBA_API_KEY)}")
    if os.environ.get("OBA_API_KEY"):
        print("note: OBA_API_KEY is set in the environment and takes precedence over the saved key.")

    if args.clear:
        _clear_saved_key()
        print("Saved API key removed.")
        return 0

    if ask("Set/update the API key? [y/N] ").lower() in ("y", "yes"):
        setup_oba_key(ask=ask, ask_secret=ask_secret)
    elif config.load_config_file().get("oba_api_key") and ask(
        "Remove the saved API key? [y/N] "
    ).lower() in ("y", "yes"):
        _clear_saved_key()
        print("Saved API key removed.")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mts-mcp", description="San Diego MTS transit tools")
    sub = ap.add_subparsers(dest="cmd")

    sub.add_parser("menu", help="interactive route planner wizard")

    p = sub.add_parser("plan", help="plan a trip between two places")
    p.add_argument("origin")
    p.add_argument("destination")
    p.add_argument("--date", help="YYYY-MM-DD (default today)")
    p.add_argument("--time", help="HH:MM (default now)")
    p.add_argument("--arrive-by", default="", help="latest acceptable arrival, e.g. 'tomorrow 17:30'")
    p.add_argument("--alternatives", type=int, default=4)
    p.add_argument("--sketch", action="store_true", help="draw the route as ASCII art")

    g = sub.add_parser("geocode", help="resolve an address or place")
    g.add_argument("query")

    mp = sub.add_parser("map", help="plan a trip and render it as an interactive map")
    mp.add_argument("origin")
    mp.add_argument("destination")
    mp.add_argument("--date", help="YYYY-MM-DD (default today)")
    mp.add_argument("--time", help="HH:MM (default now)")
    mp.add_argument("--arrive-by", default="", help="latest acceptable arrival, e.g. 'tomorrow 17:30'")
    mp.add_argument("--out", default="", help="output HTML path (default: cache dir)")
    mp.add_argument("--open", action="store_true", dest="open_map", help="open the map in a browser")

    n = sub.add_parser("stops", help="stops near a place")
    n.add_argument("location")
    n.add_argument("--radius", type=int, default=800)

    r = sub.add_parser("routes", help="list routes")
    r.add_argument("query", nargs="?", default="")

    d = sub.add_parser("departures", help="next departures from a stop")
    d.add_argument("stop")
    d.add_argument("--route", default="")
    d.add_argument("--at", default="now")
    d.add_argument("--limit", type=int, default=10)

    sub.add_parser("status", help="GTFS index and configuration status")
    c = sub.add_parser("config", help="show or change saved settings (MTS API key)")
    c.add_argument("--clear", action="store_true", help="remove the saved API key")
    sub.add_parser("refresh", help="re-download and re-index the GTFS feed")
    sub.add_parser("mapscii", help="interactive map in the terminal (npx mapscii)")
    sub.add_parser("serve", help="run the MCP server on stdio")

    args = ap.parse_args(argv)

    try:
        if args.cmd is None or args.cmd == "menu":
            from .interactive import run

            return run()
        if args.cmd == "plan":
            depart = "now"
            if args.date or args.time:
                depart = f"{args.date or 'today'} {args.time or '08:00'}".strip()
            print(service.plan_trip_text(
                args.origin, args.destination, depart, args.arrive_by, args.alternatives,
                args.sketch))
        elif args.cmd == "geocode":
            print(service.geocode_text(args.query))
        elif args.cmd == "map":
            depart = "now"
            if args.date or args.time:
                depart = f"{args.date or 'today'} {args.time or '08:00'}".strip()
            path, summary = service.plan_trip_map(
                args.origin, args.destination, depart, args.arrive_by, args.out)
            print(f"Map saved to {path}")
            print(summary)
            if args.open_map:
                import webbrowser

                webbrowser.open(path.as_uri())
        elif args.cmd == "stops":
            print(service.nearby_stops_text(args.location, args.radius))
        elif args.cmd == "routes":
            print(service.routes_text(args.query))
        elif args.cmd == "departures":
            print(service.departures_text(args.stop, args.route, args.at, args.limit))
        elif args.cmd == "status":
            print(service.status_text())
        elif args.cmd == "config":
            return config_command(args)
        elif args.cmd == "refresh":
            from .gtfs import build_db, download_feed

            download_feed(force=True)
            path = build_db(force=True)
            print(f"rebuilt {path}")
        elif args.cmd == "mapscii":
            from .interactive import open_mapscii

            return open_mapscii()
        elif args.cmd == "serve":
            from .server import main as serve

            serve()
    except (ValueError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            return 130
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
