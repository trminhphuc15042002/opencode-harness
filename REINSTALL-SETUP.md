# Tài liệu Tái Lập Máy — OpenCode / OpenChamber / Forge Harness

> **Mục đích:** tài liệu này ghi lại TOÀN BỘ setup config của máy (opencode, openchamber,
> `E:\config_harmess`, `C:\Users\trmin\.config\opencode`, memory, skills, rules, testing…)
> để sau khi cài lại máy có thể dựng lại y hệt.
>
> **Nguồn khảo sát:** 2026-08-26, dựa trên live config đang chạy.
> **Canonical repo tài liệu:** `E:\config_harmess` (git repo **chưa có remote** — phải backup thủ công hoặc thêm remote).

---

## Mục lục

1. [Bản đồ tổng quan các khu vực config](#1-bản-đồ-tổng-quan-các-khu-vực-config)
2. [Kiến trúc tổng thể](#2-kiến-trúc-tổng-thể)
3. [Providers & Models](#3-providers--models)
4. [Agents & Subagents](#4-agents--subagents)
5. [Workflow chính (flow chạy task)](#5-workflow-chính)
6. [Rules & Ràng buộc](#6-rules--ràng-buộc)
7. [Skills & Repo cài skills](#7-skills--repo-cài-skills)
8. [Plugins](#8-plugins)
9. [MCP](#9-mcp)
10. [OpenChamber](#10-openchamber)
11. [Memory: Agentmemory + OpenChamber](#11-memory-agentmemory--openchamber)
12. [Testing — Test theo tầng](#12-testing--test-theo-tầng)
13. [GitHub account routing](#13-github-account-routing)
14. [Quy trình tái lập máy (từng bước)](#14-quy-trình-tái-lập-máy)
15. [Cookbook lệnh kiểm tra](#15-cookbook-lệnh-kiểm-tra)
16. [Troubleshooting](#16-troubleshooting)

---

## 1. Bản đồ tổng quan các khu vực config

```mermaid
graph TD
    subgraph LAYER1["LIVE CONFIG (đang chạy)"]
        OC[".config/opencode — OpenCode global config"]
        OCP[".opencode — skills junction + ~60 specialist agents"]
        OCB[".local/share/opencode — runtime, auth.json"]
        CHA[".config/openchamber — OpenChamber"]
        AM[".agentmemory — SQLite memory"]
        CLAUD[".claude — Claude Code config"]
        AGSK[".agents/skills — codebase-memory, diagram-design, ppt-master"]
    end
    subgraph LAYER2["SOURCE OF TRUTH / DOCS"]
        HARNESS["E:\config_harmess — Forge Harness repo"]
    end
    subgraph LAYER3["RUNTIME SERVICES"]
        AMS["agentmemory server :3111 / viewer :3113"]
        R9["9router proxy :20128 (deepseek/gemini/cx fallback)"]
        OCB2["OpenChamber desktop :57123"]
    end
    OC --> HARNESS
    OCP --> HARNESS
    CHA --> HARNESS
    AM --> AMS
```

### Bảng vị trí đầy đủ

| Khu vực | Vai trò | Backup | Push Git |
|---|---|---|---|
| `C:\Users\trmin\.config\opencode\` | Config opencode chính: `opencode.json`, `agent/*.md` (17), `commands/*.md` (11), `plugins/` (5), `skills/`, `AGENTS.md`, `package.json` | ✅ | ❌ (không phải git repo; `AGENTS.md` mirror tại `rules/global-AGENTS.md`) |
| `C:\Users\trmin\.opencode\` | `skills/` (junction tới `E:\config_harmess\skills`), `agents/` (~60 specialist), `node_modules` | ✅ | ✅ |
| `C:\Users\trmin\.local\share\opencode\` | Runtime: `auth.json` (OAuth/API key), db, log | ⚠️ **chỉ `auth.json`** | ❌ |
| `E:\config_harmess\` | Harness chuẩn: agents, workflows, rules, skills, templates, tools, memory, mcp | ✅ | ✅ (repo này) |
| `C:\Users\trmin\.config\openchamber\` | OpenChamber: `settings.json`, `projects/`, `agent-tool/`, `sessions-directories.json` | ✅ | ❌ |
| `C:\Users\trmin\.agentmemory\` | SQLite memory (server :3111, viewer :3113) | ⚠️ data | ❌ |
| `E:\backups\retired-2026-10-17\` | Lưu trữ đồ đã gỡ: vault `ObsidianMind` (git local, không remote), zip `obsidian-skills`, `open-code-review`, `.opencodereview`, `open-design-projects` | ⚠️ | ❌ |
| `C:\Users\trmin\.claude\` | Claude Code (marketplaces, mcp) | ⚠️ | một phần |
| `C:\Users\trmin\.agents\skills\` | `codebase-memory`, `diagram-design`, `ppt-master` (junction → `E:\tools\ppt-master\skills\ppt-master`) | ✅ | ✅ |
| `E:\tools\ppt-master\` | Git clone `hugohe3/ppt-master` (~13k file, nguồn của skill `ppt-master`) | n/a | ❌ (upstream) |
| `E:\opendesign\...\9router\` + `npm i -g 9router` | Local OpenAI-compatible proxy `127.0.0.1:20128` | n/a | ❌ |
| `C:\Users\trmin\E:\worktrees\<repo>\<TICKET>-<slug>` | Ticket worktree bền | n/a | n/a |

---

## 2. Kiến trúc tổng thể

### Nguyên tắc (5 trụ cột)
1. **No repeated explanation** — durable context nằm ở ticket, docs, handoff.
2. **Decision-first** — viết spec/decision trước khi code.
3. **Evidence over assertion** — tests/typecheck/lint/build là truth.
4. **Boring is beautiful** — tối thiểu dependency/layer/abstraction.
5. **Ticket-first isolation** — mỗi task = 1 ticket + 1 git worktree bền (`E:\worktrees\...`).

### Source-of-truth boundary

| Nơi | Sở hữu |
|---|---|
| Huly/Jira | Requirement, owner, status |
| Product repo | Code, ADR, project `AGENTS.md`, evidence |
| `E:\config_harmess` | Reusable rules/workflows/templates (không chứa product code) |
| OpenChamber Notes/Plans | Durable cross-project knowledge (human layer) |
| Hermes/opencode state | OAuth, sessions, runtime config |

### Kiến trúc dispatch (Forge → subagents)

```mermaid
flowchart LR
    U[User] --> F{Forge - coordinator<br/>claude-sonnet-5-5 medium}
    F -->|context| CE[context-explorer<br/>claude-haiku-5-5 high]
    F -->|plan| BS[brainstorm-low / brainstorm<br/>claude-opus-5-5 low/medium]
    F -->|docs| DW[doc-writer<br/>claude-haiku-5-5 high]
    F -->|implement| WK[worker*<br/>claude-sonnet-5-5 low/medium/high/xhigh]
    F -->|design brief| UX[ux-ui<br/>claude-opus-5-5 medium]
    F -->|mechanical| AG[agentgit<br/>claude-haiku-5-5 low]
    F -->|verdict| AR[arbiter<br/>claude-opus-5-5 medium]
    F -->|security| SN[sentinel<br/>claude-opus-5-5 medium]
    F -->|PR range| CR[cross-review<br/>claude-opus-5-5]
    F -->|UI verify| UQ[ui-qa<br/>claude-opus-5-5 low]
```

---

## 3. Providers & Models

Nguồn: `C:\Users\trmin\.config\opencode\opencode.json`.

| Provider | Model | Cách dùng |
|---|---|---|
| `claude-code` | `claude-sonnet-5-5` (`variant: medium`) | forge (lead trong OpenChamber), model mặc định |
| `claude-code` | `claude-sonnet-5-5` (`variant: low`/`medium`/`high`/`xhigh`) | worker / worker-low / worker-medium / worker-high |
| `claude-code` | `claude-opus-5-5[1m]` (`low`/`medium`/mặc định) | brainstorm-low, brainstorm, arbiter, sentinel, ux-ui, cross-review, ui-qa |
| `claude-code` | `claude-haiku-5-5` (`high`/`low`) | context-explorer, doc-writer (high); agentgit (low) |

> `claude-code` = provider của plugin `@openchamber/opencode-claude`, chạy qua Claude CLI đã login (`claude`). Effort đặt bằng `variant:` trong frontmatter agent (low/medium/high/xhigh/max). Opus 5.5 chỉ có bản `[1m]`.
> Provider `9router` đã gỡ khỏi `opencode.json` (2026-10-20); không agent nào còn dùng 9router.


---

## 4. Agents & Subagents

**Một nguồn duy nhất cho agent (2026-10-16):** `C:\Users\trmin\.config\opencode\agent` là **directory junction** trỏ tới `E:\config_harmess\agents`. Mỗi agent là một file `.md` có frontmatter (`model`/`variant`/`mode`/`permission`) + toàn bộ contract. Sửa ở `E:\config_harmess\agents\` là có hiệu lực (restart OpenCode). Không còn `sync-agents.ps1`, không còn dòng "Canonical contract". Khi cài lại máy: `New-Item -ItemType Junction -Path "$env:USERPROFILE\.config\opencode\agent" -Target "E:\config_harmess\agents"`.

### Bảng roster (2026-10-16)

| Agent | Mode | Model | Vai trò |
|---|---|---|---|
| `forge` | primary | `claude-code/claude-sonnet-5-5` + `variant: medium` | Coordinator: intake, dispatch, binary checklist + arbiter loop |
| `matt` | primary | `openai/gpt-5.6-sol` (chưa đổi, tạm bỏ qua) | Workflow matt-pocock |
| `brainstorm-low` | subagent (ro) | `claude-code/claude-opus-5-5[1m]` + `variant: low` | Planning task dễ |
| `brainstorm` | subagent (ro) | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Planning task vừa-khó, mơ hồ |
| `context-explorer` | subagent (ro) | `claude-code/claude-haiku-5-5` + `variant: high` | Quick lookup (paths only) + deep context |
| `doc-writer` | subagent | `claude-code/claude-haiku-5-5` + `variant: high` | Specs, ADRs, docs |
| `worker` | subagent | `claude-code/claude-sonnet-5-5` + `variant: low` | Trivial |
| `worker-low` | subagent | `claude-code/claude-sonnet-5-5` + `variant: medium` | Standard |
| `worker-medium` | subagent | `claude-code/claude-sonnet-5-5` + `variant: high` | Moderate |
| `worker-high` | subagent | `claude-code/claude-sonnet-5-5` + `variant: xhigh` | Hard/Critical |
| `arbiter` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Independent verdict + verify evidence (độc lập bằng quy trình, xem `agents/arbiter.md`) |
| `sentinel` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Security review khi có risk trigger |
| `cross-review` | subagent | `claude-code/claude-opus-5-5[1m]` (effort mặc định) | Review PR/MR range pinned |
| `ux-ui` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Design brief |
| `ui-qa` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: low` | UI evidence qua `openchamber_web` |
| `agentgit` | subagent | `claude-code/claude-haiku-5-5` + `variant: low` | Mechanical Git/docs/PR/worktree |

> Đã xoá (2026-10-16): `testbench`, `reviewer` (arbiter + worker self-check thay thế), `explorer` (trùng `context-explorer`). `luna-ops` đổi tên thành `agentgit`.

> Ngoài ra còn ~60 specialist agents trong `~/.opencode/agents/` (design-*, engineering-*, security-*, testing-*).

### Quy tắc routing (tóm tắt)
- **Sol/Forge** cho ambiguity/architecture/risk/acceptance.
- **Grok worker** cho implementation sau plan/gate; effort theo coupling/debug/test burden — **không** map máy móc theo planner effort.
- **Luna Ops** cho low-risk markdown/Git prep.
- **No fallback worker** — Grok fail là blocker sau 1 retry cùng tier, **không** thay model khác tự động.
- **maker ≠ evaluator** — worker không bao giờ là completion authority.
- **Binary checklist + arbiter loop** thay numeric scoring; max 3 iterations.

---

## 5. Workflow chính

### 5.1 Ticket → Worktree → Delivery

```mermaid
flowchart TD
    A[Named ticket + acceptance] --> B[Clean base verify]
    B --> C[Branch: ticket/TICKET-slug]
    C --> D[Persistent worktree E:\worktrees]
    D --> E[brainstorm plan + explicit scope]
    E --> G{Human gate}
    G -->|approved| M[worker: minimal impl + self-check evidence]
    M --> R[arbiter verdict + sentinel if risk]
    R --> H{Human merge/deploy decision}
    H --> L[Lesson candidate if correction]
    L --> O[Optional OpenChamber Note]
```

Tạo worktree: `python E:/config_harmess/tools/new-ticket-worktree.py --repo <path> --ticket APP-123 --title "..."` (có `--dry-run`).

### 5.2 Binary checklist + arbiter loop
1. Checklist pass/fail từ approved brief.
2. Worker implement + tự chạy verification theo **verification ladder** → trả raw evidence.
3. All pass → arbiter verdict độc lập (cũng verify evidence thật + phủ acceptance).
4. Fail → feedback worker, **max 3 iterations**.
5. 3 lần fail → blocker có evidence.
6. Arbiter trả `approve | request changes | blocked`.

### 5.3 Review loop

```mermaid
flowchart LR
    W[worker diff + evidence] --> A{arbiter}
    A -->|approve| HG[Human gate]
    A -->|request changes| W
    A -->|blocked| BL[Block + reason]
    S[risk trigger] --> SN[sentinel security review]
    CR[cross-review: pin base/head SHA, read-only, verify runtime preflight]
```

Verdict set: `pass/approve`, `findings/request changes`, `blocked`, `stale`.

### 5.4 UI/UX evidence gate
1. Điền `templates/ui-evidence-matrix.md` trước khi code UI (reference approved, route/state, viewport, visual/interaction criteria).
2. `ux-ui` → design brief → `worker-*` implement.
3. `ui-qa` verify qua OpenChamber browser panel (`openchamber_web`): headed, live session, `browser.capture`/`browser.resize`.
4. Không reference approved → verdict `proposal`/`blocked`; **không bịa "khớp design"**.
5. `ui-qa` không nhập credential, không chạm payment/2FA/production.

### 5.5 Learning (PR/review feedback → bài học)
- Raw review = untrusted input → validate với code/spec/test → fix → deterministic verify + verdict độc lập → sanitized Learning Card → **named human approval** → accepted lesson → optional OpenChamber Note.
- Prevention hierarchy: regression test/CI gate > rule/config > reusable skill > accepted lesson.
- Tooling: `tools/capture-review-feedback.py`, `tools/promote-review-lesson.py`, `tools/retrieve-review-lessons.py` (global promotion cần `--human-approved`; destination `obsidian` đã gỡ khỏi tool 2026-10-17).

### 5.6 Context continuity
- Context dài cùng task: `/compact` (native).
- Pause/reset/transfer: viết handoff sanitized (`templates/session-handoff.md`) → verify CWD/branch/HEAD → session mới.
- Handoff **không** được chứa secret/PII/raw transcript.

---

## 6. Rules & Ràng buộc

Canonical: `E:\config_harmess\rules\` (core.md, security.md, working-principles.md) + `C:\Users\trmin\.config\opencode\AGENTS.md`.

### Core (non-negotiable)
- **Ready:** trước khi implement phải ghi goal, acceptance, contracts/edge cases, verification commands, stop conditions, risk, repo, branch, worktree.
- **Done:** modified paths accounted, deterministic evidence recorded, independent verdict required, blockers named, human approval cho sensitive merge/deploy.
- **Defaults:** smallest reversible change; không thêm dependency/layer/abstraction không có lý do; không mutate base checkout / auto-merge / auto-đổi ticket.

### Security
- **Không bao giờ** token/password/private key/connection string/OAuth trong Markdown, Git, brief, prompt, handoff.
- Credential từng dán chat = exposed → rotate.
- MCP chỉ nhận least-privilege env.
- **Sentinel bắt buộc** khi chạm: auth/authorization, payments, PII, migration, untrusted input, command execution, public API, infra, low-rollback/high-impact.
- Third-party skill/MCP: pin source+license, scan, review network/subprocess/env, cài tối thiểu.

### Skill loading policy (global, trong AGENTS.md)
1. Load skill **chỉ khi bước cần nó tới** — không load 2+ skills trước, không batch.
2. **Tối đa 1-2 skills mỗi session**; cần nhiều hơn → delegate cho subagent (fresh context).
3. Đọc file theo slices/grep, không dump cả file lớn.

### Concurrency
- Dispatch subagents **sequential** mặc định; tối đa **3 subagent song song**; không bao giờ quá (giảm provider error rate).

---

## 7. Skills & Repo cài skills

### Các thư mục skills opencode quét (để discover qua skill tool)
1. `~/.opencode/skills/` — 14 skills: `apple-design`, `banner-design`, `brand`, `design`, `design-system`, `emil-design-eng`, `harness`, `huly`, `impeccable`, `pick-ui-library`, `slides`, `ui-styling`, `ui-ux-pro-max`
2. `~/.config/opencode/skills/` — `volt/` (aspnet-core, cloudflare, codeql, semgrep, sentry-nextjs-sdk, supabase-postgres…), `ponytail/`, `codebase-memory`
3. `~/.claude/skills/` — synced skills (`pptx`, …)
4. `~/.agents/skills/` — `codebase-memory`, `diagram-design`, `ppt-master` (junction)
5. `.opencode/skills/` (per-project)

### Canonical source: `E:\config_harmess\skills\` (22 dirs)
`apple-design`, `arbiter-review`, `boring-guardrail`, `context-handoff`, `cross-pr-review`, `emil-design-eng`, `forge-fullstack`, `huly`, `humanizer`, `impeccable`, `luna-ops`, `matt-pocock`, `memory-governance`, `pick-ui-library`, `pr-review-learning`, `sentinel-risk`, `superpowers-adapter`, `testbench-evidence` (retired), `ticket-worktree`, `ui-qa-browser-use`, `worker-dispatch`, `writing-skills`.

> **QUAN TRỌNG:** opencode **không đọc `skills.paths` trong config**. Nó chỉ quét các thư mục cố định ở trên.
> Skill trong `E:\config_harmess\skills` muốn discover được thì phải tạo **directory junction**:
> `C:\Users\trmin\.opencode\skills\<name>` → `E:\config_harmess\skills\<name>` (single source of truth, không copy/drift).

### Cách dựng junction (khi cài lại máy)
```powershell
# Ví dụ cho huly, impeccable, apple-design, emil-design-eng, pick-ui-library, ui-ux-pro-max...
New-Item -ItemType Junction -Path "$env:USERPROFILE\.opencode\skills\huly" -Target "E:\config_harmess\skills\huly"
```

---

## 8. Plugins

Nguồn: `~/.config/opencode/plugins/` (5 file) + `package.json` deps.

| Plugin | File | Chức năng |
|---|---|---|
| Agentmemory capture | `agentmemory-capture.ts` | Auto-capture mọi session → agentmemory server; inject memory context + instructions vào system prompt; `/recall` `/remember` |
| AgentPet | `agentpet.js` (+ `plugin/agentpet.js`) | Pet/tracking (routing trigger) |
| Checkpoint | `checkpoint.mjs` | Shadow checkpoint trước file-write/patch/terminal |
| Claude-Mem | `claude-mem.js` | Memo/continuity (337KB, legacy) |
| GK Hooks | `gk-hooks.js` | Hooks (gate) |

`package.json` deps: `@opencode-ai/plugin` 1.14.x, `@warp-dot-dev/opencode-warp`, `superpowers` (github:obra/superpowers).

**Agentmemory plugin chi tiết:**
- Server: `http://localhost:3111`, viewer `http://localhost:3113`, SQLite tại `~/.agentmemory/`.
- Tool surface: `memory_save`, `memory_recall`, `memory_smart_search`, `memory_sessions`, `memory_file_history`, `memory_lesson_save/recall`, `memory_governance_delete`, `memory_patterns`, `memory_consolidate`.
- Routing: project knowledge scoped theo session cwd; global cho cross-project facts.
- **PM/review feedback → lưu lesson ngay** bằng `memory_save`: content = bài học + context, concepts = 2-5 từ khóa, files, type = bug|pattern|preference; lesson phải tóm được **phòng tránh**.

---

## 9. MCP

| Server | State | Dùng |
|---|---|---|
| CodeGraph | local code intelligence | Symbol/call graph, impact/affected-test discovery (`codegraph init` sau owner approve) |
| Huly | qua skill `huly` (local, runtime secrets, xác nhận trước ghi) | Ticket/project Huly |
| Jira | **DEFERRED** | — |
| Browser Use MCP / CDP | **RETIRED** (2026-08-18) | thay bằng `openchamber_web` |

Policy: MCP = capability infra, không phải install-all catalog. Mỗi server cần manifest, source reviewed, least privilege, `mcp test` sau cài. Disable sampling cho untrusted server.

---

## 10. OpenChamber

Config: `C:\Users\trmin\.config\openchamber\`.
- `settings.json` — theme `flexoki-{light,dark}`, desktop port `57123`, notifications bật (completion/error/question/subtask), projects list.
- `agent-tool/openchamber-plugin.js` — expose 2 tools cho agent:
  - **`openchamber`** — actions: `projects.list`, `models.list`, `session.*` (create/send/fork/status/messages), `schedule.*` (list/create/run/delete/toggle). Session dispatch trả về ngay; dùng `wait` + `session.messages` để đợi kết quả. Vận hành qua `OPENCHAMBER_AGENT_TOOL_URL` + `OPENCHAMBER_AGENT_TOOL_TOKEN`.
  - **`openchamber_web`** — browser panel in-app (headed, live session đã login): `browser.open/snapshot/click/type/scroll/back/forward/inspect/capture/resize` (viewport mobile/tablet/desktop/fill). Dùng cho `ui-qa` verify.
- `projects/` — 8 projects: `trmin` (C:\Users\trmin), `Nexora-Management-System`, `agentpet`, `html_loginFB`, `zed_dev`, `block-layout-group_1`, `NTL-repo`, `cellphones`.
- `sessions-directories.json`, `discovered-apps.json`, `jwt-secret`, `ui-passkeys.json` (runtime).
- **Scheduled tasks:** hiện tại **không có** (schedule.list = 0).
- Recent models trong OpenChamber: `deepseek/deepseek-v4-flash`, `openai/gpt-5.6-sol`, `9router/cx/gpt-5.6-sol`, `xai/grok-4.6-high`, `openai/gpt-5.6-sol (medium)`.

---

## 11. Memory: Agentmemory + OpenChamber

```mermaid
flowchart LR
    S[Session] --> P[agentmemory-capture plugin]
    P --> AM[Agentmemory SQLite + server :3111]
    AM -->|inject context| SP[System prompt session sau]
    F[PM/review feedback] --> L[memory_save lesson]
    OK[Accepted knowledge] --> O[OpenChamber Notes/Plans - human layer]
```

- **Agentmemory** = raw automatic layer (mọi session, injection tự động).
- **OpenChamber Notes/Plans** = human layer — kiến thức user cần đọc/duyệt.
- **Obsidian + OCR (gỡ ngày 2026-10-17):** vault chuyển sang `E:\backups\retired-2026-10-17\ObsidianMind`; skill kepano, `open-code-review` và config `.opencodereview` lưu dạng zip cùng thư mục; CLI `@alibaba-group/open-code-review` đã `npm uninstall -g`. Review dùng `arbiter`/`sentinel`/`cross-review`.

---

## 12. Testing — Test theo tầng

Nguồn: `E:\config_harmess\testing\README.md`. **TestBench retired** — worker tự self-check, arbiter verify.

### Verification ladder (short-circuit, không phải pipeline)

| Rung | Trigger | Stop condition |
|---|---|---|
| 1. Lint / typecheck | Luôn (rẻ nhất) | Block lỗi rẻ trước; không lint-sạch thì không chạy test |
| 2. Diff-scoped test | Luôn khi có behavior đổi — test nhỏ nhất liên quan change | Không behavior → ghi `not-applicable`, không bịa test |
| 3. Integration | Chỉ khi change vượt module/boundary (DB, API, cross-service) | Không vượt boundary → dừng |
| 4. Full suite | **Chỉ 1 lần** tại release gate (pre-merge) | Không chạy mỗi commit/task |
| E2E / race / load / stress | Opt-in, có lý do | Không default |

Chạy tuần tự mặc định.

### Evidence rules
- Log là evidence — đọc log trước khi chạy lại; fail = tìm root cause, không retry mù.
- Ghi chính xác command + pass/fail counts để reviewer verify coverage.
- Không làm yếu test chỉ để CI xanh.
- **Quota là tài nguyên** — short-circuit có chủ đích; retry phải có root cause, không phải hy vọng.

### Test harness repo (`E:\config_harmess`)
- `python tools/validate-harness.py` — validate structure/frontmatter/references + secret-pattern scan.
- `python -m unittest discover -s tests -v` — contract tests (`test_operating_guide_contract.py`, `test_cross_pr_review_contract.py`, `test_forge_runtime_contract.py`, `test_review_feedback_memory.py`, ...).
- `tools/verify_cross_review_profile.py` — preflight runtime cho cross-review.

### Test các layer (theo tầng cho production app)
Worker tự quyết rung theo trigger ở trên — không chạy full suite khi chỉ sửa một chỗ. UI: deterministic Playwright/a11y/component/E2E + browser evidence từ `ui-qa` (chỉ bổ sung, không thay source requirement).

---

## 13. GitHub account routing

| Repo | SSH alias | GitHub CLI | Profile |
|---|---|---|---|
| `E:\Nexora_system\Nexora-Management-System` | `github-nexora` | `gh-nexora` | — |
| `E:\NTL-repo` | `github-ntl` | `gh-ntl` | `DinhNguyenNhatTung` |

- **Không** đổi `user.name`/`user.email`/SSH remote local của 2 repo này.
- **Không** dùng `gh auth switch` (đổi global state) — dùng alias `gh-nexora`/`gh-ntl`.

---

## 14. Quy trình tái lập máy

> **Trước khi cài lại máy:** `E:\config_harmess` là repo quan trọng nhất, remote `origin` = `https://github.com/trminhphuc15042002/opencode-harness.git` (branch `main`). Commit + push mọi thay đổi trước khi cài lại. Phần nằm ngoài repo (`~/.config/opencode`, `~/.agentmemory`, `auth.json`, `~/.ssh`...) vẫn phải backup riêng.

### Bước 1 — Backup trước khi cài lại
```powershell
# Các thứ cần giữ:
#  - E:\config_harmess            (repo tài liệu nguồn — QUAN TRỌNG NHẤT)
#  - C:\Users\trmin\.config\opencode\   (opencode.json, agent/, commands/, plugins/, AGENTS.md, package.json)
#  - C:\Users\trmin\.opencode\           (skills junctions + agents)
#  - C:\Users\trmin\.local\share\opencode\auth.json   (OAuth/API keys)
#  - C:\Users\trmin\.config\openchamber\
#  - C:\Users\trmin\.agentmemory\        (data memory)
#  - C:\Users\trmin\.claude\             (nếu dùng)
#  - C:\Users\trmin\.agents\skills\
#  - ~/.ssh/* (github-nexora, github-ntl config)  + git config --global
#  - .env của agentmemory (OPENAI_API_KEY) tại ~/.agentmemory/.env
```

### Bước 2 — Cài phần mềm nền
1. Windows + Git (Git-Bash) + Node.js LTS + Python (cho tools python).
2. `npm i -g opencode` (bản dùng với `@opencode-ai/plugin` 1.14.x).
3. OpenChamber Desktop (`C:\Users\trmin\.config\openchamber`), VS Code extension `fedaykindev.openchamber-1.14.0`.
4. Agentmemory server/viewer (`http://localhost:3111` / `:3113`) — cài theo dự án agentmemory.
5. Claude CLI đã login (`claude`) — bắt buộc: mọi agent Claude (forge, subagents, worker*, agentgit) chạy qua provider `claude-code`.
6. Claude Code (`~/.claude`). `E:\opendesign\node24` là runtime Node dùng chung cho 9router, codegraph, agentmemory (app Open Design đã gỡ 2026-10-17; tên thư mục giữ nguyên vì nhiều đường dẫn trỏ vào).

### Bước 3 — Phục hồi config
1. Copy nguyên `E:\config_harmess`, `~/.config/opencode`, `~/.opencode`, `~/.config/openchamber`, `~/.agents/skills`, `~/.agentmemory`, `~/.local/share/opencode/auth.json`, `~/.ssh`.
2. `npm i` trong `~/.config/opencode` (deps: @opencode-ai/plugin, opencode-warp, superpowers).
3. **Dựng lại junction skills** (xem [mục 7](#7-skills--repo-cài-skills)):
   `~/.opencode/skills/<name>` → `E:\config_harmess\skills\<name>` cho từng skill cần discover.
4. Xác nhận `opencode.json` provider đúng (openai/xai; agent Claude dùng `claude-code` từ plugin) — đối chiếu [mục 3](#3-providers--models).
5. Verify auth: `~/.local/share/opencode/auth.json` (hoặc `opencode auth login` lại cho openai/xai).
6. Phục hồi global `AGENTS.md` nếu mất: `Copy-Item E:\config_harmess\rules\global-AGENTS.md "$env:USERPROFILE\.config\opencode\AGENTS.md"`.
7. Cài lại skill bên thứ ba:
   ```powershell
   npx skills add cathrynlavery/diagram-design -g   # → ~/.agents/skills/diagram-design
   git clone --depth 1 https://github.com/hugohe3/ppt-master.git E:\tools\ppt-master
   pip install -r E:\tools\ppt-master\requirements.txt
   New-Item -ItemType Junction -Path "$env:USERPROFILE\.agents\skills\ppt-master" -Target "E:\tools\ppt-master\skills\ppt-master"
   # Cập nhật ppt-master: python E:\tools\ppt-master\skills\ppt-master\scripts\update_repo.py
   ```

### Bước 4 — Kiểm tra hoạt động
1. `opencode` mở session → xác nhận agent mặc định là `forge`, model `claude-code/claude-sonnet-5-5` variant `medium`.
2. Dựng lại junction agent: `New-Item -ItemType Junction -Path "$env:USERPROFILE\.config\opencode\agent" -Target "E:\config_harmess\agents"`.
3. Test memory: `/recall test` → agentmemory :3111 phải trả context.
4. Test OpenChamber: mở project, snapshot browser panel.
5. Test harness: `python tools/validate-harness.py`; `python -m unittest discover -s tests -v` trong `E:\config_harmess`.
6. Test GitHub routing: `ssh -T git@github.com` theo từng alias; `gh-nexora auth status`, `gh-ntl auth status`.

---

## 15. Cookbook lệnh kiểm tra

```bash
# Harness trạng thái
git -C E:/config_harmess status --short --branch
git -C E:/config_harmess worktree list
python E:/config_harmess/tools/validate-harness.py
cd E:/config_harmess && python -m unittest discover -s tests -v

# Agent config
Get-ChildItem "$env:USERPROFILE\.config\opencode\agent" -Filter *.md   # 17 agents
Select-String -Path "$env:USERPROFILE\.config\opencode\agent\*.md" -Pattern '^model:'

# Agent dir phải là junction -> E:\config_harmess\agents
(Get-Item "$env:USERPROFILE\.config\opencode\agent").Target

# Runtime services
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 3111,3113,20128,57123
# agentmemory: 3111 (server), 3113 (viewer); OpenChamber: 57123; 9router: 20128

# OpenChamber từ agent
#  - openchamber session.list / session.status / session.messages
#  - openchamber models.list / projects.list / schedule.list

# Auth
Test-Path "$env:USERPROFILE\.local\share\opencode\auth.json"
```

---

## 16. Troubleshooting

| Triệu chứng | Kiểm tra | Hành động |
|---|---|---|
| Agent vẫn hiện 9router | Đọc `~/.config/opencode/agent/*.md` (không phải `E:\config_harmess\agents` nếu chưa sync) | Sync harness→live qua script; live config là runtime |
| Luna-ops lỗi auth/quota | Port `20128` (9router) có chạy không | Bật 9router proxy; lỗi provider = blocker, không fallback |
| Skill không discover được | Đã tạo junction `~/.opencode/skills/<name>` chưa | Tạo junction; opencode không đọc `skills.paths` |
| Agentmemory không inject | Server :3111 chạy? `.env` có key? | Bật agentmemory; kiểm tra plugin load |
| OpenChamber tool lỗi "url is required" | Gọi action đúng schema, params trong `parameters` | Truyền đủ param; dùng `session.status` + `wait` khi cần kết quả |
| Grok worker fail | Ghi lại provider error | Blocker sau 1 retry cùng tier; không thay model khác |
| Repo git không remote | `git remote -v` | Thêm remote/backup để không mất config_harmess |

---

## Phụ lục: Cây thư mục `E:\config_harmess`

```
E:\config_harmess\
├── agents\            # 17 agent contracts: 12 doc-contract (canonical rich) + 5 loadable (worker*, ui-qa)
├── workflows\         # 11 workflow (routing, task-lifecycle, ticket-to-worktree, learning, ui-ux-evidence, context-continuity, cross-pr-review, pr-review-learning, recall, remember, continuous-learning-usage)
├── rules\             # core.md, security.md, working-principles.md
├── skills\            # 22 skill dirs (impeccable, huly, matt-pocock, forge-fullstack, ui-ux-pro-max junction targets...)
├── templates\         # task-brief, worker-dispatch, reviewer-verdict, cross-pr-review-verdict, lesson-candidate, session-handoff, ui-evidence-matrix, review-feedback-intake, AGENTS
├── tools\             # validate-harness.py, new-ticket-worktree.py, capture/promote/retrieve-review-lesson.py, verify_cross_review_profile.py, ticket_session.py, skillspector-clean, start-ui-qa-chrome (retired), OPENCODE-MIGRATION.md
├── mcp\               # README, codegraph.md, browser-use.md (retired), huly-jira.md
├── testing\           # README (verification ladder)
├── tests\             # contract tests (unittest)
├── security\ review\ memory\ knowledge\ plans\ sources\ backups\
├── REINSTALL-SETUP.md  # tài liệu này
├── README.md / CONFIG-INVENTORY.md / OPERATING-GUIDE.md
```
