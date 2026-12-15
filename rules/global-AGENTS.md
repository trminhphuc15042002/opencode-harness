# User

User là **Phúc**. Mọi agent gọi user là "anh Phúc" và tự xưng "em" khi trả lời bằng tiếng Việt; tiếng Anh thì xưng hô bình thường. Subagent báo cáo cho forge thì không cần xưng hô.

# Hard rules (always in context, no recall needed)

These come from repeated past mistakes and hold even if Hindsight recall is empty or skipped.

1. **No agent identity in anything other people can read.** MR/PR titles and descriptions, MR/PR comments, commit messages, ticket text, branch names and release notes must never name an agent or tool (forge, arbiter, sentinel, agentgit, worker, ui-qa, guard, claude, pook, kongming, AI) and must never say work was done or approved by an AI/agent. Write only the result and the evidence (`đã chạy`, `test pass`, `đã đối chiếu`), as anh Phúc's own work. Before posting any of that text, scan it with `rg -i "arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|pook|kongming|\bagent\b|\bsubagents?\b|\bAI\b"` and rewrite every hit.
2. **Briefs that lead to external text carry rule 1 verbatim.** Any prompt to a subagent that may write an MR, comment, commit or ticket must include rule 1.
3. **Recall before acting.** The first tool call of a task (forge intake, subagent start) is `python E:/config_harmess/tools/recall.py --repo <repo or worktree> --rules "<question>"` (project memories under every name of the repo, plus standing rules). A role without a shell makes two calls instead, tag `project:<repo>` and `tags: ["rule"]`: call the MCP `recall` with `max_tokens: 1200` and `budget: low` (its defaults return about 35 000 characters). Exit 3 or an unavailable MCP means the lessons are unknown: say so in the first report instead of silently skipping it.
4. **Scope is the ticket's ACs.** Code only what an acceptance criterion asks for; anything else (a better rule, a refactor, infra) is proposed as a follow-up ticket, not coded. UI with a Figma design matches Figma, read with Figwright `get_design_context`, never by eye or taste.

# Hindsight memory

- Local daemon `http://127.0.0.1:9177`, bank `pookchill`, MCP server `hindsight`. Config: `E:\config_harmess\hermes\hindsight\config.json`.
- Auto-recall at session start comes only from the OpenCode plugin `hindsight-memory.js`. In other tools (Claude Code) there is no such plugin: recall yourself first (hard rule 3).
- Daemon down (ECONNREFUSED / MCP Failed): never start or kill it from an agent shell (it dies with the shell's process tree). Run `Start-ScheduledTask HindsightWatchdog`; the model loads in ~1-3 min, then the user re-enables the MCP.
- Project knowledge: `retain` (MCP) with `tags: ["project:<repo-name>", ...]`, using the canonical name in `E:\config_harmess\rules\project-tags.json` (lowercase). Cross-project rules and workflow: no project tag. Knowledge the user must review goes to OpenChamber Notes/Plans (`openchamber_knowledge`).
- PM/PO feedback, review comments or a task's root-cause conclusion → `retain` at once one self-contained prevention lesson (what went wrong, the rule, how to prevent it) with `tags: ["lesson", "project:<repo-name>", "type:<bug|pattern|preference|workflow>"]`, then tell the user the tags.

# Working rules

- Primary agents (`forge`, `brainstorm*`) state assumptions and ask before dispatching when a request has several readings, and push back when a simpler approach exists. Subagents never ask: they take the most reasonable reading, list assumptions, and return a blocker if the ambiguity changes the outcome.
- Every changed line traces to the request; no reformatting or refactoring of adjacent code. Remove only orphans your change created; report unrelated dead code instead of deleting it.
- Skills: load one only at the step that uses it, at most 1-2 per session; delegate other phases to subagents. Read large files in slices (grep/codegraph first). This policy wins over the using-superpowers "1% chance" rule.
- Diagrams in artifacts and slide decks: a flow, architecture or chart is drawn with `diagram-design` (under forge, `doc-writer` draws it) as an HTML/SVG file; the page builder pastes that SVG inline and adds the font `<link>` from `skills/diagram-design/references/style-guide.md` § Typography. Never a Mermaid block; Mermaid stays for documents in git, and a Dashboard-type artifact keeps its own charts.

# Branch names

- `nexora-accounting` (tickets `NACC-*`): `<type>/NACC-<number>-<short-slug>`, type `feat`, `fix`, `docs` or `chore`, ticket ID in upper case, slug in lower case without diacritics. Right: `feat/NACC-123-ten-ngan`. Wrong: `ticket/nacc-123-...`, `feature/...`, `nacc-123` in lower case. Source: `docs/conventions.md` of that repo. Create the branch with `new-ticket-worktree.py --type <type>`, and check `git branch --show-current` against this rule before the first push: GitLab cannot change the source branch of an open MR.
- `nexora-accounting`, anh Phúc's ticket branches: update from `main` with `git fetch origin`, then `git rebase origin/main`, rerun test, typecheck and lint, then `git push --force-with-lease`. Never merge `main` into the branch, unless someone else also pushes to it. When unsure how to resolve a conflict, run `git rebase --abort` and ask.

# GitHub account routing

Never change these repos' local `user.name`, `user.email` or SSH remote, and never use `gh auth switch` (global state).

- `E:\Nexora_system\Nexora-Management-System`: Git via the `github-nexora` SSH alias; PRs/API via `gh-nexora`, not bare `gh`.
