### Card: prove the API live before anyone builds on it

The brief's `API ACs` are the ACs a real request must prove. The front end is built from your proof, so it has to be real.

1. Commit your API code first. Start the API from that commit (the dev server or the real build, on the port the brief names) with its real database or dev data. No mock server, no stub, no handler written for the occasion.
2. For each API AC run its request with `curl -i` against the running API: the happy path and, when the AC names an error (invalid, 401, 403, 404, lỗi), a 4xx case. Send the real token and put it back as `<token>` in the file.
3. Write `.forge/api-evidence.md` in your own worktree (the one `.forge/` file you may write) in the format of `E:/config_harmess/templates/api-evidence.md`: header with `Base URL:`, `Commit:` (`git rev-parse HEAD`), `Captured:`, `Source: live`; per AC a section `## AC<n> — <title>`; per case the exact request, then a `response` block with the raw status line, headers and full body. Paste the output of `curl`; never retype, trim or tidy a response. Mark a cut body `…[truncated N bytes]`.
4. If a response differs from the AC, fix the code, commit, and capture again from the new commit. Never edit a captured response by hand.
5. Run `python E:/config_harmess/tools/api_evidence.py --repo <your worktree> --brief <frozen brief path>`; it must print `API_EVIDENCE_PASS`, which proves only the format and a self-declared `Source: live`, so the report is what proves capture. Stop the server and confirm the port is free.

Report: the exact commands (start and each `curl`) with their raw output pasted per case, a case with no reported command counts as not captured; the evidence path, the `Commit:` sha, the `api_evidence.py` output, and any AC the API cannot meet as a `contract:` blocker. Do not commit the evidence file; Forge copies it to the ticket worktree after the merge.
