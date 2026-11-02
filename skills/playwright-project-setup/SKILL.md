---
name: playwright-project-setup
description: Use when adding E2E tests or updating Playwright Chromium.
---

# Playwright in projects + shared QA browser

Two separate things; never mix them.

## 1. Hermes/Forge QA browser (shared, auto-updated)
- `E:/config_harmess/hermes/qa_browser.py` runs the newest Playwright Chromium from `%LOCALAPPDATA%\ms-playwright` on CDP 127.0.0.1:9333.
- `qa_browser.py update` = `npx -y playwright@latest install chromium`, restart onto it only if no real page is open, then delete older chromium/headless-shell/ffmpeg revisions.
- Windows Task Scheduler task **"Forge QA browser update"** runs it Mondays 09:30 (StartWhenAvailable), log `%LOCALAPPDATA%\hermes\forge-harness\qa-browser-update.log`. No resident process.
- New machine: re-register the task (Register-ScheduledTask, py 3.14 python.exe, `cmd /c ... update > log 2>&1`).
- Security fixes for Chromium ship to Playwright weeks after Chrome; updating Chrome/Edge does NOT update Playwright's Chromium.

## 2. A project that needs E2E tests
- Add `@playwright/test` as an exact devDependency (no `^`), commit the lockfile. The project's Playwright version decides its Chromium revision.
- Browsers: `pnpm exec playwright install chromium` (local) — the shared cache is disposable; a pruned revision is simply re-downloaded.
- CI (GitLab): use image `mcr.microsoft.com/playwright:v<same exact version>-noble` for the e2e job only; keep other jobs on `node:22`. Version in image tag MUST equal package version or browsers mismatch.
- Bump Playwright like any dependency: separate MR, bump package + CI image tag together, run e2e.
- Do not depend on the QA browser (9333) from project tests; tests launch their own browser.

## Pitfalls
- `find_browser` must sort revisions numerically (`chromium-999` < `chromium-1248`).
- `npx playwright install` outside a project prints a big "project does not depend on Playwright" warning — harmless.
- Never prune the revision the running QA browser uses (files locked → half-deleted dir); `update` skips pruning when the restart was deferred.
