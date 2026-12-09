# STATUS

Project: SDMTS / mts-oba-mcp
Version: 1.1.0

## Current state
- Python MCP server + CLI in `python/` (MCP SDK v2, `mcp>=2`), npm thin launcher in `bin/`.
- Test suite: 36 passing (`python/.venv/bin/pytest -q`), ruff clean.
- GTFS index cache: `~/.cache/mts-oba-mcp/gtfs.sqlite`.
- Trip planner returns up to 4 alternatives by default, with a 2 min transfer
  buffer and a 5 min arrival buffer shown on each itinerary.
- Arrive-by planning respects the arrival buffer and binary-searches the
  latest feasible departure; leave-at accepts AM/PM times.
- MTS API key setup: the menu's first-run prompt and `mts-mcp config`
  (set/clear) save the key to `~/.config/mts-oba-mcp/config.json` (dir 0700,
  file 0600); `OBA_API_KEY` / `OBA_BASE_URL` env vars override the file.
- OneBusAway real-time: personal MTS key saved and accepted by the live
  server. Endpoint: `https://realtime.sdmts.com/api`.

## Known issues
- OpenCode `mts-transit` MCP: `protocol: auto` can race the MCP SDK v2
  handshake and fail with `-32022`. Pin `"protocol": "2026-07-28"` in
  `~/.config/opencode/opencode.json` (applied locally; documented in the
  README for other OpenCode users).
