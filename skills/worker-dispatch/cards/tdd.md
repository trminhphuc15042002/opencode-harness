### Card: tests first

For every AC that changes behaviour and has a test harness:

1. Write one test per behaviour, named after the AC, through the public interface (the screen, the action, the exported function). Do not test a private helper or a mock's own return value.
2. Run only that test and see it FAIL for the right reason: the missing behaviour, not an import or a typo. Keep the failing line for the report.
3. Write the least code that makes it pass. Run the file again, then the neighbouring tests.
4. Cover the boundary that decides the branch: empty, zero, one, many, invalid, and the second time (reset, reopen, resubmit). A test that only hits the happy path pins nothing.
5. Prove the test guards the rule: break the deciding line, the test goes red, restore from a copy (`cp` and `cmp`, never `git checkout --` before the first commit).

Do not:
- weaken, skip or delete a test, raise a timeout or touch the runner config to get green;
- compute the expected value the way the code does (the same formula, a `reduce`, a snapshot built the same way): it passes by construction. Expected values are literals from a worked example or the AC;
- share mutable seed data between tests; each test builds its own and passes alone and in any order;
- use `\b` or other escapes in a regex without reading the saved file back (they have arrived as control bytes);
- claim framework behaviour in a comment or commit message without the doc line or a measurement.

No test harness for this code: say so under Verify and run the real command or screen instead.

Report per AC: test name, the red line, the green line.
