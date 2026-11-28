### Card: reuse before you write

The brief's `## Reuse` table names what already exists. Work from it:

1. `reuse` row: call the named `path:symbol`. Open it first and read its signature and callers; do not re-implement it.
2. `extend` row: change that symbol in place, smallest change that keeps every caller working, and test the old and the new behaviour. No parallel copy under a new name.
3. `new` row: before writing, search once more by name and by behaviour (synonyms, sibling modules, shared/utils/lib folders). A hit replaces the `new`: use it and say so.
4. Never add a function, component, hook, query, validator or test helper whose body duplicates a candidate or any symbol you find. A candidate that does not fit (signature, layer, safety) is explained in the report, not copied and tweaked.
5. `tools/verify.py` lists copies under `## Duplication` in `.forge/checks.md`: 8 to 11 lines are advisory, 12 or more fail the check unless the brief's `## Reuse` holds `duplicate-ok: <path> — <reason>`. Never edit the brief to add one; ask for it as a blocker.

Report a `## Reuse` section: per row the `path:line` you used; for every `extend` and `new` row the terms and folders you searched and what they returned; any candidate you found that the table missed.
