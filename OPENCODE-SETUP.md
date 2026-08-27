# OpenCode Setup — Kiến trúc, Workflow, Skills, Rules & Ràng buộc

> **Phạm vi:** tài liệu này chỉ nói về **OpenCode** (agent runtime, models, skills, rules, ràng buộc, testing).
> Toàn bộ máy (OpenChamber, memory, Obsidian, reinstall) xem [`REINSTALL-SETUP.md`](REINSTALL-SETUP.md).
> **Canonical source:** `E:\config_harmess` · **Live config:** `C:\Users\trmin\.config\opencode`
> Cập nhật: 2026-08-26.

---

## 1. Tổng quan kiến trúc

```mermaid
flowchart LR
    U[User] --> F{Forge — primary agent<br/>openai/gpt-5.6-sol}
    F -->|context| CE[context-explorer<br/>openai/gpt-5.6-luna high]
    F -->|plan| BS[brainstorm<br/>openai/gpt-5.6-sol medium]
    F -->|docs| DW[doc-writer<br/>openai/gpt-5.6-luna high]
    F -->|implement| WK[worker-low/medium/high<br/>xai/grok-4.6-*]
    F -->|design brief| UX[ux-ui<br/>openai/gpt-5.6-sol medium]
    F -->|mechanical| LO[luna-ops<br/>9router/ds/deepseek-v4-flash]
    F -->|verdict| AR[arbiter<br/>openai/gpt-5.6-sol medium]
    F -->|security| SN[sentinel<br/>openai/gpt-5.6-sol medium]
    F -->|PR range| CR[cross-review<br/>openai/gpt-5.6-sol]
    F -->|UI verify| UQ[ui-qa<br/>openai/gpt-5.6-sol]
```

**Hai lớp agents:**
- **`primary`** (chạy trực tiếp trong TUI): `forge` (default), `matt`.
- **`subagent`** (dispatch qua Task tool): mọi agent còn lại.

**Hai nguồn định nghĩa agent:**
1. `~/.config/opencode/agent/*.md` (17 file, có frontmatter `model`/`mode`) — **live loadable**.
2. `E:\config_harmess\agents\*.md` — **canonical contract** (12 file rich không frontmatter mà live *trỏ tới* qua dòng "Canonical contract"; 5 file loadable được copy thẳng).

---

## 2. Providers & Models

Nguồn: `~/.config/opencode/opencode.json`.

| Provider | Model | Cách dùng |
|---|---|---|
| `openai` | `gpt-5.6-sol` (base + low/medium/high qua `reasoningEffort`) | forge, brainstorm, arbiter, sentinel, ux-ui, ui-qa, cross-review, reviewer, testbench |
| `openai` | `gpt-5.6-luna` (variant high) | context-explorer, doc-writer |
| `xai` | `grok-4.6`, `grok-4.6-low/medium/high` (cùng id, khác effort) | worker* |
| `9router` | `ds/deepseek-v4-flash`, `ds/deepseek-v4-pro`, `cx/gpt-5.6-*`, `gcli/grok-4.6-*`, `ag/gemini-3.7-flash-high` | **chỉ luna-ops** dùng `9router/ds/deepseek-v4-flash` |

> `9router` = proxy OpenAI-compatible local `http://127.0.0.1:20128/v1` (`@ai-sdk/openai-compatible`).
> ⚠️ Port `20128` không chạy lúc khảo sát → luna-ops/OCR lỗi cho tới khi bật proxy.

### Model → agent (bảng đầy đủ)

