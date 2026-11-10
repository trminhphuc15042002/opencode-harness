# Verifying Next.js runtime behaviour on a production build

Use when a ticket item changes something that only shows at runtime (an env flag, an error boundary, a dynamic route). Unit tests and a dev server do not prove it; the standalone production build does.

## Serve the build

1. `next build` (retry once if it stops at a security notice), copy `.next/static` and `public/` (if present) into `.next/standalone/apps/web/`.
2. Start `node .next/standalone/apps/web/server.js` as a background terminal with `pty: true`, a free `PORT`, `HOSTNAME=127.0.0.1`.
3. Stop the server before the next build and confirm the port is free (a live server locks `.next/standalone`).
4. Export only `DATABASE_URL` from the root `.env` (`grep`/`cut`, never `source`, never print it).

## Env-flag gating (page returns 404 unless a flag is set)

- The page must read the env at request time (`export const dynamic = "force-dynamic"`), otherwise Next may freeze the value at build time. Check the route is listed as dynamic in the build output.
- Evidence is two HTTP codes from the same build: flag unset -> 404, flag exactly the accepted value -> 200, plus a near-miss value (`true`, `0`, empty) -> 404. A 500 instead of 200 usually means `DATABASE_URL` was missing, not that the gate is wrong; rerun with it.
- Put the flag in the staging compose file, not the production one, and grep that the Dockerfile does not set it.

## Error boundaries (`error.tsx`)

- Read the file-convention page in `node_modules/next/dist/docs` first: the recovery prop name changed between versions (16.3+ passes `retry`, `reset` is the secondary one) and `error` is typed `unknown`, so narrow it before reading `digest`.
- Put `error.tsx` at the app root so it also catches errors from a nested route-group layout (a DB failure in the shell layout); a boundary inside the group would not.
- Never render `error.message` or the stack (it can carry query text or hosts); show only `digest` so a person can find the server log line.
- Prove it by pointing `DATABASE_URL` at a closed port (`postgres://u:p@127.0.0.1:1/x`, never the real `.env`) and requesting a page: expect HTTP 500, an HTML/RSC body with no `ECONNREFUSED`, `Failed query`, host or stack, and the project's error screen after hydration. curl alone shows only Next's empty `__next_error__` shell, so confirm the visible screen in a real browser (CDP) and compare the displayed digest with the digest printed in the server log. Click the retry button once and confirm it triggers exactly one refetch.
- `global-error.tsx` (errors in the root layout) is a separate item; say it is not covered.

## Empty-database check (first-run screens, e.g. "system has no company")

A TC that says "run on an empty database, not staging" needs its own database; never empty the dev one.

1. Docker Desktop off: ask the human, start it from the shell, poll `docker info`. Create a separate DB on the existing Postgres container: `docker exec <container> sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE <name>"'`. Ask first; it is additive and leaves the dev DB alone.
2. Point commands at it by exporting `DATABASE_URL` built from the root `.env` with only the db name swapped (`sed -E 's#/[^/]+$#/<name>#'`, never print it). An exported variable wins over `--env-file-if-exists`, so the db scripts and the standalone server both pick it up even from a worktree that has no `.env`.
3. `pnpm --filter @nacc/db db:migrate`, then the repo's create-user command for the first account (random throwaway password piped on stdin, kept in a scratch file, never echoed). Confirm with `select count(*)` that company and role tables are 0 and the user table is 1.
4. Serve the branch build on a spare port (see "Serve the build"), curl-check that `/` redirects to the login page.
5. Login: the browser tool must not type passwords, so the human logs in once in the QA browser (give the scratch file path, not the password); `ui-qa` then reuses the session for screenshots.
6. Close-out: stop the server, confirm the port is free, and offer to drop the extra DB and delete the password file.

## Throwaway request counters

To measure how often a function runs per request (query counts), add a temporary `console.log` on the production build, request one page, count lines before and after the change, and remove it before commit with `git diff` showing it gone. A Server Action POST is not covered by a render-scoped `cache`; measure it separately.

## Situational pitfalls moved from SKILL.md

- **Running the manual TC set for the PO (local build):** on a UI ticket do this pass BEFORE the final `arbiter`, not after it: a real-browser run found a keyboard bug that green jsdom tests and an approving arbiter both missed, and a fix after approval then needs its own browser re-check (fresh build, same checks, report which commit each run used). Serve the branch build (see the bullets "Serving the app for a visual check needs the DB" and "Unverified UI interaction"), then give `ui-qa` the spec file + section, the URL, the commit SHA and these rules: run rows in TABLE order (later cases reuse earlier cases' entities in shared in-memory mock state), classify each TC as pass / fail / partial / blocked, and mark steps that need screens or roles the build lacks (voucher, ledger, audit log, year creation, login roles) as blocked with the missing screen named, never faked; list the blocked TCs up front so the report is not read as failures. The server and its mock state are Forge's: tell `ui-qa` not to restart them. Pre-flight before dispatching `ui-qa`, not after it reports blocked: the app needs Postgres even when the feature runs on a mock (the shell gate reads company/year from the DB), so run `docker info`/`docker ps -a` (a container with a restart policy comes back by itself once Docker Desktop is up; do not `docker start` blindly), read-only row counts via `docker exec <container> psql -U <user> -d <db> -At -c "select count(*) ..."`, and put the one-variable `DATABASE_URL` export recipe from the bullet "Serving the app for a visual check needs the DB" verbatim in the brief with an order never to print `.env` (sourcing the whole `.env` is the fragile way). If Docker is off, ask the human before starting it (Docker Desktop can be launched from the shell, then poll `docker info`; do not use a bare `start` in bash, it opens an interactive cmd that hangs the call), then check `\dt` and row counts for migrations before assuming `db:migrate` is needed. Afterwards, Forge compares messages word for word against the report, then posts the table + commit SHA + environment as an MR note (`glab mr note create`), and tells the human about any fail before deciding fix vs. record.
- **Unverified UI interaction:** curl/unit evidence does not cover real clicks. Subagent "browser failed to start" usually means the Forge QA browser is not running (CDP port refused), not a broken browser: run `python E:/config_harmess/hermes/qa_browser.py ensure` first, then dispatch `ui-qa`. Forge serves the app for it: build, copy `.next/static` and `public` into `.next/standalone/apps/web/`, and start `node .next/standalone/apps/web/server.js` as a background terminal with `pty: true` (without pty it exits at once with "stdin is not a tty"; the same holds for `next dev`/`next start`/`pnpm exec next`, so do not debug Next or pnpm when you see that message: relaunch with `pty: true`; redirecting stdin from /dev/null does not help); curl 200 on the routes before dispatch, give `ui-qa` the URL, and stop the server afterwards.
- **Serving the app for a visual check needs the DB:** the shell gate (company/year) queries Postgres on every route, so without `DATABASE_URL` the page is a bare "server error" and a stale schema gives `column ... does not exist`. Export only the one variable (`export DATABASE_URL="$(grep -h '^DATABASE_URL=' .env | tail -1 | cut -d= -f2- | tr -d '\r')"`; sourcing `.env` breaks on a BOM and comment lines), ask the human before `db:migrate`/`db:seed:dev` (run them from `packages/db`; they are not root scripts), and check the port is free first (an old server on it answers 404/500 and hides your new build). Measure with `getBoundingClientRect` at the requested viewports; compare against the same element with the class removed to prove whether a width problem is yours or pre-existing.
- **Layout fixes after a shell wrapper change:** when a shared wrapper becomes a flex column, any child using `mx-auto` shrinks to content; the fix is `w-full` on the child, and a repo-wide grep for `mx-auto` finds sibling cases.
