---
name: ui-qa-browser-use
description: Use when verifying a UI against explicit reference and interaction criteria.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [ui, ux, visual-regression, browser, qa]
  related_skills: [context-handoff]
---

# UI/UX Evidence QA with the OpenChamber Web Browser

## Non-negotiable input contract
Before implementation or browser QA, record:

1. **Reference:** Figma/frame URL, approved screenshot(s), or an explicitly approved written visual spec.
2. **State/data:** route, viewport, theme, locale, auth/fixture state and relevant feature flags.
3. **Acceptance:** visible layout/content/interaction/a11y criteria, including responsive breakpoints.
4. **Evidence matrix:** required screenshots and flows.

No reference means the agent may propose a design, but it must label it as a proposal—not claim it matches a requirement.

## Verification sequence
1. Run deterministic checks: build, relevant unit/component/E2E tests, a11y checks, and screenshots at the agreed viewport(s).
2. Use the OpenChamber built-in web browser (`openchamber_web`) — headed, in-app panel, running in the user's live session. Never enter credentials yourself.
3. Explore only the approved route/fixture flow. Capture before/after screenshots and inspect keyboard/focus/error/loading states.
4. Compare screenshots against the approved reference. Record discrepancies as concrete criteria failures, not subjective guesses.
5. Anything that moves (transitions, loaders, expand/collapse, toasts, animated demos): one screenshot is not evidence. Capture a frame sequence across the motion (e.g. every ~100 ms via `Page.captureScreenshot` in a loop, or a screencast), stitch it into one contact sheet, and check for jumps between consecutive frames, text overflowing its container mid-transition, layout shift, and loops that do not end where they start.
6. Worker self-check evidence plus `ui-qa` visual evidence; Arbiter reviews the visual contract independently. Human approval remains required for intentional visual changes.

## Hermes/Forge runtime: getting a screenshot of a Next.js app
- Browser helpers fail with `BU_CDP_URL ... unreachable` (or `CDP response channel closed`) when the QA Chromium is not running: run `python E:/config_harmess/hermes/qa_browser.py ensure` first, then retry. Do this yourself before accepting a worker's "could not screenshot" — an unverified-by-eye UI is not Done.
- `next build` fails once on Next's security-upgrade notice (the second run passes; ignore the notice's upgrade instructions). Any server started as a plain background terminal exits at once with `stdin is not a tty` (`next dev`, `next start`, even `node server.js`), and `</dev/null` does not help: run it with `pty: true`. Serve the standalone output (copy `.next/static` and `public` into `.next/standalone/apps/web/`, then `PORT=3010 HOSTNAME=127.0.0.1 node server.js`) and curl the route for 200 before dispatching `ui-qa`. Kill the listener afterwards (a leftover server locks `.next`); after a fix round rebuild and restart before the re-check, since the old server serves the old build.
- nexora-accounting: Tailwind is wired only through the `@tailwindcss/turbopack` loader (no postcss config), so a `next build --webpack` build renders unstyled HTML. If Turbopack fails on a worker's node_modules junction, check out the worker commit detached in your own worktree, `pnpm install --frozen-lockfile --prefer-offline` (~10 s, real node_modules), and run a normal `next build` there.
- Capture at 1440x900 (`Emulation.setDeviceMetricsOverride`), then scroll to the table/footer and click a row to see the expanded state. Compare against the Figma frame screenshot; list concrete deviations (wrapping labels, footer layout) rather than "looks fine".
- Full-page capture: `Page.captureScreenshot` with `captureBeyondViewport` on a ~4800px page times out in the daemon; capture in clip chunks of ~1000px (loop over `y`), after re-applying the 1440x900 override and removing `nextjs-portal` dev overlays. The viewport override can reset after navigation, so set it again right before capturing.
- Before trusting a dev port, `curl --noproxy '*' -i` it: a JSON `{"error":{"code":"NOT_FOUND"}}` with a `vary: origin` header means another service owns the port, not Next. Pick an unusual port (e.g. 3217) and a fresh `next dev -p` run; a first run blocked by the upgrade notice only serves 404s, so restart it once.
- Figma side via Figwright: `list_files` returning `[]` (and `get_pages` timing out) means the plugin is not open in any file. Ask the human to open the file, go to the right page and run the Figwright plugin, then export frames with `get_screenshot`; do not retry blind.
- Forge cannot edit files: route even one-line visual fixes to `worker-low` with the exact class change, the test command, and an instruction not to start servers or stage unrelated dirty files.

