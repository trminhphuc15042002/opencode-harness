# Cấu hình OpenCode / OpenChamber / AgentPet — Vị trí & Inventory

> Mục đích: tài liệu toàn bộ nơi lưu config, dùng để backup/phục hồi sau khi reset máy,
> và làm cơ sở cho việc gom config về một kho Git tập trung.
> Cập nhật: 2026-08-04.

---

## 1. Tổng quan cấu trúc

Toàn bộ setup được rải ở **5 khu vực chính**:

| Khu vực | Mục đích | Back up | Push Git |
|---|---|---|---|
| `C:\Users\trmin\.config\opencode\` | Cấu hình opencode chính (agents, skills, plugins, mcp) | ✅ | ✅ |
| `C:\Users\trmin\.opencode\` | Cấu hình opencode bổ sung (design/engineering agents) | ✅ | ✅ |
| `C:\Users\trmin\.local\share\opencode\` | Runtime/data (auth, db, log) | ⚠️ chỉ auth.json | ❌ |
| `E:\config_harmess\` | Harness chuẩn (forge rules/workflows/skills) + memory | ✅ | ✅ |
| `C:\Users\trmin\.claude\` | Claude Code (plugin marketplaces, mcp) | ⚠️ phụ thuộc | một phần |

Khu vực phụ: `~\.grok\` (grok CLI), `~\.agents\skills\` (OCR), `~\.local\bin\` (binary),
`E:\opendesign\node24\...\9router\` (server proxy 9router).

---

## 2. `C:\Users\trmin\.config\opencode\` — cấu hình chính

Đây là nơi quan trọng nhất — tương đương `~/.config/opencode` của opencode.

### 2.1 `opencode.json` (14 KB) — file cấu hình trung tâm

Chứa toàn bộ mapping và khai báo:

- **`plugin`** — danh sách plugin load khi khởi động:
  - `...\skills\ponytail\.opencode\plugins\ponytail.mjs`
  - `~/.config/opencode/node_modules/superpowers`
  - `./plugins/claude-mem.js`
- **`default_agent`** = `forge`
- **`skills.paths`** — 9 đường dẫn skills được opencode scan:
  - `.config\opencode\skills\volt`
  - `.config\opencode\skills\ponytail\skills`
  - `E:\config_harmess\skills\matt-pocock\engineering`
  - `E:\config_harmess\skills\matt-pocock\productivity`
  - `.opencode\skills\ui-ux-pro-max`
  - `.opencode\skills\obsidian-skills\skills`
  - `.config\opencode\skills` (gốc)
  - `.agents\skills`
  - `E:\config_harmess\skills`
- **`instructions`** — 3 file rules luôn nạp:
  - `E:\config_harmess\rules\core.md`
  - `E:\config_harmess\rules\security.md`
  - `E:\config_harmess\rules\working-principles.md`
- **`references`** — reference `forge` → `E:\config_harmess`
- **`provider`** — provider `9router`:
  - `npm: @ai-sdk/openai-compatible`
  - `baseURL: http://127.0.0.1:20128/v1` (local proxy server)
  - `apiKey: sk_9router`
  - Model map `cx/*`, `gcli/*`, `openai/*` (sol/terra/luna/grok 4.5 + variants)
- **`mcp`** — 4 MCP servers:
  - `codegraph` → `E:\opendesign\node24\...\codegraph.cmd serve --mcp`
  - `claude-mem` → `node C:\Users\trmin\.claude\plugins\marketplaces\thedotmack\plugin\scripts\mcp-server.cjs`
  - `open-design` → `E:\opendesign\Open Design\resources\app\prebundled\daemon\daemon-cli.mjs mcp`
  - `skillspector` → `C:\Users\trmin\.local\bin\skillspector.exe mcp`
- **`agent`** — 19 agent (1 primary + 18 subagent), mỗi agent khai `description`, `mode`, `model`:

