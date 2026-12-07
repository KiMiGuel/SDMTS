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
- Works fully offline for schedules once the GTFS feed is cached.

## Quickstart (Python)

```sh
cd python
uv venv && source .venv/bin/activate
uv pip install -e . pytest
mts-mcp plan "Otay Mesa Transit Center" "Iris Avenue Transit Center" --time 08:00
mts-mcp serve          # run as an MCP server (stdio)
```

The first run downloads the MTS GTFS feed (about 15 MB) and indexes it into
SQLite under `~/.cache/mts-oba-mcp/`. Set `MTS_MCP_DATA` to change that.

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
