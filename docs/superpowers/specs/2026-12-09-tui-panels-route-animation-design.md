# Design: colored panel TUI with animated route marker

Date: 2026-12-09

## Intent and why
The interactive wizard (`mts-mcp`) currently prints plain text lines below a colored
logo. The user wants the terminal output to read like an intentional interface:
colored boxes grouping the trip data, tidy aligned columns, and a marker that
travels the route line in place so you can watch the trip unfold. This is a
presentation change for the human-facing wizard only.

## Goals
- Stacked box panels: From/To header, route sketch, one panel per itinerary option.
- Aligned time / route / detail columns inside option panels.
- A marker animating along the existing ASCII route sketch, in place, then resting
  at the destination.
- Keep the colored Indepentest logo/banner unchanged at the top.

## Non-goals
- No changes to MCP tool output, CLI subcommand output, or `service.plan_trip_text`.
- No new dependency (no Textual/curses/rich); stdlib ANSI only.
- No full-screen app, no mouse, no external mapscii rewrite.

## Anti-goals (what would make this a failure)
- Breaking NO_COLOR / TERM=dumb / non-TTY / non-UTF-8 behavior that tests enforce.
- Hanging in pipes or CI with cursor-control escape sequences.
- Duplicating trip planning logic or the route-sketch geometry.

## Constraints
- Python 3.14 venv, pytest, `NO_COLOR`/`TERM=dumb` fallbacks, 80x24 minimum grid.
- Existing `render_trip_ascii(feed, itinerary, origin, destination)` API and its
  tests must keep working.
- Terminal size from `shutil.get_terminal_size`, capped width (<= 72 cols), simple
  truncation with `…` for long labels.

## Approaches
- **A (chosen): inline panels + in-place animation.** Reuse the existing sketch
  grid; add a helper exposing its ordered cell path; redraw frames with ANSI
  cursor-up. Smallest change, preserves every fallback, no dependency.
- **B (rejected): full-screen Textual/curses app.** Better interactivity, but adds a
  dependency, loses pipe-friendly output, and roughly triples code/tests.
- **C (rejected): panels only, no animation.** Does not deliver the traveling marker
  the user asked for.

## Design
1. `mapviz.py`: factor the grid/to_cell/bresenham logic so a new
   `route_cells(feed, itinerary, origin, destination, width, height) -> list[(row, col)]`
   returns the ordered marker path (start -> stops -> destination). `render_trip_ascii`
   keeps its signature and output, built on the same shared helper.
2. `service.py`: expose `plan_trip_data(...) -> (origin, destination, itineraries, header)`
   as a thin public wrapper over the existing `_plan_itineraries`; `plan_trip_text`
   reuses it. No behavior change.
3. New `python/src/mts_mcp/tui.py` (view layer):
   - `panel(title, lines, width)` -> bordered block using `┌─┐│└┘`, with `+---+`
     fallback when stdout is not UTF-8, and no color codes when color is disabled.
   - `trip_panels(origin, destination, header, itineraries, sketch_lines)` ->
     aligned option rows (time / route / detail) built directly from `Itinerary`
     objects (no parsing of formatted text).
   - `animate_route(lines, cells, ...)` -> writes the sketch panel once, then
     rewrites only its grid rows with the marker (`◉` when UTF-8, `@` otherwise)
     using `\033[<n>A`, sleeping a short fixed delay per frame, capped to ~10s by
     sampling long paths. Leaves the final frame at the destination.
   - Animation runs only when stdout is a TTY, UTF-8, `TERM != dumb`, and no
     `NO_ANIMATION` env; otherwise prints the final frame immediately. Color of the
     marker still follows the existing `_color_enabled` rule.
4. `interactive.py`: `run()` calls `service.plan_trip_data`, renders panels via
   `tui.py`, invokes `animate_route` when the sketch exists, keeps the existing
   error handling and optional mapscii prompt. Existing logo/banner untouched.
5. Footer hint line after panels (e.g. `Enter: plan   k: API key   m: map   q: quit`)
   with no new keybindings — this is a prompt wizard, not a full-screen app; the
   hints describe the existing prompts.

## Tests
- Panel rendering: exact lines at fixed width, plain/ASCII fallback, truncation.
- Option alignment from real `Itinerary` fixtures.
- `route_cells`: starts at A, ends at B, contains all sketch cells; existing map
  tests unchanged.
- Animation: with sleep/write injection, frames place the marker at expected cells;
  skip path emits exactly one final frame for non-TTY / NO_ANIMATION / dumb.
- Full suite (currently 45) must stay green; add roughly 8-12 tests.
- Manual: run the wizard through a pty, confirm frames and panel layout, and a
  plain pipe run to confirm escape-free output.

## Left to the builder
- Exact frame delay (start with 0.12s, sample to ~10s cap).
- Panel width cap (start at 72 cols) and whether the option panel shows one or all
  itineraries (start with all, as today).
