# HARNESS-1 TestBench Findings — commit `cd80505`

Status: **FIXED on branch** (post-`064d9cf` working tree; evidence below)

Independent reproduction originally used detached worktree at immutable commit `cd80505`.

```text
BASELINE_UNITTEST_EXIT=0
PATH_TRAVERSAL_REPRODUCED=true
GLOBAL_APPROVAL_BYPASS_REPRODUCED=true
PARTIAL_ACCEPTED_WRITE_REPRODUCED=true
```

## Blocking defects — remediation

1. **Path traversal via `date`** — FIXED: `validate_iso_date` requires `YYYY-MM-DD`; `_safe_filename` + resolve/`relative_to` keep output under `memory/candidates/review-feedback/`.
2. **Global approval bypass** — FIXED: `_requires_human_approval` gates on destination **or** candidate `scope=global` **or** `proposed_target=global_rule`.
3. **Non-atomic Obsidian promotion** — FIXED: validate Obsidian path/content first; write accepted then Obsidian; roll back accepted on Obsidian failure; refuse non-directory parents before any write.

## Additional review targets — remediation

- Candidates must resolve under `memory/candidates/` (strict).
- Obsidian writes always constrained to vault root (default `C:\Users\trmin\ObsidianMind`; CLI `--allowed-obsidian-root` defaults on).
- GitLab PAT (`glpat-...`) rejected in sanitize + `validate-harness.py`.
- Overwrite of existing accepted path refused; symlink escape candidate rejected when OS permits symlink creation.

## Learning card + retrieval loop

- Capture/promote render Context / Problem / Root cause / Solution / Verification / Lesson / Prevention + typed metadata.
- `tools/retrieve-review-lessons.py` filters/ranks accepted lessons by project/domain/tags/query; skips expired by default.
- Ticket intake step documented in `workflows/ticket-to-worktree.md`.

## Evidence

```text
plans/HARNESS-1-blocking-fix-unittest.txt   # 31 review-feedback tests OK (1 skip symlink on Win)
plans/HARNESS-1-blocking-fix-validate.txt   # HARNESS_VALID
```
