# Cấu hình OpenCode / OpenChamber / AgentPet — Vị trí & Inventory

> Mục đích: tài liệu toàn bộ nơi lưu config, dùng để backup/phục hồi sau khi reset máy,
> và làm cơ sở cho việc gom config về một kho Git tập trung.
> Cập nhật: 2026-08-08.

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

### 2.1 `opencode.json` — file cấu hình trung tâm

- **`default_agent`** = `forge`
- **`provider`** — provider `9router` (16 models: cx gpt-5.6 (4), grok 4.5 (4), deepseek (3), gemini (3), claude (2))
  - Toàn bộ agent GPT dùng qua 9router `cx/*` (quay lại từ native, 2026-08-09 sau update 9router 0.5.50).
- **`mcp`** — 4 MCP servers: codegraph, claude-mem, open-design, skillspector
- **`agent`** — 16 agent active (2 primary + 14 subagent; `reviewer` disabled):

| Agent | Mode | Model | Note |
|---|---|---|---|
| `forge` | primary | `9router/cx/gpt-5.6-sol` | Coordinator |
| `matt` | primary | `9router/cx/gpt-5.6-sol` | workflow matt-pocock |
| `worker` | subagent | `9router/gcli/grok-4.6` | |
| `worker-low` | subagent | `9router/gcli/grok-4.6-low` | |
| `worker-medium` | subagent | `9router/gcli/grok-4.6-medium` | |
| `worker-high` | subagent | `9router/gcli/grok-4.6-high` | |
| `brainstorm` | subagent (ro) | `9router/cx/gpt-5.6-sol (medium)` | Planning brain duy nhất |
| `context-explorer` | subagent (ro) | `openai/gpt-5.6-luna` + variant high | **MỚI** — gom context, đọc codebase (native, luna qua 9router bị lỗi) |
| `doc-writer` | subagent | `openai/gpt-5.6-luna` + variant high | **MỚI** — viết tài liệu (native) |
| `ux-ui` | subagent | `9router/cx/gpt-5.6-sol (medium)` | **MỚI** — UI/UX design brief, worker implement |
| `luna-ops` | subagent | `9router/ds/deepseek-v4-flash` | |
| `arbiter` | subagent | `9router/cx/gpt-5.6-sol (medium)` | |
| `cross-review` | subagent | `9router/cx/gpt-5.6-sol` | |
| `sentinel` | subagent | `9router/cx/gpt-5.6-sol (medium)` | |
| `testbench` | subagent | `9router/cx/gpt-5.6-sol (low)` | **RETIRED (2026-08-16)** — worker self-check + arbiter verifies evidence |
| `ui-qa` | subagent | `9router/cx/gpt-5.6-sol` | |

> Disabled: `reviewer` (2026-08-09) — trùng với `arbiter`. File `.md` + entry JSON còn nhưng `disable: true`.
> Disabled: `testbench` (2026-08-16) — worker tự chạy tests/lint/typecheck/build (self-check); `arbiter` xác minh evidence trong verdict. File `.md` + skill giữ, đánh retired.
> Đã xóa: `brain-sol*` (3), `brain-sol-high`, `explorer`, `terra-worker*` (3), `brain-terra-medium`, `operator-luna`, `operator-luna-fallback`.
> Thay `explorer` = `context-explorer` (Luna high, read-only, mạnh hơn).
> Planning brain gộp vào `brainstorm` (2026-08-09).
> Terra removed hoàn toàn khỏi workflow (2026-08-09) — không còn fallback tự động.

### 2.2 `agent\*.md` — 17 file prompt agent (16 active + reviewer disabled)

Danh sách đầy đủ: arbiter, brainstorm (mới), context-explorer (mới), cross-review,
doc-writer (mới), forge, luna-ops, matt, reviewer (disabled), sentinel, testbench (disabled/retired),
ui-qa, ux-ui (mới), worker, worker-low, worker-medium, worker-high.

### 2.3 `skills\` — thư mục skills

Thêm: `E:\config_harmess\skills\humanizer\` — Humanizer reference cho AI viết text tự nhiên hơn.

---

## 3-6. (Không đổi — xem phiên bản cũ)

---

## 7. Bản đồ backup tóm tắt

```
📦 CẦN BACKUP (đưa vào Git):
  .config/opencode/opencode.json          ← cấu hình trung tâm
  .config/opencode/agent/*.md             ← 23 agent
  .config/opencode/commands/*.md          ← 9 slash-commands
  .config/opencode/skills/**              ← skills (trừ node_modules)
  .config/opencode/plugins/*.js|.mjs      ← claude-mem, gk-hooks, checkpoint
  .config/opencode/docs/**
  .config/opencode/AGENTS.md
  .config/opencode/package.json
  .opencode/opencode.json
  .opencode/agents/*.md                   ← ~60 agent bổ sung
  .opencode/skills/**                     ← 9 skills + harness scripts
  E:\config_harmess/**                    ← đã là git repo (trừ .runtime, .git.partial-*, backups lớn)

🔐 BACKUP RIÊNG (KHÔNG push Git):
  .local/share/opencode/auth.json
  .claude/plugins/marketplaces/**
  .grok/**                                (auth grok)

♻️ CÀI LẠI (không cần backup):
  node_modules (npm i)
  .runtime (venv)
  opencode.db / storage / snapshot
  binary (.local/bin, codegraph, 9router, Open Design app)
```

## 8. Các thay đổi chính (2026-08-08)

1. **Xóa `brain-sol-high`** — không còn Sol high cho planning. Hard security/architecture escalate lên `sentinel` hoặc human.
2. **Xóa model `cx/gpt-5.6-sol (high)`** — khỏi provider models.
3. **Forge model** — đổi từ `cx/gpt-5.6-sol (low)` lên `cx/gpt-5.6-sol` (base) làm coordinator.
4. **Sentinel model** — hạ từ `cx/gpt-5.6-sol (high)` xuống `cx/gpt-5.6-sol (medium)`.
5. **5 subagent mới**:
   - `context-explorer` (`cx/gpt-5.6-luna (variant high)`) — gom context, đọc codebase, read-only
   - `doc-writer` (`cx/gpt-5.6-luna (variant high)`) — viết specs, ADRs, docs
   - `brainstorm` (`cx/gpt-5.6-sol (medium)`) — planning brain duy nhất (low task dễ, medium task vừa-khó)
   - `ux-ui` (`cx/gpt-5.6-sol (medium)`) — UI/UX design brief, worker implement
   - `reviewer` đã **disable** (2026-08-09) — trùng `arbiter`, giữ file nhưng không active.
6. **Binary checklist + arbiter loop** — thay thế numeric scoring. Max 3 iterations.
7. **Humanizer skill** — `E:\config_harmess\skills\humanizer\` cho AI viết text tự nhiên.
8. **9router updated** — `npm i -g 9router@latest`.
