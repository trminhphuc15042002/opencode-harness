# Turning a Figma design into a worker brief (Figwright)

Use when the user says "fix the UI to match Figma" and the Figwright MCP is connected.

1. `list_files` → note the file and current page; `get_pages` for the page ids. Page ids (e.g. `0:1`) are NOT valid for `get_design_context` — it needs a frame id. Use `search_nodes type=FRAME` to enumerate frames.
2. Large reads (`search_nodes type=FRAME|TEXT`, full `get_design_context`) spill to a file under `cache/spillover/`. Do not page them into context: load the JSON in `execute_code`, filter top-level frames (`parentId == page id`), and print a compact summary (size, fill/stroke hex, radius, padding, gap; text: family/weight/size/line-height/colour). The kernel persists, so helper functions survive across calls.
3. `get_variable_defs` gives the token table (colours, radii, spacing, control/row/sidebar sizes); `get_screenshot` on 2-3 representative frames gives the visual truth. Component states live on the Components page (`search_nodes root=<components page id> type=COMPONENT`): button kinds, badge tones, input default/error/readonly, nav item states.
4. Repeated failing calls trigger a ~1 min server pause: after one failure, change the arguments (frame id, scoped root) instead of retrying, then wait out the pause.
5. Put the extracted numbers (tokens as hex, sizes, text styles per component) directly in the worker brief — subagents cannot see Figma through Forge's session.
6. Compare Figma against the ticket's acceptance criteria BEFORE dispatching. Where they conflict (e.g. AC says a top bar, design has the control inside the sidebar), ask the human which wins via `clarify` and record the decision plus a note to tell the PO when the MR is submitted.
7. Ask the font-loading choice up front (next/font/google vs bundled package) and the scope (shell / table / inputs / dev page) — one `clarify` call with all three.
