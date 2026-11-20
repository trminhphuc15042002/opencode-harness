# Contract-first intake (multi-side features)

Moved from `agents/forge.md`. Trigger: ticket label `contract`/`side`/`integrate`, or a feature crossing 2+ sides (BE/FE/Infra) through an API, event, shared table or config; otherwise skip.

1. Read `E:/config_harmess/skills/contract-first-workflow/SKILL.md` once with the read tool (sections 2, 3, 8); do not load it as a skill.
2. Glob `contract-first-*.md` in `.local/` of the main checkout (parent of `git rev-parse --git-common-dir`; the file is untracked and git-excluded, so it is absent from ticket worktrees). If present, read it and let it set the approver, tracker, labels, ticket templates and comment rules; if absent, use the skill's defaults and never assume another project's approver. Never commit or push that file.
3. Pick parallel, thin slice first or sequential and write the reason in the brief; for parallel, stop for the approver before any ticket exists.
4. Each side brief carries `Contract: <path>@<SHA>`, the dependency line and the stand-in command, and forbids editing the contract; arbiter gets the SHA too.
5. A done side ticket means verify is green on the contract examples, not that the feature is done; integration is its own ticket owned by a person.
