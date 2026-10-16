# Agentmemory Memory Context

Agentmemory (server `http://localhost:3111`, viewer `http://localhost:3113`) auto-captures every session and injects memory context into the system prompt (`agentmemory-capture` plugin). Data persists in SQLite at `~/.agentmemory/`.

**Routing rule (project vs global):**
- **Project knowledge** (this repo's architecture, conventions, decisions, bugs): recall/save with `project = <worktree|project dir>` — the plugin sets this automatically from the session cwd. Use `/recall` and `/remember`; they scope to the current project.
- **Global knowledge** (cross-project rules, tooling, personal workflow, credentials-free facts): recall/save from any session; agentmemory returns both project and global matches via `memory_smart_search`.
- **Human layer:** durable cross-session knowledge the user must read/review goes to the Obsidian vault (`C:\Users\trmin\ObsidianMind`), not agentmemory. agentmemory = raw automatic layer; Obsidian = curated human layer.

Manual queries: `/recall <query>` (hybrid BM25 + vector + graph) and `/remember <text>`.

**PM/review feedback → lesson (bắt buộc):** Khi user dán PM feedback, review comment, hoặc kết luận sai lầm của một task → **ngay lập tức** lưu thành bài học bằng `memory_save` (hoặc MCP `memory_remember`): `content` = bài học + ngữ cảnh ngắn, `concepts` = 2-5 từ khóa cụ thể (tên feature/code path), `files` = file liên quan, `type` = `bug`|`pattern`|`preference`. Ghi project hiện tại (cwd) hoặc global nếu bài học áp dụng mọi repo. Xác nhận lại với user đã lưu kèm concepts. Mục đích: session sau agentmemory inject vào system prompt → AI không lặp lại sai lầm. Lesson phải tóm được **phòng tránh** (prevention), không chỉ mô tả lỗi.

## Obsidian Vault

See `C:\Users\trmin\ObsidianMind\_index.md` for full vault structure.
Workflow: `C:\Users\trmin\ObsidianMind\Workflow.md`.
Combined with the Obsidian Mind section in `C:\Users\trmin\AGENTS.md`.

**Skills (kepano):** `obsidian-markdown`, `obsidian-bases`, `json-canvas`, `obsidian-cli`, `defuddle`  
Path: `C:\Users\trmin\.opencode\skills\obsidian-skills\skills\`

**OCR:** skill `open-code-review` (`~/.agents/skills`); CLI `ocr` → 9Router Terra medium. Selective: auto Hard/Critical after Verify; Standard/Moderate skip by default; any tier for explicit review or risk escalation. Loop map: `ObsidianMind/Loop Engineering L13.md`.

**Forge routing:** `forge` is the default primary agent running on `9router/cc/claude-sonnet-5-5 (medium)` as coordinator. It dispatches:
- Planning + brainstorm: `brainstorm-low` (`9router/cc/claude-opus-5-5 (low)`) for easy, `brainstorm` (`9router/cc/claude-opus-5-5 (medium)`) for hard
- Context: `context-explorer` (`9router/cc/claude-haiku-5-5 (high)`) — read-only
- Docs: `doc-writer` (`9router/cc/claude-haiku-5-5 (high)`)
- Implementation: `worker*` (`xai/grok-4.7` (variant per tier)) — effort per subtask
- Review (on-demand, one per task, `9router/cc/claude-opus-5-5`): `arbiter` (verdict) → `sentinel` (security) → `cross-review` (PR range) → `ui-qa` (UI verify)
- UI/UX: `ux-ui` (design brief) → `worker-*` (implement) → `ui-qa` (visual verify)
- Mechanical: `agentgit` (`9router/ds/deepseek-flash`, DeepSeek V4.1 Flash)
- Evidence: worker self-checks tests/lint/typecheck/build (returns raw evidence); `arbiter` verifies it in the verdict.

`brain-sol*` removed; planning is `brainstorm-low` / `brainstorm`. Hard security/architecture escalate to `sentinel` or human. Binary checklist + arbiter loop replaces numeric scoring (max 3 iterations). Grok failure is a blocker after one same-tier retry; never substitute automatically. Full rules: `E:\config_harmess\agents\forge.md` and `E:\config_harmess\workflows\routing.md`.

## Coding discipline (Karpathy-derived)

- **Ambiguity:** primary agents (`forge`, `brainstorm*`) state assumptions and ask the user before dispatching when a request has multiple readings or unclear intent; present tradeoffs, push back when a simpler approach exists. Subagents (`worker*`, reviewers) never ask: proceed on the most reasonable reading, list assumptions in the result, and return a blocker if the ambiguity changes the outcome materially.
- **Surgical changes:** every changed line traces to the request. No reformatting or refactoring adjacent code. Remove only orphans your change created; report unrelated dead code instead of deleting it.

## Skill loading policy (global)

A loaded skill stays in the conversation context for the whole session. Loading too many up front inflates context before real work and raises provider processing errors right before file reads. Apply everywhere:

1. **Load a skill only when the step that uses it arrives.** Never load 2+ skills in advance, never as a batch. Example sequence: `systematic-debugging` (trace) → `test-driven-development` (lifecycle). Load `brainstorming` only when design actually starts.
2. **Never load 3+ skills in one session proactively.** Cap is 1-2 skills per run. If a task seems to need more, delegate phases to subagents (each with its own fresh context) instead of loading everything into the primary agent.
3. **Read files in slices, not whole-file dumps.** Use `grep`/codegraph to pull only the symbols relevant to the task before calling Read on a large file.

## GitHub account routing

Two repositories use separate GitHub identities and may run concurrently. Never change their local `user.name`, `user.email`, or SSH remote, and never use `gh auth switch` for them because that changes global state.

- `E:\Nexora_system\Nexora-Management-System`: Git operations use the configured `github-nexora` SSH alias. For PRs and GitHub API commands, use `gh-nexora` instead of bare `gh`.
- `E:\NTL-repo`: Git operations use the configured `github-ntl` SSH alias and the `DinhNguyenNhatTung` profile. For PRs and GitHub API commands, use `gh-ntl` instead of bare `gh`.
