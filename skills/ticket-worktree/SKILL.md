---
name: ticket-worktree
description: Use when starting a named Huly or Jira code ticket.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [forge, fullstack, workflow]
  related_skills: []
---

# Ticket Worktree

Capture identity and acceptance criteria, verify base repository safety, then run `tools/new-ticket-worktree.py`. Work only in the returned worktree (`SESSION_CWD`). Reject duplicate branch/worktree or dirty base unless explicitly allowed.

## Durable session binding (OpenChamber-like)

- One **ticket/PR** maps to one **persistent** named Git worktree + branch.
- One or more OpenChamber/OpenCode sessions use that same worktree as CWD (not a new random worktree per chat).
- `--dry-run` prints `SESSION_CWD` / `BRANCH` and must not mutate git.
- Do **not** use disposable worktrees (OpenChamber `session.moveToWorktree`) for the ticket/PR lifecycle.
- Ensure `.forge/` stays local-only (tool excludes it before writing `task.md`).

## Resolving an existing MR's conflicts

- Never merge in the base checkout when it is dirty. `git fetch origin main <branch>`, then `git worktree add -f ../<name>-wt origin/<branch> --detach`, `git merge --no-ff origin/main`, resolve, commit, `git push origin HEAD:<branch>` (no force).
- Resolve by keeping main's new behaviour and the MR's intent; then update sibling tests that assert the changed text (case-sensitive regexes break on renamed labels).
- A fresh worktree has no `node_modules`: run `pnpm install --frozen-lockfile` (offline store, ~10s) before vitest/eslint. Treat tsc errors on framework-generated types (e.g. Next `LayoutProps`) as pre-existing; confirm they are outside the diff.
- Remove the worktree afterwards (ask the human first).

## Cleaning up merged worktrees and branches

Run when the human asks to tidy; every step is read-first, delete-second.

1. `git fetch origin --prune`, then list worktrees with `git worktree list --porcelain`. For each one record: is HEAD an ancestor of `origin/main` (`git merge-base --is-ancestor <head> origin/main`), and `git -C <path> status --short` (dirty count).
2. Cross-check `glab mr list` (open) and `glab mr list --merged`. Ancestry is the safe merge test; a squash-merged branch never shows as an ancestor, so leave it and tell the human. Keep every worktree and branch tied to an open MR, including stacked MRs and worker sub-branches, until the MR merges.
3. Remove only merged + clean worktrees. A dirty one that holds only untracked scratch (`.qa/`, logs) may be force-removed; say so in the report. Leave dirty ones with real changes.
4. `git worktree prune`, then `git branch --merged origin/main --format='%(refname:short)' | grep -v '^main$' | xargs git branch -d` (`-d`, never `-D`).
5. Windows leaves the directory behind after `git worktree remove` ("Directory not empty"): `rm -rf` it afterwards.
6. Orphan dirs (under `.worktrees/` or a sibling worktree root, no longer in `git worktree list`) are decided by content, not name: hash every file with `git hash-object --stdin-paths` and test `git cat-file --batch-check` for `missing`, skipping `node_modules`/`.next`/`.git`. Batch it in one Python call; a per-file shell loop times out. Only build output (`next-env.d.ts`, `tsconfig.tsbuildinfo`, `.env` copies) as the leftover means safe to delete; any other missing blob means ask first.
7. Delete large orphan trees with `rm -rf` in small batches or as a background job (a loop over dozens of `node_modules` trees exceeds the foreground timeout); re-list afterwards to confirm nothing remains.