| Agent | Mode | Model |
|---|---|---|
| `forge` | primary | `9router/cx/gpt-5.6-sol (low)` |
| `matt` | primary | `9router/cx/gpt-5.6-sol (low)` — workflow matt-pocock |
| `worker` | subagent | `9router/gcli/grok-4.5` |
| `worker-low` | subagent | `9router/gcli/grok-4.5-low` |
| `worker-medium` | subagent | `9router/gcli/grok-4.5-medium` |
| `worker-high` | subagent | `9router/gcli/grok-4.5-high` |
| `terra-worker` | subagent | `9router/cx/gpt-5.6-terra` |
| `terra-worker-medium` | subagent | `9router/cx/gpt-5.6-terra (medium)` |
| `terra-worker-high` | subagent | `9router/cx/gpt-5.6-terra (high)` |
| `brain-terra-medium` | subagent (read-only) | `9router/cx/gpt-5.6-terra (medium)` |
| `brain-sol` | subagent (read-only) | `9router/cx/gpt-5.6-sol` |
| `brain-sol-low` | subagent (read-only) | `9router/cx/gpt-5.6-sol (low)` |
| `brain-sol-medium` | subagent (read-only) | `9router/cx/gpt-5.6-sol (medium)` |
| `brain-sol-high` | subagent (read-only) | `9router/cx/gpt-5.6-sol (high)` |
| `explorer` | subagent | `9router/cx/gpt-5.6-sol (low)` |
| `luna-ops` | subagent | `9router/cx/gpt-5.6-luna` |
| `arbiter` | subagent | `9router/cx/gpt-5.6-sol (medium)` |
| `cross-review` | subagent | `9router/cx/gpt-5.6-sol` |
| `sentinel` | subagent | `9router/cx/gpt-5.6-sol (high)` |
| `testbench` | subagent | `9router/cx/gpt-5.6-sol (low)` |
| `ui-qa` | subagent | `9router/cx/gpt-5.6-sol (medium)` |

> Ghi chú: `operator-luna` + `operator-luna-fallback` đã bị xóa 2026-08-04 (trùng `luna-ops`).

### 2.2 `agent\*.md` — 19 file prompt agent (chỉ còn 18 sau khi xóa operator-luna)

Mỗi file khai frontmatter `description` / `mode` / `model` + prompt/contract chi tiết.
Danh sách: `arbiter`, `brain-sol*` (4), `brain-terra-medium`, `cross-review`, `forge`,
`luna-ops`, `sentinel`, `terra-worker*` (3), `testbench`, `ui-qa`, `worker*` (4).

> Lưu ý: **có trùng lặp** — agent vừa khai trong `opencode.json` vừa có file `.md`.
> File `.md` là nguồn prompt đầy đủ; `opencode.json` là nguồn model/mode.
> Khi gom config cần chọn 1 nguồn chuẩn (khuyến nghị: giữ file `.md`, bỏ block lặp trong JSON).

### 2.3 `skills\` — thư mục skills

