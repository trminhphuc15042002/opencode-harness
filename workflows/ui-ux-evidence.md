# UI/UX Correctness Gate

## Purpose
Prevent AI from treating an approximate UI as "close enough" when an approved requirement exists.

## Required contract

| Field | Required evidence |
|---|---|
| Reference | Figma/frame link, approved screenshots, or written visual spec |
| Route/state | URL, deterministic fixture, theme, locale, viewport(s), flags |
| Visual checks | layout, typography, spacing, color/contrast, content, empty/loading/error states |
| Interaction checks | pointer, keyboard, focus order, validation, navigation, responsive behavior |
| Accessibility | semantic role/name, keyboard path, relevant automated axe result |
| Evidence | named screenshots and command output saved beside task handoff |

## Gate sequence

1. Forge turns the source requirement into an evidence matrix before coding.
2. Maker implements from that contract and runs deterministic component/E2E/a11y plus screenshot checks (self-check).
3. `ui-qa` inspects the real rendered route and required flows in the Forge QA browser (`agents/ui-qa.md` Step 2; never `openchamber_web`, which leaked keystrokes into the chat); a Figma reference is fetched with Figwright `get_screenshot`.
4. Arbiter compares evidence to the contract and returns pass/fail/blocked; the maker cannot approve itself.
5. A human approves intentional visual deviation, new design proposals, or changed baselines.

## Important limitation
Browser automation can prove that a particular UI was rendered and a flow ran. It cannot independently infer an unstated design intent. Snapshot/reference acceptance is the source of truth.

