### Card: prove the tests bite

A green test that stays green when the code is wrong is not evidence. After the work is green and before you report:

1. For each AC with new or changed logic, pick the line that decides it (the condition, the calculation, the field sent). At most 6 in total, the riskiest first.
2. Copy the file aside, break that one line (negate the condition, drop the field, return the old value, remove the guard), run only the test that should notice.
3. It must go RED for that reason. Still green: the test is the bug. Fix the test, then repeat.
4. Restore from the copy and confirm with `cmp` (never `git checkout --`, it also wipes uncommitted work). At the end `git status --short` shows nothing.

Report this table, one row per AC:

| AC | file:line broken, and how | test that went red | restored |
|---|---|---|---|

`n/a` with a reason is allowed only for an AC that changes text, style or documents. An AC beyond the six riskiest gets a row `not mutated (limit)` with the test that covers it. A reviewer repeats rows at random.