- `volt\` — 22 skills (aspnet, auth0, azure, cloudflare, codeql, semgrep, sentry, ...)
  + có sẵn `download-all.ps1` / `download-remaining.ps1` (tải về từ nguồn)
- `ponytail\` — bộ ponytail (skills + `.opencode/plugins/ponytail.mjs` + hooks + tests)
- `matt-pocock\` — bộ skill matt-pocock đầy đủ (17 engineering + 5 productivity), **dời từ `.config/opencode/skills/matt-pocock`** về đây (2026-08-04); scan qua `skills.paths` của opencode.json
- `impeccable\` — skill UI impeccable (Apache-2.0), build `.opencode` từ pbakaus/impeccable
- `codebase-memory\` — SKILL.md
- `agent-browser\` — skill agent-browser

### 2.4 `plugin\` vs `plugins\` — plugin runtime

| File | Mục đích |
|---|---|
| `plugin\agentpet.js` (1696 B) | **Auto-generated** bởi AgentPet (có dòng comment `safe to delete to uninstall`). Đừng commit bản này. |
| `plugins\claude-mem.js` (337 KB) | Plugin claude-mem (được load qua `plugin` array trong json) |
| `plugins\gk-hooks.js` (3.7 KB) | Hooks plugin |
| `plugins\checkpoint.mjs` (869 B) | Checkpoint plugin |
| `plugins\agentpet.js` (682 B) | Bản khác của agentpet plugin (giữ, không phải auto-gen) |

### 2.5 `commands\` — 9 slash-commands

`context-continuity`, `continuous-learning-usage`, `cross-pr-review`, `learning`,
`pr-review-learning`, `routing`, `task-lifecycle`, `ticket-to-worktree`, `ui-ux-evidence`.

### 2.6 Khác trong thư mục

- `docs\` — tài liệu nội bộ: `forge-9router-setup.md`, `forge-9router-routing.override.jsonc`,
  `superpowers\plans\*`, `superpowers\specs\*` (các plan/spec routing cũ)
- `checkpoints\` — 1 file checkpoint
- `AGENTS.md` (1.8 KB) — chỉ thị cấp user cho opencode
- `opencode.jsonc` (50 B) — chỉ có `$schema`
- `node_modules\` — superpowers + `@opencode-ai/plugin` (KHÔNG backup, cài lại bằng `npm i`)
- `package.json` + `package-lock.json` — dependency khai báo (nên commit `package.json`, bỏ lock/node_modules)

---

## 3. `C:\Users\trmin\.opencode\` — cấu hình bổ sung

Tồn tại song song với `.config\opencode` (cả hai đều được opencode đọc).

- `opencode.json` — khai `skills.paths = [".opencode/skills"]` + command `harness` (`oh -p ...`)
- `agents\` — **~60 file agent** bổ sung chia theo category:
  - `design-*` (10): brand-guardian, image-prompt-engineer, ui-designer, ux-architect, ...
  - `engineering-*` (~35): backend-architect, frontend-developer, data-engineer, sre, ...
  - `security-*` (10): appsec-engineer, security-architect, penetration-tester, ...
  - `testing-*` (9): accessibility-auditor, api-tester, evidence-collector, ...
- `skills\` — 9 skills: `banner-design`, `brand`, `design`, `design-system`, `harness`,
  `obsidian-skills`, `slides`, `ui-styling`, `ui-ux-pro-max`
  - Đặc biệt `skills\harness\` chứa **scripts vận hành**:
    `oh-wrapper.ps1`, `orchestration.ps1`, `openchamber-start.ps1`, `9router-startup.vbs`,
    `add-providers.mjs`, `test-gemini.ps1`, `SKILL.md`
- `commands\` — (trống hiện tại)
- `node_modules\` + `package.json` — `@opencode-ai/plugin` 1.17.11 (bỏ node_modules)

---

## 4. `C:\Users\trmin\.local\share\opencode\` — runtime/data

| Path | Nội dung | Backup |
|---|---|---|
| `auth.json` | Credentials: google, openai (refresh/access/expires), xai, github-copilot | ✅ **backup riêng, không push Git** |
| `log\opencode.log` | Log (51 MB) | ❌ |
| `opencode.db` (3.3 GB) + `-shm` + `-wal` | Session/db SQLite | ❌ (quá lớn, không portable) |
| `storage\` | Storage sessions | ⚠️ tùy chọn |
| `snapshot\` | Snapshot | ❌ |
| `plans\` | Plans | ⚠️ |
| `repos\` | Repo cache | ❌ |
| `tool-output\` | Output tool logs | ❌ |
| `worktree\` | Git worktrees | ❌ |
| `sdd-grok-primary\` | Cấu hình grok primary | ⚠️ |

---

## 5. `E:\config_harmess\` — Harness chuẩn (đã là Git repo)

Đây là **kho config chuẩn** — nơi lưu contract/rule/workflow/skill có bản quyền
(247 MB, có `.git` sẵn, đã có remote GitHub).

| Thư mục | Nội dung |
|---|---|
| `agents\` | Contract canonical: `forge.md`, `matt.md`, `luna-ops.md`, `arbiter.md`, `sentinel.md`, `testbench.md`, `cross-review.md` |
| `rules\` | `core.md`, `security.md`, `working-principles.md` (được opencode nạp qua `instructions`) |
| `workflows\` | `routing.md` + các workflow khác |
| `skills\` | Skills harness (được opencode scan qua `skills.paths`): 15 harness skills + `matt-pocock\` (22) + `impeccable\` (UI, 1) |
| `mcp\` | Tài liệu MCP: `codegraph.md`, `browser-use.md`, `huly-jira.md`, `README.md` |
| `memory\` | `accepted/`, `candidates/review-feedback/`, `sessions/`, `ARCHITECTURE.md`, `README.md` |
| `tools\` | Scripts (vd `grok_worker_dispatch.py`) |
| `templates\` | `AGENTS.md`, `worker-dispatch.md`, ... |
| `plans\` | `HARNESS-4-implementation-plan.md`, ... |
| `integrations\` | `agentpet-hermes\agentpet_hermes_hook.py` (Hermes → AgentPet hook) |
| `backend\`, `frontend\`, `testing\`, `tests\`, `review\`, `security\`, `obsidian\`, `sources\`, `backups\` | Khác |

Ngoài ra: `.hermes\` (Hermes data), `.runtime\` (browser-use venv — KHÔNG backup),
`.git.partial-*` (bỏ).

---

## 6. Khu vực phụ & phụ thuộc ngoài

| Path | Nội dung | Ghi chú |
|---|---|---|
| `C:\Users\trmin\.claude\` | Claude Code config: `.mcp.json`, `settings.json`, `plugins\marketplaces\thedotmack\` (chứa mcp-server claude-mem) | Backup `.mcp.json` + settings |
| `C:\Users\trmin\.grok\` | Grok CLI: `bin\grok.exe`, auth/session | Auth nhạy cảm, không push |
| `C:\Users\trmin\.agents\skills\` | `open-code-review` (OCR), `codebase-memory` | OCR skill cần backup |
| `C:\Users\trmin\.local\bin\` | `skillspector.exe`, `codegraph` cmd | Binary, cài lại được |
| `E:\opendesign\node24\...\9router\` | 9router server (custom-server.js, cli.js) | Node module, cài lại |
| `E:\opendesign\node24\...\codegraph.cmd` | CodeGraph CLI | Binary |
| `E:\opendesign\Open Design\resources\app\...\daemon-cli.mjs` | Open Design daemon | App, cài lại |
| `C:\Users\trmin\ObsidianMind\` | Obsidian vault (Workflow.md, _index.md) | Backup riêng |

---

## 7. Bản đồ backup tóm tắt

```
📦 CẦN BACKUP (đưa vào Git):
  .config/opencode/opencode.json          ← cấu hình trung tâm
  .config/opencode/agent/*.md             ← 18 agent
  .config/opencode/commands/*.md          ← 9 slash-commands
  .config/opencode/skills/**              ← skills (trừ node_modules)
  .config/opencode/plugins/*.js|.mjs      ← claude-mem, gk-hooks, checkpoint (trừ plugin/agentpet.js auto-gen)
  .config/opencode/docs/**                ← tài liệu
  .config/opencode/AGENTS.md
  .config/opencode/package.json
  .opencode/opencode.json
  .opencode/agents/*.md                   ← ~60 agent bổ sung
  .opencode/skills/**                     ← 9 skills + harness scripts
  E:\config_harmess/**                    ← đã là git repo (trừ .runtime, .git.partial-*, backups lớn)

🔐 BACKUP RIÊNG (KHÔNG push Git):
  .local/share/opencode/auth.json
  .claude/plugins/marketplaces/**         (token/credential)
  .grok/**                                (auth grok)

♻️ CÀI LẠI (không cần backup):
  node_modules (npm i)
  .runtime (venv)
  opencode.db / storage / snapshot
  binary (.local/bin, codegraph, 9router, Open Design app)
```

---

## 8. Các vấn đề cần lưu ý khi gom config

1. **Absolute paths** — mọi thứ đang trỏ đường dẫn tuyệt đối `C:\Users\trmin\...` và
   `E:\...`. Khi phục hồi trên máy khác (khác user letter / khác ổ) cần rewrite.
2. **Trùng agent khai báo** — `opencode.json` + file `.md` cùng định nghĩa 1 agent.
   Nên chọn 1 nguồn chuẩn (khuyến nghị giữ file `.md`).
3. **Auth/secret** — `auth.json`, `~/.grok`, marketplace credentials KHÔNG đưa vào repo.
4. **Size** — `opencode.db` 3.3 GB + log 51 MB phải loại khỏi backup.
5. **9router API key** — `apiKey: sk_9router` là placeholder local, không phải secret thật;
   nhưng baseURL `127.0.0.1:20128` phụ thuộc 9router server phải chạy trước.
