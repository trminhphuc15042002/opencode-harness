# Cấu hình OpenCode / OpenChamber / AgentPet — Vị trí & Inventory

> Mục đích: tài liệu toàn bộ nơi lưu config, dùng để backup/phục hồi sau khi reset máy,
> và làm cơ sở cho việc gom config về một kho Git tập trung.
> Cập nhật: 2026-10-23.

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

Khu vực phụ: `~\.agents\skills\` (`diagram-design`), `~\.local\bin\` (binary), `E:\tools\` (repo tham chiếu không được quét: `awesome-design-md`, `vietnamese-humanizer`).

---

## 2. `C:\Users\trmin\.config\opencode\` — cấu hình chính

### 2.1 `opencode.json` — file cấu hình trung tâm

- **`default_agent`** — không khai báo trong `opencode.json` (kiểm tra 2026-10-23); chọn `forge` trong OpenChamber.
- **`provider`** — không khai báo (openai/xai gỡ 2026-10-20). Agent Claude dùng provider `claude-code` (plugin `@openchamber/opencode-claude`, Claude CLI).
- **`mcp`** — 5 MCP servers: codegraph, skillspector, agentmemory, figwright, miro (open-design gỡ 2026-10-17; claude-mem không còn trong `opencode.json`)
- **`agent`** — khối JSON đã xoá. Agent định nghĩa duy nhất qua `E:\config_harmess\agents\*.md` (live `~/.config/opencode/agent` là junction).

| Agent | Mode | Model | Vai trò |
|---|---|---|---|
| `forge` | primary | `claude-code/claude-sonnet-5-5[1m]` + `variant: medium` | Coordinator: intake, dispatch, binary checklist + arbiter loop |
| `brainstorm-low` | subagent (ro) | `claude-code/claude-opus-5-5[1m]` + `variant: low` | Planning task dễ |
| `brainstorm` | subagent (ro) | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Planning task vừa-khó, mơ hồ |
| `plan-review` | subagent (ro) | `claude-code/claude-opus-5-5[1m]` + `variant: high` | Review plan moderate+ với repo trước khi human duyệt |
| `context-explorer` | subagent (ro) | `claude-code/claude-haiku-5-5` + `variant: high` | Quick lookup (paths only) + deep context |
| `doc-writer` | subagent | `claude-code/claude-haiku-5-5` + `variant: high` | Specs, ADRs, docs |
| `worker-low` | subagent | `claude-code/claude-sonnet-5-5[1m]` + `variant: low` | Trivial/Standard |
| `worker-medium` | subagent | `claude-code/claude-sonnet-5-5[1m]` + `variant: medium` | Moderate |
| `worker-high` | subagent | `claude-code/claude-sonnet-5-5[1m]` + `variant: high` | Hard/Critical |
| `arbiter` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Independent verdict + verify evidence (độc lập bằng quy trình, xem `agents/arbiter.md`) |
| `sentinel` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Security review khi có risk trigger |
| `cross-review` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Review PR/MR range pinned |
| `ux-ui` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: medium` | Design brief |
| `ui-qa` | subagent | `claude-code/claude-opus-5-5[1m]` + `variant: low` | UI evidence qua `openchamber_web` |
| `agentgit` | subagent | `claude-code/claude-haiku-5-5` + `variant: low` | Mechanical Git/docs/PR/worktree |

> Đã xoá (2026-10-16): `testbench`, `reviewer` (arbiter + worker self-check thay thế), `explorer` (trùng `context-explorer`). `luna-ops` đổi tên thành `agentgit`.

### 2.2 `agent\*.md` — junction tới `E:\config_harmess\agents`

