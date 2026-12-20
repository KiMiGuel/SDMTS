# STATUS

Project: SDMTS / mts-oba-mcp
Version: 1.7.0

## Current state
- Python MCP server + CLI in `python/` (MCP SDK v2, `mcp>=2`), npm thin launcher in `bin/`.
- Test suite: 115 passing (`python/.venv/bin/pytest -q`), ruff clean.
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
- Menu logo rebuilt from `INDP_LOGO_CLEAN.png` at the previous 27x11 size:
  green `#1DDC72` rounded border + dot, white `#FEFEFE` glyph, `#030B13`
  background (truecolor / 256 / 16-color tiers, half-block rendering);
  plain-text fallback for `NO_COLOR`, non-TTY, or `TERM=dumb`.
- Menu wizard asks "When are you travelling?" after `To:` with an explicit
  leave-at (default) / arrive-by choice; blank arrive-by falls back to
  leaving now.
- Time input accepts the day word on either side and spaced AM/PM:
  `8:10am tomorrow`, `8:10 am tomorrow`, `tomorrow 8:10am`.
- Proxy request logging is robust: `status` is initialized before the request
  handler runs, and `redact()` always receives a string.
- Config loads a `.env` file (working directory or `~/.config/mts-oba-mcp/.env`,
  or `MTS_MCP_ENV_FILE`) for `MTS_*`/`OBA_*` keys; the real environment wins.
- Menu opens the terminal map automatically in a TTY instead of prompting.
  mapscii 0.3.1 has no start-position flag, so it opens at its default view.

## Known issues
- OpenCode `mts-transit` MCP: resolved. The MCP SDK v2 server refuses the
  classic `initialize` handshake once it serves the `2026-07-28` revision
  (`-32022`). OpenCode now runs it with `"protocol": "legacy"`
  (`~/.config/opencode/opencode.json`); the README documents the same for
  other OpenCode users. Verified: `mts-transit` connected and the
  `feed_status` tool call succeeded through OpenCode.
