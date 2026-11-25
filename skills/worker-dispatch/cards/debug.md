### Card: find the cause before editing

1. Reproduce it with one command or one short click path, and keep the raw output. Cannot reproduce: stop and report what you tried.
2. Read the whole error and the code it names. Check what changed recently there (`git log -5 -- <path>`).
3. Trace the wrong value back to where it is first wrong. Write one sentence: "X is wrong because Y, shown by Z".
4. Test that sentence with the smallest probe (a log line, a throwaway test). Wrong: go back to 3 with what you learned. Do not stack fixes.
5. Write the failing test for the cause, then fix it once, in the shared place, not one guard per caller.
6. Search for the same mistake elsewhere (the whole class, not only the line in the report) and list what you found, inside Files/area only.
7. Remove every probe. Run the test, then the neighbouring tests.

Two failed fixes mean the sentence in step 3 is wrong: stop editing and return a blocker with the evidence.

Report: how to reproduce, the sentence, the probe's output, the test red then green, other places checked.