| Agent | Mode | Model |
|---|---|---|
| forge | primary | `openai/gpt-5.6-sol` |
| matt | primary | `openai/gpt-5.6-sol` |
| worker | subagent | `xai/grok-4.6` |
| worker-low | subagent | `xai/grok-4.6-low` |
| worker-medium | subagent | `xai/grok-4.6-medium` |
| worker-high | subagent | `xai/grok-4.6-high` |
| brainstorm | subagent (ro) | `openai/gpt-5.6-sol (medium)` |
| context-explorer | subagent (ro) | `openai/gpt-5.6-luna` (high) |
| doc-writer | subagent | `openai/gpt-5.6-luna` (high) |
| ux-ui | subagent | `openai/gpt-5.6-sol (medium)` |
| luna-ops | subagent | `9router/ds/deepseek-v4-flash` |
| arbiter | subagent | `openai/gpt-5.6-sol (medium)` |
| cross-review | subagent | `openai/gpt-5.6-sol` |
| sentinel | subagent | `openai/gpt-5.6-sol (medium)` |
| ui-qa | subagent | `openai/gpt-5.6-sol` |
| reviewer | subagent (disabled) | `openai/gpt-5.6-sol (medium)` |
| testbench | subagent (retired) | `openai/gpt-5.6-sol (low)` |

---

## 3. RÀNG BUỘC — Khi nào xài cái nào

> Đây là phần cốt lõi bạn ghi nhớ: **khi nào dùng agent nào** và **khi nào test loại nào**.
> Nguồn chuẩn: `E:\config_harmess\workflows\routing.md`, `rules/working-principles.md`, `testing/README.md`, `agents/forge.md`.

### 3.1 Tiêu chí chọn agent (routing matrix)

| Tình huống | Agent | Model / Effort | Vì sao |
|---|---|---|---|
| Task ticketed, cần worktree, phân tầng planner/worker, multi-reviewer | **forge** (coordinator) | gpt-5.6-sol base | Orchestrate, không tự code |
| Idea → spec → implement → review 1 mạch, ticket markdown local, task nhỏ-vừa | **matt** | gpt-5.6-sol | Single trajectory matt-pocock |
| Codebase lạ, cần map symbol/flow trước khi làm | **context-explorer** | gpt-5.6-luna high | Read-only, mạnh |
| Requirement mơ hồ / kiến trúc trung bình-khó / risk | **brainstorm** | gpt-5.6-sol medium | Planning brain duy nhất |
| Requirement rõ, phân tích đơn giản | **brainstorm** | gpt-5.6-sol low | Tiết kiệm |
| Task quá lớn | **brainstorm** → **decompose** | medium | 1 brief/subtask, plan 1 subtask 1 lúc |
| Viết spec/ADR/doc dài | **doc-writer** | gpt-5.6-luna high | Long-form output |
| Implement trivial (1 file, ít coupling) | **worker** | xai/grok-4.6 | Rẻ nhất |
| Implement standard (vài file, spec rõ) | **worker-low** | xai/grok-4.6-low | |
| Implement moderate (multi-file, coupling vừa) | **worker-medium** | xai/grok-4.6-medium | |
| Implement hard/critical (security, money, data loss, refactor lớn) | **worker-high** | xai/grok-4.6-high | Không fallback |
| FE/UI design → brief | **ux-ui** | gpt-5.6-sol medium | Loads ui-ux-pro-max + impeccable |
| UI implement (từ brief ux-ui) | **worker-\*** | xai/grok-4.6-* | Effort theo độ khó UI |
| UI visual verify | **ui-qa** | gpt-5.6-sol | openchamber_web browser |
| Verdict độc lập + verify evidence | **arbiter** | gpt-5.6-sol medium | Fresh context, approve/request-changes/blocked |
| Chạm auth/secrets/PII/migration/untrusted input | **sentinel** | gpt-5.6-sol medium | **Bắt buộc**, không optional |
| Review PR/MR range (base→head pinned) | **cross-review** | gpt-5.6-sol | Read-only, policy-restricted |
| Git/docs/PR/worktree prep, evidence format | **luna-ops** | 9router/ds/deepseek-v4-flash | Mechanical, không merge/deploy |

### 3.2 Ràng buộc dispatch (không được vi phạm)

1. **Chọn worker effort độc lập với planner effort** — không ghép máy móc:
   - Sol medium plan → Grok low: analysis khó, patch nhỏ.
   - Sol low plan → Grok medium: requirement rõ, UI/test cơ học rộng.
   - Sol medium plan → mixed workers: mỗi task phân loại riêng.
