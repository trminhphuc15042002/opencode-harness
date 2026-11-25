### Card: code against a contract

The brief names `Contract: <path>@<SHA>`. That file at that SHA is what both sides agreed on.

1. Read it with `git show <SHA>:<path>` together with its examples, not the copy on your branch.
2. Build your side on it and on the stand-in the brief names. Do not wait for the other side and do not read its internals.
3. Never edit the contract, and never send, read or store a field it does not have. Field names, types, nullability and error codes are exact: `null`, a missing field and an empty array are three different things.
4. Test against the contract's own examples: ok, error and edge. Load the example files; do not retype them.
5. Something is wrong, missing or ambiguous: stop and return a blocker that quotes the contract line and the case it does not cover. Do not pick an interpretation.

Report: the SHA you coded against, each example and the test that replays it, the stand-in command, and anything you could not check without the other side.
