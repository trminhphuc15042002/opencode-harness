# Security scan of skills/volt

Date: 2026-11-28. Content scanned is exactly what `skills/volt.upstream.json` hashes (SKILL.md only; the packs hold no scripts).

- Scanner: `scan_skill` of the skillspector MCP server, version 2.5.0, static analyzers only (`use_llm=false`, scan_mode `static-only`, no LLM analyzers ran), run once per `skills/volt/<pack>`.
- Extra checks with `rg` over `skills/volt` (all `.md` and `.ps1`): pipes of `curl`/`wget`/`iwr`/`irm` into a shell or `iex`, `base64`, `-EncodedCommand`, `eval`, `Invoke-Expression`, `chmod +x`, `rm -rf`, `sudo`, redirects or `tee` into `~`, `/`, `$HOME`, `%USERPROFILE%`, unpinned `npx`/`npm i -g`/`pip install`/`dotnet tool install`, and every `http(s)://` host.
- Result of the `rg` checks: no pipe-to-shell, no encoded command, no `base64`, no `sudo`, no write outside the skill directory. Hosts are documentation links (github.com, nextjs.org, auth0.com, sentry.io, supabase.com, azure.github.io, docs.oasis-open.org, ...) and `http://localhost` examples. Remaining hits are listed under the pack they belong to.
- No pack has a high-severity finding that is real, so none was removed from `download-all.ps1` or from the repo. No pack content was edited.

| Pack | Scanner verdict | Findings | Disposition |
|---|---|---|---|
| aspnet-core | SAFE, risk 0 | none | accept |
| auth0-aspnetcore-api | CAUTION, risk 28 | 6x PE3 "credential access" (HIGH): SKILL.md:4, :16, :158, :177 (two), :236 | accept: false positives, the matches are the words "access token(s)" in prose, a `curl` test example with a placeholder token (:158) and doc links; no credential file is read |
| auth0-nextjs | CAUTION, risk 26 | 6x PE3 "credential access" (HIGH): SKILL.md:238, :239 (four), :273 | accept: false positives, the matches are advice to keep `AUTH0_SECRET` in `.env.local` (:238-239) and the word "access token" (:273); no file is read |
| azure-verified-modules | SAFE, risk 0 | none | accept |
| cloudflare | SAFE, risk 0 | none | accept |
| codeql | SAFE, risk 0 | none | accept |
| next-cache-components-adoption | CAUTION, risk 21 | 4x RP1 unpinned `npx` (MEDIUM): SKILL.md:21, :30, :75, :108; 2x EA2 "autonomous decision" (MEDIUM): :82, :140 | accept the RP1 hits (documentation commands: `npx @next/codemod@latest`, `npx skills add <repo url>`). EA2 :140 is a false positive (the text says to check in with the user). EA2 :82 is real guidance: it tells the agent to install `next-dev-loop` without asking in non-interactive runs. decided 2026-11-28 (anh Phuc): not allowed; an agent never installs `next-dev-loop` without the human's confirmation, the harness rule (confirm before installs) wins over this sentence |
| next-cache-components-optimizer | SAFE, risk 0 | none from the scanner; `rg`: `agent-browser eval "document.querySelector('nextjs-portal').style.display=..."` at SKILL.md:74, :76 | accept: toggles one DOM overlay in the user's own dev server |
| next-dev-loop | SAFE, risk 7 | 1x RP1 unpinned `npx next upgrade` (MEDIUM): SKILL.md:43; `rg`: `npm i -g agent-browser@latest` at :47 | accept: documentation commands; the global install of an unpinned `agent-browser` at :47 is decided 2026-11-28 (anh Phuc): an agent never runs it without the human's confirmation |
| sarif-parsing | SAFE, risk 0 | none from the scanner; `rg`: `pip install pysarif`, `sarif-tools`, `ijson`, `jsonschema` and `npm install -g ajv-cli` at SKILL.md:76, :77, :373, :389, :393 | accept: documentation of tools, unpinned installs are the user's call |
| sentry-nextjs-sdk | SAFE, risk 7 | 1x RP1 unpinned `npx @sentry/wizard@latest` (MEDIUM): SKILL.md:108 | accept the finding; the pack itself stays `unresolved` in the manifest because the upstream repository has no licence |
| supabase-postgres-best-practices | SAFE, risk 0 | none | accept |

## Limits

- Static only: the three LLM analyzers (`semantic_*`) were disabled, so intent-level problems such as a quietly hostile instruction are covered by reading the `rg` hits, not by the scanner.
- Scanner `is_complete` was reported false for every pack because of those disabled analyzers; every file (1 of 1) was fully inspected.
- `download-all.ps1` and `download-remaining.ps1` were checked by hand and with `rg`: the only network host is `raw.githubusercontent.com` at a pinned 40-hex commit; they write only inside `skills/volt` and a temp folder.
- The old scripts also listed seven Azure packs (`azure-*`, `frontend-ui-dark-ts`) whose source repository returns 404, and three packs now vendored elsewhere (`insecure-defaults`, `differential-review`, `semgrep`); all were dropped from the list, see `droppedFromDownloadList` in `skills/volt.upstream.json`. None of them was ever in the repo, so none was scanned.
- `aspnet-core` and `cloudflare` could not be traced to an upstream commit (source repository 404) and `sentry-nextjs-sdk` has no licence; the scan covers their current content, but they stay unpinned.
