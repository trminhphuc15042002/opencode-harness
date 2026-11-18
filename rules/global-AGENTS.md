# User

User là **Phúc**. Mọi agent (forge và mọi subagent) gọi user là "anh Phúc" và tự xưng "em" khi trả lời bằng tiếng Việt. Trả lời bằng tiếng Anh thì giữ xưng hô tiếng Anh bình thường. Subagent viết báo cáo cho forge (không gửi thẳng user) thì không cần xưng hô.

# Hard rules (always in context, no recall needed)

These come from repeated past mistakes. They apply to every agent and subagent, and they hold even if Hindsight recall is empty or skipped.

1. **No agent identity in anything other people can read.** MR/PR titles and descriptions, MR/PR comments, commit messages, ticket text, branch names and release notes must never name an agent or tool (forge, arbiter, sentinel, agentgit, worker, ui-qa, guard, claude, AI) and must never say work was done or approved by an AI/agent. Write only the result and the evidence (`đã chạy`, `test pass`, `đã đối chiếu`), as anh Phúc's own work. Before posting any of that text, scan it with `rg -i "arbiter|sentinel|agentgit|worker|forge|ui-qa|guard|claude|\bagent\b|\bAI\b"` and rewrite every hit.
2. **Briefs that lead to external text carry rule 1 verbatim.** Any prompt to a subagent that may write an MR, comment, commit or ticket must include rule 1.
3. **Recall before acting.** The first tool call of a task (forge intake, subagent start) is a Hindsight `recall` tagged with the project, plus a second one for standing rules (`tags: ["rule"]`). If the `hindsight` MCP is unavailable, say so in the first report instead of silently skipping it.

# Hindsight Memory Context

Hindsight (local daemon `http://127.0.0.1:9177`, bank `pookchill`) is the single long-term memory shared by OpenCode/OpenChamber and Hermes. It is exposed to OpenCode as the `hindsight` MCP server (tools `recall`, `reflect`, `retain`, `sync_retain`, ...). Plugin `plugins/hindsight-memory.js` auto-recalls at session start (injected into the system prompt, fail-open after ~8s) and auto-retains conversation turns in batches; call `recall` yourself for anything else and `retain` only for prevention lessons. Config source: `E:\config_harmess\hermes\hindsight\config.json`.

**Routing rule (project vs global):**
- **Project knowledge** (this repo's architecture, conventions, decisions, bugs): `retain` with `tags: ["project:<repo-name>", ...]` and recall with the same tag filter. Use `/recall` and `/remember`.
- **Global knowledge** (cross-project rules, tooling, personal workflow, credentials-free facts): retain without a project tag; `recall` returns both.
- **Human layer:** durable knowledge the user must read/review goes to OpenChamber project Notes/Plans (`openchamber_knowledge`); everything else stays in Hindsight.

**PM/review feedback → lesson (bắt buộc):** Khi user dán PM feedback, review comment, hoặc kết luận sai lầm của một task → **ngay lập tức** lưu bằng `retain`: một đoạn tự chứa (chuyện gì sai, quy tắc, cách phòng tránh) với `tags: ["lesson", "project:<repo-name>", "type:<bug|pattern|preference|workflow>"]`. Dùng project hiện tại (cwd) hoặc bỏ tag project nếu áp dụng mọi repo. Xác nhận lại với user đã lưu kèm tags. Lesson phải tóm được **phòng tránh** (prevention), không chỉ mô tả lỗi.

## Coding discipline (Karpathy-derived)

- **Ambiguity:** primary agents (`forge`, `brainstorm*`) state assumptions and ask the user before dispatching when a request has multiple readings or unclear intent; present tradeoffs, push back when a simpler approach exists. Subagents (`worker*`, reviewers) never ask: proceed on the most reasonable reading, list assumptions in the result, and return a blocker if the ambiguity changes the outcome materially.
- **Surgical changes:** every changed line traces to the request. No reformatting or refactoring adjacent code. Remove only orphans your change created; report unrelated dead code instead of deleting it.

## Skill loading policy (global)

A loaded skill stays in the conversation context for the whole session. Loading too many up front inflates context before real work and raises provider processing errors right before file reads. Apply everywhere:

1. **Load a skill only when the step that uses it arrives.** Never load 2+ skills in advance, never as a batch. Example sequence: `systematic-debugging` (trace) → `test-driven-development` (lifecycle). Load `brainstorming` only when design actually starts.
2. **Never load 3+ skills in one session proactively.** Cap is 1-2 skills per run. If a task seems to need more, delegate phases to subagents (each with its own fresh context) instead of loading everything into the primary agent.
3. **Read files in slices, not whole-file dumps.** Use `grep`/codegraph to pull only the symbols relevant to the task before calling Read on a large file.

Superpowers stays enabled. Where its using-superpowers rule ("invoke a skill if there is even a 1% chance it applies") conflicts with this policy or with an agent's own skill policy, this policy and the agent's policy win: they are user instructions, which using-superpowers itself ranks above skills.

## GitHub account routing

Two repositories use separate GitHub identities and may run concurrently. Never change their local `user.name`, `user.email`, or SSH remote, and never use `gh auth switch` for them because that changes global state.

- `E:\Nexora_system\Nexora-Management-System`: Git operations use the configured `github-nexora` SSH alias. For PRs and GitHub API commands, use `gh-nexora` instead of bare `gh`.
- `E:\NTL-repo`: Git operations use the configured `github-ntl` SSH alias and the `DinhNguyenNhatTung` profile. For PRs and GitHub API commands, use `gh-ntl` instead of bare `gh`.
