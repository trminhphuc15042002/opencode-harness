---
name: ui-qa-browser-use
description: Use when verifying a UI against explicit reference and interaction criteria.
version: 1.0.0
author: Forge Harness
license: MIT
metadata:
  hermes:
    tags: [ui, ux, visual-regression, browser-use, qa]
    related_skills: [testbench-evidence, arbiter-review, context-handoff]
---

# UI/UX Evidence QA with Browser Use

## Non-negotiable input contract
Before implementation or browser QA, record:

1. **Reference:** Figma/frame URL, approved screenshot(s), or an explicitly approved written visual spec.
2. **State/data:** route, viewport, theme, locale, auth/fixture state and relevant feature flags.
3. **Acceptance:** visible layout/content/interaction/a11y criteria, including responsive breakpoints.
4. **Evidence matrix:** required screenshots and flows.

No reference means the agent may propose a design, but it must label it as a proposal—not claim it matches a requirement.

## Verification sequence
1. Run deterministic checks: build, relevant unit/component/E2E tests, a11y checks, and Playwright screenshots at the agreed viewport(s).
2. Use the `ui-qa` profile's Browser Use MCP only against the **dedicated QA Chromium CDP endpoint** (Chrome or Edge Chromium), never a personal/default browser profile.
3. Explore only the approved route/fixture flow. Capture before/after screenshots and inspect keyboard/focus/error/loading states.
4. Compare screenshots against the approved reference. Record discrepancies as concrete criteria failures, not subjective guesses.
5. TestBench returns evidence; Arbiter reviews the visual contract independently. Human approval remains required for intentional visual changes.

## Browser Use safety
- Browser Use CLI-MCP exposes `browser_exec`, which can execute Python in its dedicated browser session. It is confined to the `ui-qa` profile and must never be added to default, Forge, Luna, Arbiter, TestBench, or Sentinel.
- Use `BU_CDP_URL=http://127.0.0.1:9223` and launch the dedicated `ui-qa-chrome` profile first.
- No cloud mode, browser-use API key, real credentials, payment, 2FA, or personal browsing data.

## Verdicts
`pass` requires all agreed checks and evidence. `fail` names each unmet criterion. `blocked` names missing reference/state/dependency. `proposal` is not a pass.
