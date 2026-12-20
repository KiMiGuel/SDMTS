# mts-oba-mcp

MCP server and CLI for San Diego MTS transit: trip planning with transfers,
address geocoding, and OneBusAway real-time arrivals.

## What it does

- Plans trips over the official MTS GTFS feed, including walking and transfers between stops.
- Matches MTS stop names first, then resolves addresses via OpenStreetMap Nominatim.
- Shows OneBusAway real-time arrivals. Set your MTS developer API key from the menu on first run, or run `mts-mcp config`.
- Renders an itinerary as an interactive HTML map (folium).
- Works offline for schedules once the GTFS feed is cached.

## Quickstart (Python)

```sh
cd python
python -m venv .venv && source .venv/bin/activate
pip install -e .          # installs the mts-mcp and mts-mcp-proxy commands
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
mts-mcp map "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --open
mts-mcp                # interactive wizard
mts-mcp config         # set or clear your MTS API key
mts-mcp mapscii        # pan/zoom map in the terminal (npx mapscii)
mts-mcp serve          # run as an MCP server (stdio)
```

The first run downloads the MTS GTFS feed (about 5 MB) and indexes it into
SQLite under `~/.cache/mts-oba-mcp/`. Set `MTS_MCP_DATA` to change that directory.

Or use uv: `uv venv && uv pip install -e . && source .venv/bin/activate`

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

### Public deployment / API key proxy

The public package ships no MTS API key. To serve real-time data publicly, run
the proxy where the key lives, then point clients at it:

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

## OpenCode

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

## Data attribution

Schedule data (c) San Diego Metropolitan Transit System, used under the MTS
developer terms: https://www.sdmts.com/business-center-developers/terms-and-conditions.
This project is not affiliated with or endorsed by MTS.