2. **No fallback worker** — provider/worker fail = blocker (sau 1 retry cùng tier); **tuyệt đối không** thay model khác tự động.
3. **Concurrency cap:** dispatch **tuần tự** mặc định; song song tối đa **3 subagent**; không bao giờ bắn hết review/planning cùng lúc.
4. **Review on-demand, đúng 1 con/task** — chỉ dispatch agent review mà task cần; không dispatch tất cả.
5. **maker ≠ evaluator** — worker không tự certify; completion cần evidence + independent verdict.
6. **Non-trivial spec/plan cần human approval** trước khi dispatch worker.
7. **`testbench` retired, `reviewer` disabled** — worker tự self-check; arbiter verify evidence.
8. **Large task → decompose trước spec** — không bao giờ 1 plan khổng lồ cho cả task (loop plan-edit, đốt quota).
9. **Skill loading:** forge không load implementation skills; mỗi subagent load **1-2 skills, đúng lúc, on-demand** (xem mục 6).
10. **Emit Route notice** trước mọi dispatch:

```text
Route — Difficulty: <trivial|standard|moderate|hard|critical>
Planning: brainstorm / <low|medium>
Worker: grok-4.6 / <base|low|medium|high|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

### 3.3 Ràng buộc khi nào test cái nào (test selection)

Nguồn: `E:\config_harmess\testing\README.md` — **Verification ladder** (short-circuit, không phải pipeline):

| Rung | Khi nào chạy | Khi nào DỪNG |
|---|---|---|
| 1. Lint / typecheck | **Luôn** (rẻ nhất) | Không lint-clean → không chạy test |
| 2. Diff-scoped test | **Luôn khi change có behavior** — test nhỏ nhất liên quan change | Không behavior đổi → ghi `not-applicable`, **không bịa test** |
| 3. Integration | **Chỉ khi** change vượt module/boundary (DB, API, cross-service, shared contract) | Không vượt boundary → dừng |
| 4. Full suite | **Chỉ 1 lần**, tại release gate (pre-merge) | Không chạy mỗi commit/task |
| E2E / race / load / stress | Opt-in, có lý do cụ thể | Không default |

- Chạy tuần tự mặc định. Đạt rung nào → dừng, **không leo lên "cho đủ bộ"**.
- **Log là evidence** — đọc log trước khi chạy lại; fail = fix root cause, **không retry mù**.
- Quota là tài nguyên hữu hạn — retry phải có root cause.
- Không làm yếu test chỉ để CI xanh.
- UI: deterministic Playwright/a11y/component/E2E + browser evidence `ui-qa` (bổ sung, không thay source requirement).

---

## 4. Workflow & Flow

### 4.1 Task lifecycle (ticket → delivery)

```mermaid
flowchart TD
    A[Named ticket + acceptance] --> B[Clean base verify]
    B --> C[Branch: ticket/TICKET-slug]
    C --> D[Persistent worktree E:\worktrees]
    D --> E[brainstorm plan + scope]
    E --> G{Human gate}
    G -->|approved| M[worker: minimal impl + self-check evidence]
    M --> R[arbiter verdict + sentinel if risk]
    R --> H{Human merge/deploy decision}
```

Worktree: `python E:/config_harmess/tools/new-ticket-worktree.py --repo <path> --ticket APP-123 --title "..."` (có `--dry-run`).

### 4.2 Binary checklist + arbiter loop

1. Forge rút checklist pass/fail từ brief.
2. Worker implement + tự chạy verification → raw evidence (self-check ≠ certification).
3. Forge check từng item vs evidence.
4. All pass → **arbiter** verdict độc lập (verify evidence thật + phủ acceptance; chỉ re-run khi evidence mỏng/nghi ngờ).
5. Fail → feedback worker, **max 3 iterations**.
6. 3 lần fail → **blocker** + evidence, human quyết.
7. Arbiter trả `approve | request changes | blocked`.

### 4.3 UI/UX gate

```mermaid
flowchart LR
    M[ui-evidence-matrix: reference approved] --> U[ux-ui design brief]
    U --> W[worker-* implement]
    W --> Q[ui-qa verify: openchamber_web browser]
    Q --> V{matches reference?}
    V -->|yes| D[Done]
    V -->|no / no reference| B[proposal or blocked]
