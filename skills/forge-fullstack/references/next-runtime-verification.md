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

## Throwaway request counters

To measure how often a function runs per request (query counts), add a temporary `console.log` on the production build, request one page, count lines before and after the change, and remove it before commit with `git diff` showing it gone. A Server Action POST is not covered by a render-scoped `cache`; measure it separately.