**Một nguồn duy nhất cho agent (2026-10-16):** `C:\Users\trmin\.config\opencode\agent` là **directory junction** trỏ tới `E:\config_harmess\agents`. Mỗi agent là một file `.md` có frontmatter (`model`/`variant`/`mode`/`permission`) + toàn bộ contract. Sửa ở `E:\config_harmess\agents\` là có hiệu lực (restart OpenCode). Không còn `sync-agents.ps1`, không còn dòng "Canonical contract". Khi cài lại máy: `New-Item -ItemType Junction -Path "$env:USERPROFILE\.config\opencode\agent" -Target "E:\config_harmess\agents"`.

### 2.3 `skills\` — thư mục skills

Thêm: `E:\config_harmess\skills\humanizer\` — Humanizer reference cho AI viết text tự nhiên hơn.

> **Quan trọng (2026-08-18):** opencode **không đọc `skills.paths` trong config** — nó chỉ quét các thư mục cố định (`~/.opencode/skills/`, `~/.config/opencode/skills/`, `~/.claude/skills/`, `~/.agents/skills/`, và `.opencode/skills/` của project). Skill trong `E:\config_harmess\skills` **không được discover** qua skill tool. Các skill mà agent load qua skill tool (`ux-ui` load `impeccable`, `emil-design-eng`, `apple-design`; `pick-ui-library` có `disable-model-invocation: true` nên bị ẩn khỏi danh sách skill của model, vì vậy `ux-ui` đọc thẳng file `SKILL.md` của nó) được expose qua junction thư mục `C:\Users\trmin\.config\opencode\skills` → `E:\config_harmess\skills` (single source of truth, không copy/drift). Skill mới đặt vào `E:\config_harmess\skills\<name>` là được discover; **không** tạo thêm junction từng skill ở `~/.opencode/skills` (gây nạp trùng — 5 junction cũ đã gỡ 2026-10-23), đừng thêm vào `skills.paths`.

---

## 3-6. (Không đổi — xem phiên bản cũ)

---

## 7. Bản đồ backup tóm tắt

```
📦 CẦN BACKUP (đưa vào Git):
  .config/opencode/opencode.json          ← cấu hình trung tâm
  .config/opencode/agent/*.md             ← 15 agent (junction → E:\config_harmess\agents)
  .config/opencode/commands/*.md          ← 11 slash-commands
  .config/opencode/skills/**              ← junction → E:\config_harmess\skills
  .config/opencode/plugins/*.js           ← agentpet, am-capture, gk-hooks
  .config/opencode/docs/**
  .config/opencode/AGENTS.md
  .config/opencode/package.json
  .opencode/opencode.json
  .opencode/agents/*.md                   ← ~60 agent bổ sung
  .opencode/skills/**                     ← 7 skills bộ ui-ux-pro-max
  E:\config_harmess/**                    ← đã là git repo (trừ .runtime, .git.partial-*, backups lớn)

🔐 BACKUP RIÊNG (KHÔNG push Git):
  .local/share/opencode/auth.json
  .claude/plugins/marketplaces/**

♻️ CÀI LẠI (không cần backup):
  node_modules (npm i)
  .runtime (venv)
  opencode.db / storage / snapshot
  binary (.local/bin, codegraph)
```

## 8. Lịch sử thay đổi

### 2026-10-23

1. `brainstorm` / `brainstorm-low` được research web (`websearch`/`webfetch`), ghi nguồn trong `## Sources`.
2. Gỡ skill `codebase-memory` (3 bản) và 5 junction trùng ở `~/.opencode/skills`; gỡ `ppt-master`.
3. Figwright nối vào `ux-ui` (đọc Figma; vẽ Figma chỉ khi human duyệt) và `ui-qa` (so ảnh frame Figma).
4. `doc-writer`: `humanizer` (EN), `grammar-checker-vi` + `humanizer-vi` (VI), `diagram-design`.
5. `ux-ui` đọc DESIGN.md brand tham chiếu từ `E:\tools\awesome-design-md`.
6. `~/.claude/settings.json`: gỡ 5 hook `cbm-*` (codebase-memory-mcp), tắt plugin `claude-mem` (agentmemory là hệ nhớ duy nhất). Backup: `settings.json.bak-20261023`.
7. `design`, `brand`, `banner-design`, `ui-styling`, `design-system` (`~/.opencode/skills`) đặt `disable-model-invocation: true`; chỉ chạy khi gọi tay. Khi cập nhật bộ ui-ux-pro-max phải đặt lại dòng này.
8. `skills/ponytail` (repo git riêng): sparse-checkout loại `.openclaw/` để không nạp trùng 6 skill.

### 2026-08-08 (lịch sử — model `cx/*` đã thay bằng `claude-code/*`, xem bảng 2.1)

1. **Xóa `brain-sol-high`** — không còn Sol high cho planning. Hard security/architecture escalate lên `sentinel` hoặc human.
2. **Xóa model `cx/gpt-5.6-sol (high)`** — khỏi provider models.
3. **Forge model** — đổi từ `cx/gpt-5.6-sol (low)` lên `cx/gpt-5.6-sol` (base) làm coordinator.
4. **Sentinel model** — hạ từ `cx/gpt-5.6-sol (high)` xuống `cx/gpt-5.6-sol (medium)`.
5. **5 subagent mới**:
   - `context-explorer` (`cx/gpt-5.6-luna (variant high)`) — gom context, đọc codebase, read-only
   - `doc-writer` (`cx/gpt-5.6-luna (variant high)`) — viết specs, ADRs, docs
   - `brainstorm` (`cx/gpt-5.6-sol (medium)`) — planning brain duy nhất (low task dễ, medium task vừa-khó)
   - `ux-ui` (`cx/gpt-5.6-sol (medium)`) — UI/UX design brief, worker implement
   - `reviewer` đã **disable** (2026-08-09) — trùng `arbiter`; file đã xoá hẳn 2026-10-16.
6. **Binary checklist + arbiter loop** — thay thế numeric scoring. Max 3 iterations.
7. **Humanizer skill** — `E:\config_harmess\skills\humanizer\` cho AI viết text tự nhiên.
8. **9router updated** — `npm i -g 9router@latest`.
