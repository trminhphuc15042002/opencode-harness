# UI fix rounds and accessibility briefs

Use when a screen built by workers goes through `ui-qa`, or when the human asks to finish leftover accessibility items.

## Fix round after `ui-qa` (order)
1. `ui-qa` returns a defect table (area, Figma value vs actual, severity). Put the open decisions into ONE `clarify` form: conflicts between Figma and a spec test case (default to the signed-off spec/test case and record the deviation for the PO), and which minor defects to fix.
2. One `worker-low` brief per fix round listing only the confirmed defects, with the exact target structure (flex/overflow classes, caption text, count rule). jsdom cannot measure layout, so require class-level or structure assertions in tests and say so in the report; real pixel proof comes from the re-check.
3. Merge ff-only, rebuild, restart the app (see `ui-qa-browser-use`), dispatch `ui-qa` again with the SAME frames and a numbered recheck list (A, B, C...) so each fixed defect is measured, plus a smoke of previously passing values and sibling routes (the shell change can regress other pages).
4. Then a fresh `arbiter` on the fix commit only. Hand it the ui-qa evidence for real-viewport behaviour (it runs no browser) and ask it to classify any NEW defect ui-qa found as regression vs pre-existing by reading the diff.

## Accessibility checklist for tree + drawer screens
Put these in the brief as binary items; each needs a userEvent test.
- Treegrid: roving tabindex (one tab stop; selected row, else first visible; fall back to nearest visible ancestor when rows collapse); Up/Down, Home/End, Right (expand, then first child), Left (collapse, then parent), Enter and Space open the row action (preventDefault on Space); chevrons tabindex -1; no expand/collapse while a search forces rows open.
- A row action icon must be a real menu (`aria-haspopup`, `role=menu`/`menuitem`, arrow keys, Esc returns focus, outside click/Tab closes, click does not also select the row) or be removed; an icon that only duplicates the row click is a defect. Also open it from ContextMenu / Shift+F10 on the row.
- Non-modal drawer: listen for Escape on `document` while open (a handler on the dialog is lost when focus falls to body), ignore already-handled events; never natively `disabled` the focused Save button while busy (focus drops to body) - use `aria-disabled` plus a guard; after a failed save move focus to the invalid field or the alert (`tabindex=-1`).
- After deleting the focused row, move focus to the next visible row, else previous, else the search input, else the add button; never body. Do not compute the target inside the callback that was captured before the delete: the list refreshes afterwards (and a search can empty it), so store an ordered candidate list, resolve it against the CURRENT rendered rows once the removed id is gone, then clear it (also on the next key/click so it cannot steal focus later). Tests must `rerender` with the row removed from the data; a test that keeps the data unchanged hides this bug.
- Rows handle `onContextMenu` (preventDefault, open the row menu) so right-click and the Windows ContextMenu key do not show the browser menu on top.
- Action buttons inside a roving row that stay tabbable (e.g. restore) are fine if a comment says why.
