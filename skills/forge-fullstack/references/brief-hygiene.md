# Brief hygiene: parallel subtasks, spec strings, carry-over, examples

Moved from SKILL.md `## Pitfalls`.

- **Parallel subtasks:** give each its own file (e.g. one demo section file per subtask) so merges don't collide on a shared entry file.
- **Spec-sourced strings:** when a subtask needs verbatim texts or rules (error messages, limits), cite the exact spec file and line range in the brief and require tests with the exact string; when the spec has no text, pick a clearly-labelled temporary string and record it as a pending PO question in the report instead of inventing silently.
- **Cross-subtask carry-over:** open product questions (e.g. integer vs decimal money, missing error-colour token) go into each affected brief as defaults and into the final report as pending PO/design decisions.
- **Examples in briefs obey the rules:** before putting a sample value in a brief (a code, a name), run it through the spec's rules; a sample that violates the rule (e.g. a child code that does not start with its parent's) makes the worker rewrite the example or the test silently. When a test case needs an entity that only exists after an earlier test case, seed the demo flag on a different existing entity no test case touches and record the substitution for the PO.
