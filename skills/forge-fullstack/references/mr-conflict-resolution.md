# Open MR shows merge conflicts / branch behind target

Use when the human reports the forge host (GitLab) blocking an open MR: "merge conflicts", "N commits behind".

## Merge, do not rebase

The PO reviews `git diff <sha they graded> <new head>`. A rebase rewrites those commits and breaks that diff; a merge of `origin/main` keeps them. Rebase only when the human or PO asks for it (see the bullet "Rebase onto main when the base MR just merged, with a type-only fallout" in `references/mr-publish-and-po-rounds.md`).

## Steps

1. `git fetch origin`, then create a throwaway worktree on the ticket branch by ABSOLUTE path (`git worktree add <repo>/.worktrees/<ticket>-merge <ticket-branch>`). The base checkout is usually on `main` with the human's dirty files; never switch it.
2. `git merge origin/main --no-commit --no-ff`, then `git status --short | grep -E '^(UU|AA|DU|UD)'` to list conflicted files. Usually one or two.
3. Find what each side changed before editing: `git diff <merge-base> origin/main -- <file>` and `git diff <graded sha> <branch head> -- <file>`. Resolve by intent, keep both sides' edits.
4. Commit the merge, then run the repo's full verify (install, typecheck, lint, all package tests, build) in that worktree: main also brings engine/package changes that can break the branch even when the conflict was one doc file. Retry `next build` once on the known security-notice gate.
5. Fold any pending doc-only fix (Forge cannot edit files, so a `worker-low` makes it) in before the last push: it lands on top of the merge commit and changes the head. In the MR note give the final head and say which commits changed code (the graded range) and which are merge/doc only, so the PO does not re-grade the merge as new work.
6. Push (plain push, fast-forward) after the human has approved pushing this branch; report the new head, the files conflicted, and the verify counts. Tell the human the cleanup of the temp worktree is pending their OK.

## Conflict inside a huge one-line file (HTML wireframes, minified data)

Line-based merge sees the whole file as one line, so both sides conflict. Merge at word level instead: for base, ours and theirs, convert to tokens (`text.replace('\n','\x02\n').replace(' ',' \n')`), run `git merge-file -p ours base theirs`, then undo the tokenisation (`.replace(' \n',' ').replace('\x02\n','\n')`). Exit code 0 means no overlapping edit. During a `git rebase`, the conflict hits one replayed commit: take base=`<commit>^`, theirs=`<commit>`, ours=`origin/main` via `git show <rev>:<path>`, tokenise on HTML tags with `re.findall(r'<[^>]*>|[^<]+', s)` and `difflib.SequenceMatcher` to print only the changed spans of each side (never `sed`/`grep` the conflicted file: one-line files flood the terminal). Usually one side rewrote a sentence and the other inserted a new paragraph after it: keep main's block and insert the paragraph at an anchor string (assert it occurs once), then `git add` and `GIT_EDITOR=true git rebase --continue`. Then assert with `grep -o -F '<phrase>' file | wc -l` that every phrase added by each side occurs exactly once and no `<<<<<<<` remains.
