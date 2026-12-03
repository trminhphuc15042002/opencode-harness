---
name: ui-qa-browser-use
description: Use when verifying a UI against explicit reference and interaction criteria.
version: 1.2.0
author: Forge Harness
license: MIT
metadata:
  tags: [ui, ux, visual-regression, browser, qa]
  related_skills: [context-handoff]
---

# UI/UX Evidence QA with the Forge QA Browser

## Non-negotiable input contract
Before implementation or browser QA, record:

1. **Reference:** Figma/frame URL, approved screenshot(s), or an explicitly approved written visual spec.
2. **State/data:** route, viewport, theme, locale, auth/fixture state and relevant feature flags.
3. **Acceptance:** visible layout/content/interaction/a11y criteria, including responsive breakpoints.
4. **Evidence matrix:** required screenshots and flows.

No reference means the agent may propose a design, but it must label it as a proposal—not claim it matches a requirement.

## Verification sequence
1. Run deterministic checks: build, relevant unit/component/E2E tests, a11y checks, and screenshots at the agreed viewport(s).
2. Use the Forge QA browser (Chromium via `hermes/qa_browser.py ensure`, driven by `hermes/cdp_qa.py`), not `openchamber_web`: its `browser.type` can push keystrokes into the OpenChamber chat box. Type only with `cdp_qa.py fill` (read-back). Never enter credentials yourself.
3. Explore only the approved route/fixture flow. Capture before/after screenshots and inspect keyboard/focus/error/loading states.
4. Compare screenshots against the approved reference. Record discrepancies as concrete criteria failures, not subjective guesses.
5. Anything that moves (transitions, loaders, expand/collapse, toasts, animated demos): one screenshot is not evidence. Capture a frame sequence across the motion (e.g. every ~100 ms via `Page.captureScreenshot` in a loop, or a screencast), stitch it into one contact sheet, and check for jumps between consecutive frames, text overflowing its container mid-transition, layout shift, and loops that do not end where they start.
6. Worker self-check evidence plus `ui-qa` visual evidence; Arbiter reviews the visual contract independently. Human approval remains required for intentional visual changes.

## When to read a reference
Read the file (absolute path, `read` tool) when its trigger matches.
- **Screenshot of a locally built Next.js app:** when the QA browser is unreachable (`BU_CDP_URL`, `CDP response channel closed`), a build or dev server will not start or serves 404/unstyled pages, a full-page capture times out, or Figwright returns no files, read `E:/config_harmess/skills/ui-qa-browser-use/references/next-screenshot-runtime.md` first; skipping it repeats the tty, port, Tailwind/Turbopack and capture-chunk mistakes already paid for.
- **Login, empty or seeded database, manual test-case runs:** before a run that needs a logged-in session, a throwaway or seeded database, an offline or tampered-data case, or a PO test-case set, read `E:/config_harmess/skills/ui-qa-browser-use/references/login-and-empty-db.md` first; skipping it loses the rule that nobody types a password, the local account recipe, the case classification (`Đạt`/`Lỗi`/`Lệch tài liệu`/`Một phần`/`Chưa chạy`), the sign-out-last rule and the sibling-screen control.
- **Re-check after a fix round:** before measuring again after a fix (same numbers as last round, overlays, keyboard or focus bugs, modal dialogs, uploads, read-only screens), read `E:/config_harmess/skills/ui-qa-browser-use/references/recheck-after-fixes.md` first; skipping it mistakes a stale build for a failed fix and misses clipping and focus defects that only real browser events show.

## Browser safety
- The Forge QA browser is visible to the user and keeps its own persistent profile. Never touch payment, 2FA, or unapproved production routes, and never enter credentials yourself.
- Viewport choices: mobile 390x844, tablet 820x1180, desktop 1440x900 via `cdp_qa.py shot <tab> <out.png> WxH`.

## Verdicts
`pass` requires all agreed checks and evidence. `fail` names each unmet criterion. `blocked` names missing reference/state/dependency. `proposal` is not a pass.
