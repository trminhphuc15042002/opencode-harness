### Card: UI from Figma

Figma is the spec. Before the first UI edit:

1. Figwright `ping`, then `get_design_context` for every node the `UI:` line names; `component_map` and `token_map` to find what the repo already has. No plugin or no design for a node: return a `figma:` blocker, never guess.
2. Take sizes, spacing, colours, fonts, radii and texts from that data, not from a screenshot and not from taste. Layout follows the frame's nesting and auto-layout, not absolute offsets.
3. Reuse the existing component and token when they match. A Figma value that conflicts with a token or an AC goes under Follow-ups for the designer, not into code.
4. Do not draw elements the brief lists as out of scope, even when the frame shows them.

Check in the code you write:
- every state: default, hover, focus, disabled, loading, empty, error, read-only, long text;
- an error is tied to its field: `aria-invalid`, `aria-describedby`, the error border; focus goes to the first wrong field;
- Esc, Tab and Enter work inside dropdowns and dialogs, and Esc in a dropdown does not close the drawer behind it;
- the message a user reads matches the condition that blocked them.

If a visible behaviour changed, update the expected column of the test cases the brief names.
You do not certify the look: the UI check compares the running app with Figma. No Figma in the brief: follow the reference path on the `UI:` line.
