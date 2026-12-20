# mts-oba-mcp

MCP server and CLI for San Diego MTS transit: trip planning with transfers,
address geocoding, and OneBusAway real-time arrivals.

## What it does

- Plans trips over the official MTS GTFS feed, including walking and transfers between stops.
- Matches MTS stop names first, then resolves addresses via OpenStreetMap Nominatim.
- Shows OneBusAway real-time arrivals when an MTS API key (or key proxy) is configured.
- Renders an itinerary as an interactive HTML map (folium).
- Works offline for schedules once the GTFS feed is cached.

## Install

Requires Python 3.10+.

```sh
uv tool install mts-mcp     # or: pipx install mts-mcp
```

That puts `mts-mcp` (server and CLI) and `mts-mcp-proxy` (optional key proxy,
see below) on your PATH. Then:

```sh
mts-mcp                # interactive wizard
mts-mcp serve          # run as an MCP server (stdio)
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
mts-mcp map "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --open
mts-mcp departures "America Plaza"
mts-mcp stops "Santa Fe Depot"
mts-mcp routes
mts-mcp config         # set or clear your MTS API key
mts-mcp status         # GTFS index and configuration status
mts-mcp refresh        # re-download and re-index the GTFS feed
```

### First run

The first run downloads the official MTS GTFS feed (about 5 MB) and indexes it
into SQLite under `~/.cache/mts-oba-mcp/` (roughly 55 MB). Later runs reuse the
index, work offline, and refresh the feed after a week. Set `MTS_MCP_DATA` to
move the cache, or `MTS_GTFS_URL` to use a different feed.

### From source

```sh
git clone https://github.com/KiMiGuel/SDMTS.git
cd SDMTS
uv tool install ./python
```

For development, install into a virtual environment instead:

```sh
cd python
python -m venv .venv && source .venv/bin/activate
pip install -e . pytest
pytest -q
```

## Configuration

`mts-mcp config` saves your MTS API key in `~/.config/mts-oba-mcp/config.json`
(directory `0700`, file `0600`). A `.env` file is loaded at startup too, from
the working directory or `~/.config/mts-oba-mcp/.env` (or the path in
`MTS_MCP_ENV_FILE`). Only `MTS_*` and `OBA_*` keys are read, quoted values are
accepted, and real environment variables take precedence:

| Variable | Purpose |
| --- | --- |
| `MTS_MCP_ENV_FILE` | Load this `.env` file instead of the default locations |
| `MTS_MCP_DATA` | Cache directory for the GTFS feed and SQLite index |
| `MTS_GTFS_URL` | Override the GTFS feed URL |
| `OBA_BASE_URL` | OneBusAway base URL (default `https://realtime.sdmts.com/api`) |
| `OBA_API_KEY` | OneBusAway application key from MTS |
| `MTS_PROXY_URL` | OneBusAway key proxy base URL |
| `MTS_PROXY_TOKEN` | Shared secret sent to the proxy as `X-Proxy-Token` |

## Real-time data and the key proxy

Real-time arrivals come from the OneBusAway API. You can either set your own
MTS developer key (`mts-mcp config`), or point clients at a proxy that holds the
key server-side. The proxy is part of this same package - there is nothing
extra to install:

```sh
MTS_OBA_KEY=your-mts-key mts-mcp-proxy
```

On each client:

```sh
MTS_PROXY_URL=http://proxy.example:8080 mts-mcp
```

The proxy forwards `/api/...` requests to `https://realtime.sdmts.com/api`,
injects the key server-side, and never logs the key or the keyed URL. Set
`MTS_PROXY_TOKEN` whenever others can reach the proxy, and put TLS in front of
it if it is exposed to the internet.

The public package ships no MTS API key.

## MCP client setup (OpenCode)

OpenCode's MCP client speaks the classic `initialize` handshake (protocol
revision up to `2025-11-25`). This project's MCP server refuses that handshake
once it serves the `2026-07-28` revision. Set the server protocol to `legacy`
in your `opencode.json`:

```json
"mts-transit": {
  "type": "local",
  "protocol": "legacy",
  "command": ["mts-mcp", "serve"]
}
```

## Terminal map

`mts-mcp mapscii` opens an interactive map in the terminal and requires
Node.js (`npx mapscii`).

## Data attribution

Schedule data (c) San Diego Metropolitan Transit System, used under the MTS
developer terms: https://www.sdmts.com/business-center-developers/terms-and-conditions.
This project is not affiliated with or endorsed by MTS.
