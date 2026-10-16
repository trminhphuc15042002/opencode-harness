---
name: ui-qa-browser-use
description: Use when verifying a UI against explicit reference and interaction criteria.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [ui, ux, visual-regression, browser, qa]
    related_skills: [arbiter-review, context-handoff]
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
5. Worker self-check evidence plus `ui-qa` visual evidence; Arbiter reviews the visual contract independently. Human approval remains required for intentional visual changes.

## Browser safety
- The OpenChamber web browser runs in the user's live session and is visible to them; it is not an isolated profile. Never touch payment, 2FA, or unapproved production routes, and never enter credentials yourself.
- Viewport choices are `mobile`/`tablet`/`desktop`/`fill` via `browser.resize`.

## Verdicts
`pass` requires all agreed checks and evidence. `fail` names each unmet criterion. `blocked` names missing reference/state/dependency. `proposal` is not a pass.
