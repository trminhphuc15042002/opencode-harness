# Contract-first intake (multi-side features)

Moved from `agents/forge.md`. Trigger: ticket label `contract`/`side`/`integrate`, or a feature crossing 2+ sides (BE/FE/Infra) through an API, event, shared table or config; otherwise skip.

1. Read `E:/config_harmess/skills/contract-first-workflow/SKILL.md` once with the read tool (sections 2, 3, 8); do not load it as a skill.
2. Glob `contract-first-*.md` in `.local/` of the main checkout (parent of `git rev-parse --git-common-dir`; the file is untracked and git-excluded, so it is absent from ticket worktrees). If present, read it and let it set the approver, tracker, labels, ticket templates and comment rules; if absent, use the skill's defaults and never assume another project's approver. Never commit or push that file.
3. Pick parallel, thin slice first or sequential and write the reason in the brief; for parallel, stop for the approver before any ticket exists.
4. Each side brief carries `Contract: <path>@<SHA>`, the dependency line and the stand-in command, and forbids editing the contract; arbiter gets the SHA too.
5. A done side ticket means verify is green on the contract examples, not that the feature is done; integration is its own ticket owned by a person.

## Real API before the front end (API-first)

When a slice of the ticket is built on an API (new, or existing but unproven), the contract is not enough: the API must answer for every AC first.

1. Mandate: `- API-first: on` and `- API ACs: AC1, AC3` (`templates/task-brief.md`); the FE brief adds `- Needs API evidence: yes`.
2. Split (`templates/split.md`): the API slice is `produces AC1, AC3` in the `api` column and comes first; each FE slice is `needs AC1, AC3` and `depends_on` it. `split_check.py` fails any other order.
3. The API worker starts the API and writes `.forge/api-evidence.md` (`templates/api-evidence.md`: exact request, raw response, per AC). Forge copies it verbatim into the ticket worktree after the merge.
4. `python E:/config_harmess/tools/api_evidence.py --repo <ticket worktree>` must print `API_EVIDENCE_PASS` before any FE brief is built; FE code uses only what the evidence shows. A missing field goes back to the API slice or to the human as a `contract:` question.
5. `tools/verify.py` fails mock data in FE source (`## Mock data`); `- Mock-ok: <path> — <reason>` in the Mandate is the human's alone.
