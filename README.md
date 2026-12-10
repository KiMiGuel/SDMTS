# mts-oba-mcp

MCP server and CLI for San Diego MTS transit: GTFS routing with transfers,
address geocoding, and OneBusAway real-time arrivals.

## What it does

- **Route planning** - earliest-arrival trips over the official MTS GTFS feed,
  including walking access/egress/transfers between stops.
- **Geocoding** - resolves addresses via OpenStreetMap Nominatim, and matches
  MTS stop names before hitting the network.
- **Real-time** - OneBusAway arrivals. Set your MTS developer API key
  from the menu on first run, or run `mts-mcp config`.
- **Trip maps** - renders an itinerary as an interactive HTML map (folium).
- Works fully offline for schedules once the GTFS feed is cached.

## Quickstart (Python)

One package, one launcher: everything runs through `mts-mcp` (or the identical
`python -m mts_mcp`). The npm package forwards to it.

```sh
cd python
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --sketch
mts-mcp map "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --open
mts-mcp                # interactive wizard: From / To / Arrive by (pedestrian mode)
mts-mcp config         # set/update/clear the MTS API key for real-time data
mts-mcp mapscii        # pan/zoom map right in the terminal (npx mapscii)
mts-mcp serve          # run as an MCP server (stdio)
```

(`uv venv && uv pip install -e .` works too if you prefer uv.)

The first run downloads the MTS GTFS feed (about 15 MB) and indexes it into
SQLite under `~/.cache/mts-oba-mcp/`. Set `MTS_MCP_DATA` to change that.

## Quickstart (npm)

The npm package is a thin launcher for the same Python implementation:

```sh
npx -y mts-oba-mcp      # run the MCP server on stdio
npx mts-oba-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
```

It looks for `mts-mcp` on PATH, then a Python install of `mts_mcp`, then `uvx`
(which fetches the package from PyPI). Requires Node 18+ and Python 3.10+.

## Configuration

`mts-mcp config` (or the menu's first-run prompt) saves your MTS API key in
`~/.config/mts-oba-mcp/config.json` (directory `0700`, file `0600`). The
OneBusAway endpoint defaults to the MTS server at
`https://realtime.sdmts.com/api`.

Environment variables take precedence over the saved file:

| Variable | Purpose |
| --- | --- |
| `MTS_MCP_DATA` | Cache directory for the GTFS zip and SQLite index |
| `MTS_GTFS_URL` | Override the GTFS feed URL |
| `OBA_BASE_URL` | OneBusAway server base URL (default `https://realtime.sdmts.com/api`) |
| `OBA_API_KEY` | OneBusAway application key from MTS |
| `MTS_PROXY_URL` | OneBusAway key proxy base URL (takes over as base URL when set) |
| `MTS_PROXY_TOKEN` | Shared secret sent to the proxy as `X-Proxy-Token` |

### Public deployment / API key proxy

The public package ships no MTS API key. To serve real-time data publicly, run
the bundled stdlib-only proxy where the key lives, and point clients at it.

On the proxy host:

```sh
MTS_OBA_KEY=your-mts-key mts-mcp-proxy
# optional tuning:
# MTS_PROXY_HOST=0.0.0.0 MTS_PROXY_PORT=8080 MTS_PROXY_RATE_LIMIT=120
# optional shared secret: MTS_PROXY_TOKEN=...
```

On each client:

```sh
MTS_PROXY_URL=http://proxy.example:8080 mts-mcp
# only if the proxy sets MTS_PROXY_TOKEN:
MTS_PROXY_TOKEN=...
```

The proxy forwards `/api/...` requests to `https://realtime.sdmts.com/api`
(override with `MTS_OBA_UPSTREAM`), injects the key server-side, and never logs
the key or the keyed URL. The key exists only in the proxy's environment; the
public package ships no key. Set `MTS_PROXY_TOKEN` whenever the proxy is
reachable by others, and put TLS in front of it if it is exposed to the internet.
Requests are rate-limited per client IP before token validation, so rejected
requests also count toward the limit.

### OpenCode

OpenCode's MCP client speaks the classic `initialize` handshake (protocol
revision up to `2025-11-25`). The MCP SDK v2 server behind this project refuses
that handshake once it serves the `2026-07-28` revision (`-32022`: "connection
is serving the 2026-07-28 protocol; the initialize handshake is not accepted").

Set the server protocol to `legacy` in your `opencode.json`:

```json
"mts-transit": {
  "type": "local",
  "protocol": "legacy",
  "command": ["mts-mcp", "serve"]
}
```

With `"protocol": "legacy"` the connection completes the classic handshake and
tools come up clean (verified end-to-end through OpenCode on 2026-12-09).

## Data attribution

Schedule data (c) San Diego Metropolitan Transit System, used under the MTS
developer terms: https://www.sdmts.com/business-center-developers/terms-and-conditions
This project is not affiliated with or endorsed by MTS.
