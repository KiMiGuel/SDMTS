"""MCP server exposing MTS transit tools (stdio transport)."""
from __future__ import annotations

from mcp.server.mcpserver import MCPServer

from . import service

mcp = MCPServer(
    "mts-transit",
    instructions=(
        "Tools for San Diego MTS buses and Trolley. Use plan_trip for door-to-door "
        "routing (geocodes addresses and stop names), nearby_stops to find stops, "
        "list_routes to browse routes, and next_departures for scheduled (and "
        "real-time, when configured) departures. Times are San Diego local time."
    ),
)


@mcp.tool()
def geocode_address(query: str) -> str:
    """Resolve an address or place name to coordinates in San Diego. Returns candidate matches."""
    return service.geocode_text(query)


@mcp.tool()
def plan_trip(origin: str, destination: str, depart_at: str = "now", arrive_by: str = "", alternatives: int = 4) -> str:
    """Plan an MTS trip between two places.

    origin/destination may be addresses or stop names. depart_at accepts 'now',
    'HH:MM', 'tomorrow HH:MM' or ISO datetime; alternatively set arrive_by to
    get the latest trip that still arrives by that time (arrival buffer
    included). Returns up to `alternatives` itineraries when departing at a
    time.
    """
    return service.plan_trip_text(origin, destination, depart_at, arrive_by, alternatives)


@mcp.tool()
def nearby_stops(location: str, radius_m: int = 800) -> str:
    """List MTS stops near an address or place name, with walking distances."""
    return service.nearby_stops_text(location, radius_m)


@mcp.tool()
def list_routes(query: str = "") -> str:
    """List MTS bus and Trolley routes, optionally filtered by number or name."""
    return service.routes_text(query)


@mcp.tool()
def next_departures(stop: str, route: str = "", at: str = "now", limit: int = 10) -> str:
    """Scheduled departures from an MTS stop (real-time too, once OneBusAway is configured)."""
    return service.departures_text(stop, route, at, limit)


@mcp.tool()
def trip_map(origin: str, destination: str, depart_at: str = "now", arrive_by: str = "", out_path: str = "") -> str:
    """Plan an MTS trip and render it as an interactive HTML map.

    Returns the saved map path plus the itinerary. out_path overrides the
    default location under the cache directory.
    """
    path, summary = service.plan_trip_map(origin, destination, depart_at, arrive_by, out_path)
    return f"Map saved to {path}\n\n{summary}"


@mcp.tool()
def feed_status() -> str:
    """Show GTFS feed version, index location, and OneBusAway configuration status."""
    return service.status_text()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
