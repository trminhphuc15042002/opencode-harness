# Tài liệu Tái Lập Máy — OpenCode / OpenChamber / Forge Harness

> **Mục đích:** những gì cần để dựng lại máy: vị trí config, backup, các bước cài, kiểm tra và sửa lỗi.
> Cách hệ thống hoạt động nằm ở tài liệu khác, mỗi chủ đề một nơi:

| Chủ đề | Nơi duy nhất |
|---|---|
| Forge là gì, subagent, luồng tổng quát | [`README.md`](README.md) |
| Models, agents, routing, config file, skills, plugins, MCP, GitHub routing, lịch sử quyết định | [`OPENCODE-SETUP.md`](OPENCODE-SETUP.md) |
| Vận hành hằng ngày: ticket, worktree, review, UI evidence, learning, memory, handoff | [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md) |
| Rules cốt lõi, bảo mật, nguyên tắc làm việc | [`rules/`](rules/core.md) ([core](rules/core.md), [security](rules/security.md), [working-principles](rules/working-principles.md)) và `rules/global-AGENTS.md` |
| Verification ladder, quy tắc bằng chứng | [`testing/README.md`](testing/README.md) |
| Định tuyến, song song theo slice | [`workflows/routing.md`](workflows/routing.md) |

---

## 1. Bản đồ tổng quan các khu vực config

```mermaid
graph TD
    subgraph LAYER1["LIVE CONFIG (đang chạy)"]
        OC[".config/opencode — OpenCode global config"]
        OCP[".opencode — ~60 specialist agents + 6 skill ngoài repo"]
        OCB[".local/share/opencode — runtime, auth.json"]
        CHA[".config/openchamber — OpenChamber"]
        AM[".hindsight / .pg0 — Hindsight memory"]
        CLAUD[".claude — Claude Code config"]
    end
    subgraph LAYER2["SOURCE OF TRUTH / DOCS"]
        HARNESS["E:\config_harmess — Forge Harness repo"]
    end
    subgraph LAYER3["RUNTIME SERVICES"]
        AMS["Hindsight daemon :9177"]
        OCB2["OpenChamber desktop :57123"]
    end
    OC --> HARNESS
    CHA --> HARNESS
    AM --> AMS
```

### Bảng vị trí đầy đủ

