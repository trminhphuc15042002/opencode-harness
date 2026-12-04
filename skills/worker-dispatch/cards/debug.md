### Card: find the cause before editing

1. Reproduce it with one command or one short click path, and keep the raw output. Cannot reproduce: stop and report what you tried.
2. Read the whole error and the code it names. Check what changed recently there (`git log -5 -- <path>`).
3. Trace the wrong value back to where it is first wrong. Write 2-3 ranked guesses, each as "X is wrong because Y; if so, probe P shows Z". One guess only anchors on the first idea.
4. Probe the top guess with the smallest check (a log line, a throwaway test). Tag every probe log with one prefix (`[DBG-<ticket>]`) so step 7 is one grep. Wrong: next guess, or back to 3 with what you learned. Do not stack fixes. Slow, not wrong: measure a baseline (timer, query plan) before changing code.
5. Write the failing test for the cause, then fix it once, in the shared place, not one guard per caller.
6. Search for the same mistake elsewhere (the whole class, not only the line in the report) and list what you found, inside Files/area only.
7. Remove every probe (grep the prefix). Run the test, then the neighbouring tests.

Two failed fixes mean the guesses in step 3 are wrong: stop editing and return a blocker with the evidence.

Report: how to reproduce, the guesses and which held, the probe's output, the test red then green, other places checked.