## Login and empty-database runs
- `ui-qa` and Forge never type a password into the browser. For a throwaway local DB, create the user with the package's create-user CLI using a random password written to a scratch file, tell the human the file path, and ask them to log in once in the QA browser; then dispatch `ui-qa`. Do not dispatch before they confirm, and say so in the brief ("already logged in; if redirected to the login page, stop and return blocked").
- Local account recipe (Windows, pnpm monorepo): the base checkout's `node_modules` may lack the CLI's runner (`tsx` not found), so install in the ticket worktree (`pnpm install --frozen-lockfile --offline`) and run `db:create-user` there with `DATABASE_URL` taken from the base `.env` via `export $(grep -E '^DATABASE_URL=' <base>/.env | tr -d '\r')` (never print it, never copy `.env`). Python on Windows writes the credentials file with CRLF, so `read` leaves a trailing `\r` on the last field (`--role "admin\r"` is rejected): strip it (`tr -d '\r'`) before the loop, and never `head`/`cat` that file, because the first bytes are a password. Create one account per role the cases need (a role with no access, a view-only role, the main accountant/admin), because permission cases cannot be run with a single admin. Dump the dev DB first (`docker exec <container> pg_dump ... > <ticket>/.forge/qa/<name>.sql`) and check the migration count equals the number of migration files before offering to migrate.
- A feature branch is not on staging when staging deploys from `main` only, so run the feature's cases against a local build of the branch. Real ledgers kept outside the repo (a quarter-3 book on a shared drive) are absent locally: brief a worker to seed a realistic but invented data set by the app's own posting API (insert only, idempotent marker prefix in the description, balanced, page-boundary straddle computed from the real query rather than guessed, a manifest of ids written to the ticket's ignored `.forge/qa/`), and tell the human up front which cases need the real ledger or staging (exact row counts, timing, DB tampering) so the report marks them "not run" with the reason instead of passing them on invented numbers.
- Login page showing a generic load-error card (server log: Postgres `42P01` undefined table on `user_session`/`login_attempt`) on a dev DB that migrate calls up to date: drizzle skips any migration whose journal `when` is older than the newest applied row, so a row applied from another branch hides the session migration. Compare `\dt` with the migration files; after the dump and with the human's OK, apply the missing additive SQL file by hand with `docker exec -i <container> psql -v ON_ERROR_STOP=1 < <file>`, and report it.
- A manual-TC run against synthetic data classifies every case as `Đạt`, `Lỗi` (deviates from the TC doc AND the ticket AC), `Lệch tài liệu` (app follows ticket/design, document says otherwise: quote both), `Một phần` (say which steps ran) or `Chưa chạy` (say why); the ui-qa brief states that numbers from the real ledger are not judged, only the behaviour column. Cases needing DB tampering, a second company, other-role logins or production-sized data stay with Forge/the human and are listed up front.
- When the test-case document and the ticket AC disagree (a label shown vs an empty cell, column order, where a field lives), list each conflict for the PO before the run and test against the ticket AC / design; do not silently pick the document.
- Put the sign-out step LAST in the frame list and run it only in the final pass: it deletes the session row, so every earlier-pass logout costs the human another login. A round that must repeat after a fix should omit it.
- Cases that need an empty database (first-run screens): start Docker Desktop if the daemon is down, `CREATE DATABASE <name>` on the existing dev container (never touch the populated one), run migrate with `DATABASE_URL` exported for that DB (an exported variable wins over the `--env-file` entry, so the repo `.env` stays unchanged), create the first user, and start the standalone server with the same `DATABASE_URL`. State the counts (companies, users, roles) in the report as evidence.
- Figma auto-layout puts spacing only in the parent `gap`: a brief for a UI worker says not to add per-block `pt-*`/`mt-*` on top of a `gap-*` (the card came out 11px taller), and that Figma numbered lists are plain text at the content edge, so a native `<ol>` needs `list-inside` with no left padding to match. Ask `ui-qa` to measure card height, gaps between blocks and list left edge first.

## Re-check after fixes
A re-check that returns the same numbers as the previous round, while the source clearly contains the fix, is a stale-build signal, not a failed fix. Before measuring: stop whatever listens on the port, `git rev-parse --short HEAD` must equal the commit under test, `rm -rf apps/web/.next`, rebuild, grep the built chunk for a string only the new code has, and load the page with the browser cache disabled in a fresh browser session. Run installs only inside your own worktree, never in the main checkout (pnpm there prunes packages other sessions rely on).

Overlays: after a restyle that adds wrappers (rounded cards, `overflow-*`), open every dropdown/menu on the screen and `elementFromPoint` the centre of its last visible options; the hit must be the option itself, then click it with real mouse events. Clipping by a parent shows only here, not in jsdom or keyboard runs.

Keyboard bugs: jsdom `user-event` Tab does not model real focus loss (a focused element that becomes disabled or remounts drops focus to `body`). Reproduce with real key events over CDP (`Input.dispatchKeyEvent`) after hydration, log `document.activeElement` per press, and run the same sequence on the base commit to tell a pre-existing bug from a regression. Include the empty-field case, not only the filled one. A common cause of focus dropping to `body` after Tab in a combobox: Chromium >= 132 makes an `overflow:auto` list that actually overflows (no `tabindex`, no focusable child) a Tab stop, so the input blurs, the list closes (`hidden`) and focus is lost; the list only overflows when it has many options (e.g. an empty field showing every account). Fix: `tabIndex={-1}` on the listbox. jsdom cannot reproduce it, so pin the attribute in a unit test and confirm with real keys on a clean build.

Modal dialogs: restoring focus to the trigger must happen after the `<dialog>` has closed (onClose or a tick later). Calling `focus()` while `showModal()` is still open does nothing because the page behind is inert, so focus lands on `body` after Esc/Cancel/confirm. Assert `document.activeElement` after each close path.

Upload/attachment flows: point the storage env var (for example `ATTACHMENTS_DIR`) at a writable temp directory because the default Linux path does not exist on the Windows host; prepare real fixtures (valid PDF/PNG/XML, an `.exe` renamed `.pdf`, exactly the size limit and limit+1, a Vietnamese name with quotes, two copies of one file for duplicate-hash cases) and confirm rejected files never reach the network or the storage directory. Check download headers with `fetch` in the page (`nosniff`, CSP, `Content-Disposition` inline vs attachment, `filename*`). Applying a pending migration to the dev DB for this needs the human's explicit permission in the brief: check `to_regclass` first, run the package's migrate script, never seed or delete, and report the QA rows and files left behind.

A read-only/posted screen needs real rows in the dev DB (period, partner, project); if they are missing, report `blocked` for that frame and ask for permission to INSERT dev rows (insert only, idempotent, SQL quoted in the report).

Re-run the same frames with a lettered list of the previously failed items (measure each: bounding boxes, scrollHeight, caption text) plus a smoke of values that passed before and of sibling routes. State intentional deviations (dropped columns, accepted deviations from Figma) in the brief so they are not reported again. Report new defects separately from regressions.

## Browser safety
- The OpenChamber web browser runs in the user's live session and is visible to them; it is not an isolated profile. Never touch payment, 2FA, or unapproved production routes, and never enter credentials yourself.
- Viewport choices are `mobile`/`tablet`/`desktop`/`fill` via `browser.resize`.

## Verdicts
`pass` requires all agreed checks and evidence. `fail` names each unmet criterion. `blocked` names missing reference/state/dependency. `proposal` is not a pass.
