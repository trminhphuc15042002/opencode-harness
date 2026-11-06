# PO review round on a docs-only MR (test-case / spec tables)

Applies when the MR changes only a Markdown spec such as `docs/test-cases.md` and the PO's feedback is an itemised list plus "rebase onto main".

## Order of work

1. In the ticket worktree: `git fetch origin`, `git rebase origin/main`. Resolve the conflict first, edit second, so the PO's `git diff <graded sha> <new head>` shows only the fixes.
2. Table-row conflicts (two sides touched adjacent rows): keep BOTH rows, delete only the marker lines and the stale duplicate of the row the other side already changed (`sed -i -e 'Nd' ...` with line numbers from `grep -n '^<<<<<<<\|^=======\|^>>>>>>>'`; delete the highest line numbers in one invocation or use separate calls). Then `grep -c '^<<<<<<<\|^>>>>>>>'` must print 0 before `git add` and `GIT_EDITOR=true git rebase --continue`.
3. Apply the review items with one Python script: `rep(old, new)` helper that asserts `t.count(old) == 1`. A non-unique anchor (a trace-table row that repeats in several sections) fails loudly; anchor on the preceding row that is unique instead. Check `file docs/x.md` for LF vs CRLF before writing back, and write with `newline=''` to keep the endings.
4. Commit, then publish the rebased history with `git push --force-with-lease origin <branch>` (rebase changes SHAs; the harness flags it, smart approval accepted it after the human asked for the push).

## Rules that kept recurring

- **Verify the reviewer's data claim at the source** before pinning examples: when a case points at a row in an Excel handover file, open it (`uv run --with openpyxl python -c ...`, `read_only=True, data_only=True`) and confirm invoice number, quantity and the exact column header. Put the invoice number and quantity in the case, not the amounts, if the doc has a no-real-numbers rule.
- **Name the exact column**: when a case compares an app field with an export column, quote the column's real header and say which similarly named column must NOT be used (a pre-tax vs post-tax column with the same name as an app field is a false-mismatch trap).
- **Closing a question ripples**: when a Q is answered, also edit (a) every test case that says "not checked, see Qn" so it now checks the answer, (b) the version-change table row, (c) the question's "impact" cell. Mark the story AC as pending the story author, because the story is a different MR.
- **Counts in prose**: when a new open question joins an existing "one place without a test case" sentence, grep the doc for every restatement (version table, section intro, MR description) and change them together.
- **Trace tables must match the case's own AC column**: a trace row only claims what a case actually types or checks; split an AC into "(part)" rows rather than claiming the whole.
- **No spec line numbers**: refer to the spec by section name; line numbers drift. Use a regex sweep (`, dòng ~\d+`) and re-grep for leftovers.
- **Question numbering out of section order**: add one sentence next to the section's numbering note explaining why a later number sits in an earlier section.
- **Run-order tables**: when a section's case needs a shared test company, say in the company table and the order bullet whether it runs before or after the long-running cases, and update any case whose expected counts depend on it.
- The MR description is a separate edit (`glab mr update`, see the bullet "Editing an existing MR description" in `references/mr-publish-and-po-rounds.md`); if the CLI token is too weak, hand the human paste-ready text.