| Khu vực | Vai trò | Backup | Push Git |
|---|---|---|---|
| `C:\Users\trmin\.config\opencode\` | Config opencode chính: `opencode.json`, `agent/*.md` (14), `commands/*.md` (10), `plugins/` (5), `skills/`, `AGENTS.md`, `package.json` | ✅ | ❌ (không phải git repo; `AGENTS.md` là symlink tới `rules/global-AGENTS.md`) |
| `C:\Users\trmin\.opencode\` | `agents/` (~60 specialist), `commands/`, `node_modules`, `skills/` (6 skill **không có trong repo**: `banner-design`, `brand`, `design`, `design-system`, `slides`, `ui-styling`) | ✅ **bắt buộc backup `skills/`** | ❌ |
| `C:\Users\trmin\.local\share\opencode\` | Runtime: `auth.json` (OAuth/API key), db, log | ⚠️ **chỉ `auth.json`** | ❌ |
| `E:\config_harmess\` | Harness chuẩn: agents, workflows, rules, skills, templates, tools, memory, mcp | ✅ | ✅ (repo này) |
| `C:\Users\trmin\.config\openchamber\` | OpenChamber: `settings.json`, `projects/`, `agent-tool/`, `sessions-directories.json` | ✅ | ❌ |
| `C:\Users\trmin\.hindsight\` + `~/.pg0` | Hindsight daemon + DB (bank: xuất bằng `hermes/hindsight_setup.py export`) | ⚠️ data | ❌ |
| `E:\backups\retired-2026-10-17\` | Lưu trữ đồ đã gỡ: vault `ObsidianMind` (git local, không remote), zip `obsidian-skills`, `open-code-review`, `.opencodereview`, `open-design-projects` | ⚠️ | ❌ |
| `C:\Users\trmin\.claude\` | Claude Code (marketplaces, mcp; `~/.claude/skills/<tên>` là link do `tools/sync_claude_code.py` tạo, còn `~/.claude/skills/synced/` là skill đồng bộ theo tài khoản Claude, không do lệnh đó tạo, quay lại khi đăng nhập Claude) | ⚠️ | một phần |
| `C:\Users\trmin\.local\bin\` | Binary (…) | cài lại | ❌ |
| `E:\tools\` | Repo tham chiếu không được quét: `awesome-design-md`, `vietnamese-humanizer` | clone lại | ❌ |
| `C:\Users\trmin\E:\worktrees\<repo>\<TICKET>-<slug>` | Ticket worktree bền | n/a | n/a |

---

## 2-9. Kiến trúc, models, agents, workflow, rules, skills, plugins, MCP

Đã gom về các tài liệu trong bảng ở đầu trang; bảng đối chiếu từng phần: `plans/2026-11-26-docs-mapping.md`.

---

## 10. OpenChamber

Config: `C:\Users\trmin\.config\openchamber\`.
- `settings.json` — theme `flexoki-{light,dark}`, desktop port `57123`, notifications bật (completion/error/question/subtask), projects list.
- `agent-tool/openchamber-plugin.js` — expose 2 tools cho agent:
  - **`openchamber`** — actions: `projects.list`, `models.list`, `session.*` (create/send/fork/status/messages), `schedule.*` (list/create/run/delete/toggle). Session dispatch trả về ngay; dùng `wait` + `session.messages` để đợi kết quả. Vận hành qua `OPENCHAMBER_AGENT_TOOL_URL` + `OPENCHAMBER_AGENT_TOOL_TOKEN`.
  - **`openchamber_web`** — browser panel in-app (headed, live session đã login): `browser.open/snapshot/click/type/scroll/back/forward/inspect/capture/resize` (viewport mobile/tablet/desktop/fill). `ui-qa` không dùng panel này, dùng Forge QA browser (`hermes/qa_browser.py`).
- `projects/` — 8 projects: `trmin` (C:\Users\trmin), `Nexora-Management-System`, `agentpet`, `html_loginFB`, `zed_dev`, `block-layout-group_1`, `NTL-repo`, `cellphones`.
- `sessions-directories.json`, `discovered-apps.json`, `jwt-secret`, `ui-passkeys.json` (runtime).
- **Scheduled tasks:** hiện tại **không có** (schedule.list = 0).
- Recent models trong OpenChamber: `claude-agent/sonnet`, `claude-agent/opus`, `claude-agent/haiku`.

---

## 11. Memory: Hindsight + OpenChamber

```mermaid
flowchart LR
    S[Session] --> P[hindsight MCP recall/retain]
    P --> AM[Hindsight bank pookchill :9177]
    AM -->|inject context| SP[System prompt session sau]
    F[PM/review feedback] --> L[retain lesson]
    OK[Accepted knowledge] --> O[OpenChamber Notes/Plans - human layer]
```

- **Hindsight** = memory dài hạn dùng chung OpenCode + Hermes (Hermes auto-recall/retain; OpenCode gọi tay qua MCP).
- **OpenChamber Notes/Plans** = human layer — kiến thức user cần đọc/duyệt.
- **Obsidian + OCR (gỡ ngày 2026-10-17):** vault chuyển sang `E:\backups\retired-2026-10-17\ObsidianMind`; skill kepano, `open-code-review` và config `.opencodereview` lưu dạng zip cùng thư mục; CLI `@alibaba-group/open-code-review` đã `npm uninstall -g`. Review dùng `arbiter`/`sentinel`/`cross-review`.

---

## 14. Quy trình tái lập máy

> **Trước khi cài lại máy:** `E:\config_harmess` là repo quan trọng nhất, remote `origin` = `https://github.com/trminhphuc15042002/opencode-harness.git` (branch `main`). Commit + push mọi thay đổi trước khi cài lại. Phần nằm ngoài repo (`~/.config/opencode`, `~/.hindsight`, `auth.json`, `~/.ssh`...) vẫn phải backup riêng.

### Bước 1 — Backup trước khi cài lại
```powershell
# Các thứ cần giữ:
#  - E:\config_harmess            (repo tài liệu nguồn — QUAN TRỌNG NHẤT)
#  - C:\Users\trmin\.config\opencode\   (opencode.json, agent/, commands/, plugins/, AGENTS.md, package.json)
#  - C:\Users\trmin\.opencode\           (agents + commands + skills: 6 skill không có trong repo)
#  - C:\Users\trmin\.local\share\opencode\auth.json   (OAuth/API keys)
#  - C:\Users\trmin\.config\openchamber\
#  - C:\Users\trmin\.hindsight\ (xuất bank: python hermes/hindsight_setup.py export --out <thư mục riêng>; chưa có tác vụ nào tự chạy)
#  - C:\Users\trmin\.claude\             (nếu dùng)
#  - ~/.ssh/* (github-nexora config)  + git config --global
# Trong .config/opencode: opencode.json, agent/ và skills/ (junction, chỉ cần repo), commands/ (10), plugins/*.js, docs/**, AGENTS.md, package.json
# Trong .opencode: opencode.json, agents/*.md (~60 agent bổ sung), skills/** (6 skill banner-design, brand, design, design-system, slides, ui-styling: KHÔNG có trong repo, mất nếu không backup)
# Backup riêng, KHÔNG push Git: auth.json, .claude/plugins/marketplaces/**
# Cài lại, không cần backup: node_modules, .runtime (venv), opencode.db/storage/snapshot, binary (.local/bin, codegraph)
# E:\config_harmess là git repo (trừ .runtime, .git.partial-*, backups lớn)
```

### Bước 2 — Cài phần mềm nền
1. Windows + Git (Git-Bash) + Node.js LTS + Python (cho tools python).
2. `npm i -g opencode` (bản dùng với `@opencode-ai/plugin` 1.14.x).
3. OpenChamber Desktop (`C:\Users\trmin\.config\openchamber`), VS Code extension `fedaykindev.openchamber-1.14.0`.
4. Hindsight: clone repo (bước 3, mục 1), cài uv (`winget install astral-sh.uv`) và đăng nhập Claude CLI (mục 5) trước, rồi chạy `powershell -ExecutionPolicy Bypass -File E:\config_harmess\hermes\hindsight\install-watchdog.ps1` (cài bản cố định `~/.hindsight/runtime`, profile của daemon và tác vụ `HindsightWatchdog`). Khi `:9177/health` báo healthy thì phục hồi bank từ thư mục đã xuất bằng `hindsight_setup.py export` (hoặc thư mục `hindsight/` trong repo `hermes-state`): `python E:/config_harmess/hermes/hindsight_setup.py import --src <thư mục đó>`.
5. Claude CLI đã login (`claude`) — bắt buộc: mọi agent Claude (forge, subagents, worker*, agentgit) chạy qua provider `claude-code`.
6. Claude Code (`~/.claude`). `E:\opendesign\node24` là runtime Node dùng chung cho codegraph (app Open Design đã gỡ 2026-10-17; tên thư mục giữ nguyên vì nhiều đường dẫn trỏ vào).

### Bước 3 — Phục hồi config
1. Clone repo về `E:\config_harmess`. Copy riêng (không nằm trong repo): `~/.opencode` (gồm `skills/` 6 skill), `~/.config/openchamber`, `~/.local/share/opencode/auth.json`, `~/.ssh`.
2. Dựng OpenCode từ repo:

```powershell
powershell -ExecutionPolicy Bypass -File E:\config_harmess\tools\install-opencode.ps1
```

   Script tạo junction `agent`, `skills`, `commands`, `plugins` trỏ vào repo, copy `opencode/opencode.json` (+ `opencode.jsonc`, `cli.json`, `package.json`, `AGENTS.md`), chạy `npm install`, rồi kiểm tra skill trong repo: mọi thư mục dưới `skills/` phải có mặt (kể cả `skills/ponytail`, đã vendored trong repo, không clone) và đủ pack volt. Thiếu pack volt thì script báo và chỉ lệnh `skills/volt/download-all.ps1`. Thêm `-DryRun` để chỉ in việc sẽ làm; thiếu npm hoặc thư mục trong repo thì script dừng và nói rõ thiếu gì. Sau khi sửa config trên máy đang dùng, chạy `tools/sync-opencode-config.ps1` rồi commit. `service.json` (mật khẩu server local) cố ý không đưa vào git.
3. Login Claude CLI (`claude`, rồi `/login`). Agent Claude chạy qua provider `claude-code`.
4. Login Claude CLI (`claude`) cho provider `claude-code`, hoặc copy lại `auth.json`.
5. Skill: mọi skill trừ 6 skill ở `~/.opencode/skills` (xem bước 1 và 3.1) nằm trong repo `skills/` (vendored kèm file ghi nguồn, bản ghim và giấy phép `skills/*.upstream.json`, `skills/impeccable/UPSTREAM.json`), không cần cài lại từng cái. Không còn `npx skills add cathrynlavery/diagram-design` hay clone ponytail.
   - OpenCode: junction `~/.config/opencode/skills` (do `install-opencode.ps1` tạo). Skill `superpowers` (danh sách ở `skills/external-skills.json`) đến từ `npm install` trong `~/.config/opencode`; Claude Code dùng chung bản đó qua link do `python tools/sync_claude_code.py --only skills` tạo (chạy sau `npm install`).
   - `skills/apple-hig-ios` (reviewer HIG chỉ dùng cho app iOS/iPadOS; nguồn `dickwu/apple-design-skill`, ghim ở `skills/apple-hig-ios/UPSTREAM.json`): repo công khai nên **không** commit text HIG của Apple. Sau khi clone chạy `node skills/apple-hig-ios/scripts/pull-hig.mjs` (Node 18+, ~170 request, không phụ thuộc gì) để sinh lại `references/hig/*.md` và `hig-lookup.md`, rồi `python tools/sync_claude_code.py --only skills`. Không dùng `npx skills add dickwu/apple-design-skill`: nó trùng tên với `skills/apple-design` (skill web của emilkowalski) và mất phần giới hạn iOS.
   - Bộ volt: thiếu hoặc muốn tải lại thì chạy `skills/volt/download-all.ps1` (xem `OPENCODE-SETUP.md` mục 6).
   - Claude Code: `python E:/config_harmess/tools/sync_claude_code.py` tạo link từng skill vào `~/.claude/skills` (kiểm tra bằng `--check`). Pack volt không được link.
   `ppt-master` đã gỡ (2026-10-23): slide dùng skill `slides` ở `~/.opencode/skills` (không có trong repo, phải chép lại từ backup; HTML), file .pptx dùng skill `pptx` (nằm ở `~/.claude/skills/synced/`, quay lại khi đăng nhập Claude, không nằm trong repo).

### Bước 4 — Kiểm tra hoạt động
1. `opencode` mở session → xác nhận agent mặc định là `forge`, model `claude-agent/sonnet` variant `medium`.
2. Junction `agent`, `skills`, `commands`, `plugins` đã do `install-opencode.ps1` tạo. Kiểm tra `Get-Item $env:USERPROFILE\.config\opencode\agent` có `LinkType = Junction`.
3. Test memory: `/recall test` → Hindsight :9177 phải trả context.
4. Test OpenChamber: mở project, snapshot browser panel.
5. Test harness: `python tools/validate-harness.py`; `python -m unittest discover -s tests -v` trong `E:\config_harmess`.
6. Test GitHub routing: `ssh -T git@github.com` theo từng alias; `gh-nexora auth status`.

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
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 3111,3113,57123
# Hindsight: 9177; OpenChamber: 57123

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
| Agent vẫn hiện model cũ | Đọc `~/.config/opencode/agent/*.md` (không phải `E:\config_harmess\agents` nếu chưa sync) | Sync harness→live qua script; live config là runtime |
| Agent lỗi auth/quota | Claude CLI còn login không (`claude` chạy được) | Login lại Claude CLI; lỗi provider = blocker, không fallback |
| Skill không discover được | Skill đã nằm trong `E:\config_harmess\skills\<name>` và junction `~/.config/opencode/skills` → `E:\config_harmess\skills` còn không | Đặt skill vào đó / tạo lại junction thư mục; opencode không đọc `skills.paths` |
| Hindsight MCP không lên | Daemon :9177 chạy? (`hindsight_setup.py start`); `claude auth status` | Chạy `hindsight_setup.py start`; kiểm tra `opencode.json` mcp.hindsight |
| OpenChamber tool lỗi "url is required" | Gọi action đúng schema, params trong `parameters` | Truyền đủ param; dùng `session.status` + `wait` khi cần kết quả |
| Worker fail | Ghi lại provider error | Blocker sau 1 retry cùng tier; không thay model khác |
| Repo git không remote | `git remote -v` | Thêm remote/backup để không mất config_harmess |

---

## Phụ lục: Cây thư mục `E:\config_harmess`

```
E:\config_harmess\
├── agents\            # 17 agent contracts: 12 doc-contract (canonical rich) + 5 loadable (worker*, ui-qa)
├── workflows\         # 10 workflow (routing, task-lifecycle, ticket-to-worktree, learning, ui-ux-evidence, context-continuity, cross-pr-review, recall, remember, continuous-learning-usage)
├── rules\             # core.md, security.md, working-principles.md
├── skills\            # skill vendored và skill harness (mỗi thư mục có SKILL.md), volt\ (bộ bên thứ ba), *.upstream.json (nguồn, bản ghim, giấy phép), external-skills.json (superpowers: OpenCode cài, Claude Code link tới cùng bản)
├── templates\         # task-brief, worker-dispatch, reviewer-verdict, cross-pr-review-verdict, session-handoff, ui-evidence-matrix, AGENTS
├── tools\             # validate-harness.py, new-ticket-worktree.py, capture/promote/retrieve-review-lesson.py, verify_cross_review_profile.py, ticket_session.py, start-ui-qa-chrome (retired), OPENCODE-MIGRATION.md
├── mcp\               # README, codegraph.md, browser-use.md (retired), huly-jira.md
├── testing\           # README (verification ladder)
├── tests\             # contract tests (unittest)
├── security\ review\ memory\ knowledge\ plans\ sources\ backups\
├── REINSTALL-SETUP.md  # tài liệu này
├── README.md / OPENCODE-SETUP.md / OPERATING-GUIDE.md
```