```

- Không reference approved → `proposal`/`blocked`; **không bịa "khớp design"**.
- `ui-qa` không nhập credential, không chạm payment/2FA/production.

### 4.4 Learning (feedback → lesson)

Raw review = untrusted → validate vs code/spec/test → fix → verify + verdict độc lập → **sanitized Learning Card** → human approval → lesson → optional Obsidian.
Prevention: regression test/CI > rule/config > reusable skill > accepted lesson > Obsidian.

---

## 5. Config files

| File/Dir | Vai trò |
|---|---|
| `opencode.json` | Providers (openai/xai/9router + model variants), default model, `agent.explorer` |
| `AGENTS.md` | Global instructions: agentmemory, Obsidian, forge routing, skill loading, GitHub routing |
| `agent/*.md` (17) | Định nghĩa agent loadable (frontmatter model/mode) |
| `commands/*.md` (11) | Slash commands: routing, task-lifecycle, ticket-to-worktree, learning, pr-review-learning, cross-pr-review, context-continuity, continuous-learning-usage, ui-ux-evidence, recall, remember |
| `skills/` | volt, ponytail, codebase-memory (+ junction targets ở ~/.opencode/skills) |
| `plugins/` (5) | agentmemory-capture.ts, agentpet.js, checkpoint.mjs, claude-mem.js, gk-hooks.js |
| `package.json` | `@opencode-ai/plugin` 1.14.x, `@warp-dot-dev/opencode-warp`, `superpowers` |
| `~/.local/share/opencode/auth.json` | OAuth/API keys (secret, không push git) |

**Slash command routing** chỉ là wrapper trỏ tới `E:\config_harmess\workflows\*` — nội dung chính nằm ở harness.

---

## 6. Skills & Repo cài skills

### Repo skills (các nơi opencode quét)
1. `~/.opencode/skills/` — 15 skill: `apple-design`, `banner-design`, `brand`, `design`, `design-system`, `emil-design-eng`, `harness`, `huly`, `impeccable`, `obsidian-skills`, `pick-ui-library`, `slides`, `ui-styling`, `ui-ux-pro-max`
2. `~/.config/opencode/skills/` — `volt/*` (aspnet-core, cloudflare, codeql, semgrep, sentry-nextjs-sdk, supabase-postgres...), `ponytail/`, `codebase-memory`
3. `~/.claude/skills/` — kepano obsidian-skills
4. `~/.agents/skills/` — `open-code-review` (OCR), `codebase-memory`
5. `.opencode/skills/` (per-project)

### Canonical `E:\config_harmess\skills\` (22)
`apple-design`, `arbiter-review`, `boring-guardrail`, `context-handoff`, `cross-pr-review`, `emil-design-eng`, `forge-fullstack`, `huly`, `humanizer`, `impeccable`, `luna-ops`, `matt-pocock`, `memory-governance`, `pick-ui-library`, `pr-review-learning`, `sentinel-risk`, `superpowers-adapter`, `testbench-evidence` (retired), `ticket-worktree`, `ui-qa-browser-use`, `worker-dispatch`, `writing-skills`.

> **Quan trọng:** opencode **không đọc `skills.paths` trong config** — chỉ quét các thư mục cố định trên.
> Skill trong `E:\config_harmess\skills` muốn discover → tạo **directory junction**:
> `C:\Users\trmin\.opencode\skills\<name>` → `E:\config_harmess\skills\<name>`.
> Khi thêm skill mới cần discover: tạo junction, đừng sửa `skills.paths`.

```powershell
New-Item -ItemType Junction -Path "$env:USERPROFILE\.opencode\skills\huly" -Target "E:\config_harmess\skills\huly"
```

### Skill loading policy (ràng buộc)
1. Load skill **chỉ khi bước cần nó tới** — không load 2+ skills trước, không batch.
2. **Tối đa 1-2 skills/session/subagent**; cần nhiều → delegate subagent (fresh context), không nhét hết vào primary.
3. Đọc file theo slices/grep, không dump cả file lớn.
4. Forge (coordinator) **không load implementation skills** (dead weight trên mọi dispatch turn).
5. Third-party skill: pin source+license, scan, review network/subprocess/env, cài tối thiểu.

---

## 7. Plugins

| Plugin | File | Chức năng |
|---|---|---|
| Agentmemory capture | `agentmemory-capture.ts` | Auto-capture session → server :3111; inject context + memory instructions vào system prompt |
| AgentPet | `agentpet.js` | Pet/tracking |
| Checkpoint | `checkpoint.mjs` | Shadow checkpoint trước write/patch/terminal |
| Claude-Mem | `claude-mem.js` | Memo/continuity |
| GK Hooks | `gk-hooks.js` | Hooks/gate |

**Agentmemory tools:** `memory_save`, `memory_recall`, `memory_smart_search`, `memory_sessions`, `memory_file_history`, `memory_lesson_save/recall`, `memory_governance_delete`, `memory_patterns`, `memory_consolidate`.
**Luật:** PM/review feedback → lưu lesson ngay (concepts 2-5 từ khóa, files, type=bug|pattern|preference; lesson tóm được **phòng tránh**).

---

## 8. MCP

| Server | State | Dùng |
|---|---|---|
| CodeGraph | local | Symbol/call graph, affected-test discovery (`codegraph init` sau owner approve) |
| Huly | qua skill `huly` | Ticket retrieval, writes cần confirm |
| Jira | DEFERRED | — |
| Browser Use | RETIRED (2026-08-18) | thay bằng `openchamber_web` |

---

## 9. GitHub routing (ràng buộc)

| Repo | SSH alias | gh CLI | Profile |
|---|---|---|---|
| `E:\Nexora_system\Nexora-Management-System` | `github-nexora` | `gh-nexora` | — |
| `E:\NTL-repo` | `github-ntl` | `gh-ntl` | `DinhNguyenNhatTung` |

- **Không** đổi user.name/user.email/SSH remote của 2 repo; **không** dùng `gh auth switch` (đổi global).

---

## 10. Lệnh kiểm tra nhanh

```bash
# Agent roster + model
Get-ChildItem "$env:USERPROFILE\.config\opencode\agent" -Filter *.md
Select-String -Path "$env:USERPROFILE\.config\opencode\agent\*.md" -Pattern '^model:'

# Sync canonical → live (chỉ file có frontmatter)
powershell -File E:\config_harmess\tools\sync-agents.ps1 -DryRun

# Validate harness
python E:/config_harmess/tools/validate-harness.py
cd E:/config_harmess && python -m unittest discover -s tests -v

# Services
Get-NetTCPConnection -State Listen | ? LocalPort -in 3111,3113,20128,57123
```

---

## 11. Lịch sử quyết định quan trọng

- **2026-08-21:** migrate agents từ 9router `cx/*` → **openai/gpt-5.6-\***; worker từ `gcli/grok-4.6-*` → **xai/grok-4.6-\***; **luna-ops giữ** `9router/ds/deepseek-v4-flash`.
- **2026-08-18:** xóa grok-variant agents (brainstorm-low/medium/high, context-explorer-grok...); xóa `agent-browser` skill (dùng `openchamber_web`); **Browser Use retired**.
- **2026-08-16:** testbench retired — worker self-check, arbiter verify.
- **2026-08-09:** gộp planning vào `brainstorm`; Terra removed; reviewer disabled (trùng arbiter).
- **2026-08-08:** bỏ numeric scoring → **binary checklist + arbiter loop**; xóa `brain-sol-high`.

---

## 12. Source-of-truth & phòng tránh sai lầm

- **`E:\config_harmess\agents\` = canonical (12 doc-contract rich + 5 loadable)**; **live `agent/*.md` = loadable trỏ tới canonical**.
- Slash command `routing.md` là **wrapper** — nội dung policy đầy đủ nằm ở `E:\config_harmess\workflows\routing.md`.
- Khi sync, đừng copy ngược live → harness cho 12 doc-contract (sẽ thay rich bằng stub).
- Sync đúng chiều: `tools/sync-agents.ps1` (harness → live, chỉ file frontmatter).
