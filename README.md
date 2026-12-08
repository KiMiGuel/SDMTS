# mts-oba-mcp

MCP server and CLI for San Diego MTS transit: GTFS routing with transfers,
address geocoding, and OneBusAway real-time arrivals.

## What it does

- **Route planning** - earliest-arrival trips over the official MTS GTFS feed,
  including walking access/egress/transfers between stops.
- **Geocoding** - resolves addresses via OpenStreetMap Nominatim, and matches
  MTS stop names before hitting the network.
- **Real-time** - OneBusAway arrivals once `OBA_BASE_URL` and `OBA_API_KEY`
  are configured (MTS developer key required).
- **Trip maps** - renders an itinerary as an interactive HTML map (folium).
- Works fully offline for schedules once the GTFS feed is cached.

## Quickstart (Python)

One package, one launcher: everything runs through `mts-mcp` (or the identical
`python -m mts_mcp`). The npm package is just a forwarder to it.

```sh
cd python
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --sketch
mts-mcp map "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00 --open
mts-mcp                # interactive wizard: From / To / Arrive by (pedestrian mode)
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

## Environment

| Variable | Purpose |
| --- | --- |
| `MTS_MCP_DATA` | Cache directory for the GTFS zip and SQLite index |
| `MTS_GTFS_URL` | Override the GTFS feed URL |
| `OBA_BASE_URL` | OneBusAway server base URL (e.g. `https://api.sdmts.com`) |
| `OBA_API_KEY` | OneBusAway application key from MTS |

## Data attribution

Schedule data (c) San Diego Metropolitan Transit System, used under the MTS
developer terms: https://www.sdmts.com/business-center-developers/terms-and-conditions
This project is not affiliated with or endorsed by MTS.
