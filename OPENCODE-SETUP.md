# OpenCode Setup — Kiến trúc, Workflow, Skills, Rules & Ràng buộc

> **Phạm vi:** tài liệu này chỉ nói về **OpenCode** (agent runtime, models, skills, rules, ràng buộc, testing).
> Toàn bộ máy (OpenChamber, memory, reinstall) xem [`REINSTALL-SETUP.md`](REINSTALL-SETUP.md).
> **Canonical source:** `E:\config_harmess` · **Live config:** `C:\Users\trmin\.config\opencode`
> Cập nhật: 2026-11-28.

---

## 1. Tổng quan kiến trúc

```mermaid
flowchart LR
    U[User] --> F{Forge - coordinator<br/>claude-sonnet-5-5 medium}
    F -->|context| CE[context-explorer<br/>claude-haiku-5-5 high]
    F -->|plan| BS[brainstorm-low / brainstorm<br/>claude-opus-5-5 low/medium]
    F -->|plan review| PR[plan-review<br/>claude-opus-5-5 high]
    F -->|docs| DW[doc-writer<br/>claude-haiku-5-5 high]
    F -->|implement| WK[worker-low/medium/high<br/>claude-sonnet-5-5 low/medium/high]
    F -->|design brief| UX[ux-ui<br/>claude-opus-5-5 medium]
    F -->|mechanical| AG[agentgit<br/>claude-haiku-5-5 low]
    F -->|verdict| AR[arbiter<br/>claude-opus-5-5 medium]
    F -->|security| SN[sentinel<br/>claude-opus-5-5 medium]
    F -->|PR range| CR[cross-review<br/>claude-opus-5-5]
    F -->|UI verify| UQ[ui-qa<br/>claude-opus-5-5 medium]
```

**Hai lớp agents:**
- **`primary`** (chạy trực tiếp trong TUI): `forge` (default, primary duy nhất).
- **`subagent`** (dispatch qua Task tool): mọi agent còn lại.

**Một nguồn duy nhất cho agent (2026-10-16):** `C:\Users\trmin\.config\opencode\agent` là **directory junction** trỏ tới `E:\config_harmess\agents`. Mỗi agent là một file `.md` có frontmatter (`model`/`variant`/`mode`/`permission`) + toàn bộ contract. Sửa ở `E:\config_harmess\agents\` là có hiệu lực (restart OpenCode). Không còn `sync-agents.ps1`, không còn dòng "Canonical contract". Khi cài lại máy: `New-Item -ItemType Junction -Path "$env:USERPROFILE\.config\opencode\agent" -Target "E:\config_harmess\agents"`.

**Skills cũng là junction (2026-10-20):** `C:\Users\trmin\.config\opencode\skills` → `E:\config_harmess\skills`. Thêm/sửa skill ở repo là có hiệu lực. Mọi skill trừ 6 skill ở `~/.opencode/skills` (xem mục 6) nằm trong repo (vendored) cùng file ghi nguồn, bản ghim và giấy phép, không còn clone ngoài repo. Khi cài lại máy: chạy `tools/install-opencode.ps1` (tạo junction và kiểm tra skill đã có đủ), hoặc `New-Item -ItemType Junction -Path "$env:USERPROFILE\.config\opencode\skills" -Target "E:\config_harmess\skills"`.

---

## 2. Providers & Models

Nguồn: `~/.config/opencode/opencode.json`.

| Provider | Model | Cách dùng |
|---|---|---|
| `claude-code` | `claude-sonnet-5-5` (`variant: medium`) | forge (lead trong OpenChamber), model mặc định |
| `claude-code` | `claude-sonnet-5-5` (`variant: low`/`medium`/`high`) | worker-low / worker-medium / worker-high |
| `claude-code` | `claude-opus-5-5` (`low`/`medium`/`high`/mặc định) | brainstorm-low, brainstorm, plan-review, arbiter, sentinel, ux-ui, cross-review, ui-qa |
| `claude-code` | `claude-haiku-5-5` (`high`/`low`) | context-explorer, doc-writer (high); agentgit (low) |

> `claude-code` = provider của plugin `@openchamber/opencode-claude`, chạy qua Claude CLI đã login (`claude`). Effort đặt bằng `variant:` trong frontmatter agent (low/medium/high/xhigh/max). Opus 5.5 đã là 1M mặc định (plugin 1.7.0), dùng id thường không có ``.

### Model → agent (bảng đầy đủ)

| Agent | Mode | Model | Vai trò |
|---|---|---|---|
| `forge` | primary | `claude-agent/sonnet` + `variant: medium` | Coordinator: intake, dispatch, binary checklist + arbiter loop |
| `brainstorm-low` | subagent (ro) | `claude-agent/opus` + `variant: low` | Planning task dễ |
| `brainstorm` | subagent (ro) | `claude-agent/opus` + `variant: medium` | Planning task vừa-khó, mơ hồ |
| `plan-review` | subagent (ro) | `claude-agent/opus` + `variant: high` | Review plan moderate+ với repo trước khi human duyệt |
| `context-explorer` | subagent (ro) | `claude-agent/haiku` + `variant: high` | Quick lookup (paths only) + deep context |
| `doc-writer` | subagent | `claude-agent/haiku` + `variant: high` | Specs, ADRs, docs |
| `worker-low` | subagent | `claude-agent/sonnet` + `variant: low` | Trivial/Standard |
| `worker-medium` | subagent | `claude-agent/sonnet` + `variant: medium` | Moderate |
| `worker-high` | subagent | `claude-agent/sonnet` + `variant: high` | Hard/Critical |
| `arbiter` | subagent | `claude-agent/opus` + `variant: medium` | Independent verdict + verify evidence (độc lập bằng quy trình, xem `agents/arbiter.md`) |
| `sentinel` | subagent | `claude-agent/opus` + `variant: medium` | Security review khi có risk trigger |
| `cross-review` | subagent | `claude-agent/opus` + `variant: medium` | Review PR/MR range pinned |
| `ux-ui` | subagent | `claude-agent/opus` + `variant: medium` | Design brief |
| `ui-qa` | subagent | `claude-agent/opus` + `variant: medium` | So app thật với Figma bằng số, trên Forge QA browser (`cdp_qa.py`) |
| `agentgit` | subagent | `claude-agent/haiku` + `variant: low` | Mechanical Git/docs/PR/worktree |

> Ngoài ra còn ~60 specialist agents trong `~/.opencode/agents/` (design-*, engineering-*, security-*, testing-*).

> Đã xoá (2026-10-16): `testbench`, `reviewer` (arbiter + worker self-check thay thế), `explorer` (trùng `context-explorer`). `luna-ops` đổi tên thành `agentgit`.

---

## 3. RÀNG BUỘC — Khi nào xài cái nào

> Đây là phần cốt lõi bạn ghi nhớ: **khi nào dùng agent nào** và **khi nào test loại nào**.
> Nguồn chuẩn: `E:\config_harmess\workflows\routing.md`, `rules/working-principles.md`, `testing/README.md`, `agents/forge.md`.

### 3.1 Tiêu chí chọn agent (routing matrix)

| Tình huống | Agent | Model / Effort | Vì sao |
|---|---|---|---|
| Task ticketed, cần worktree, phân tầng planner/worker, multi-reviewer | **forge** (coordinator) | claude-sonnet-5-5 medium | Orchestrate, không tự code |
| Chỉ cần biết file/symbol nằm ở đâu | **context-explorer** (`Quick lookup:`) | claude-haiku-5-5 high | Trả path, không phân tích |
| Codebase lạ, cần map flow/blast radius | **context-explorer** (deep) | claude-haiku-5-5 high | Read-only, codegraph first |
| Requirement rõ, phân tích đơn giản | **brainstorm-low** | claude-opus-5-5 low | Tiết kiệm |
| Requirement mơ hồ / kiến trúc vừa-khó / risk | **brainstorm** | claude-opus-5-5 medium | Planning đầy đủ |
| Task quá lớn | **brainstorm** → **decompose** | medium | 1 brief/subtask |
| Plan moderate+ trước khi human duyệt | **plan-review** | claude-opus-5-5 high | Soi plan với repo; `revise` → brainstorm sửa 1 vòng → human duyệt |
| Viết spec/ADR/doc dài | **doc-writer** | claude-haiku-5-5 high | Long-form output |
| Implement trivial/standard (vài file, spec rõ) | **worker-low** | claude-sonnet-5-5 low | |
| Implement moderate (multi-file, coupling vừa) | **worker-medium** | claude-sonnet-5-5 medium | |
| Implement hard/critical (security, money, data loss) | **worker-high** | claude-sonnet-5-5 high | Không fallback |
| FE/UI design → brief | **ux-ui** | claude-opus-5-5 medium | ui-ux-pro-max + impeccable |
| UI implement (từ brief ux-ui) | **worker-\*** | theo độ khó | |
| UI visual verify | **ui-qa** | claude-opus-5-5 medium | Forge QA browser (`cdp_qa.py`), không dùng `openchamber_web` |
| Verdict độc lập + verify evidence | **arbiter** | claude-opus-5-5 medium | Chỉ nhận brief + diff + evidence, không nhận lập luận của brainstorm |
| Chạm auth/secrets/PII/migration/untrusted input | **sentinel** | claude-opus-5-5 medium | **Bắt buộc** |
| Review PR/MR range (base→head pinned) | **cross-review** | claude-opus-5-5 | Read-only |
| Git/docs/PR/worktree prep, evidence format | **agentgit** | claude-haiku-5-5 low | Mechanical, không merge/deploy |

### 3.2 Ràng buộc dispatch (không được vi phạm)

1. **Chọn worker effort độc lập với planner effort** — không ghép máy móc:
   - Opus medium plan → worker low: analysis khó, patch nhỏ.
   - Opus low plan → worker medium: requirement rõ, UI/test cơ học rộng.
   - Opus medium plan → mixed workers: mỗi task phân loại riêng.
2. **No fallback worker** — provider/worker fail = blocker (sau 1 retry cùng tier); **tuyệt đối không** thay model khác tự động.
3. **Song song theo slice:** việc độc lập chia thành slice có file tách rời (`tools/split_check.py` kiểm), chạy theo đợt, tối đa **4** cùng lúc, tier nào cũng được; không bao giờ bắn hết review/planning cùng lúc.
4. **Review on-demand, đúng 1 con/task** — chỉ dispatch agent review mà task cần; không dispatch tất cả.
5. **maker ≠ evaluator** — worker không tự certify; completion cần evidence + independent verdict.
6. **Non-trivial spec/plan cần human approval** trước khi dispatch worker.
7. **Không có agent test riêng** — worker tự self-check; arbiter verify evidence.
8. **Large task → decompose trước spec** — không bao giờ 1 plan khổng lồ cho cả task (loop plan-edit, đốt quota).
9. **Skill loading:** forge không load implementation skills; mỗi subagent load **1-2 skills, đúng lúc, on-demand** (xem mục 6).
10. **Emit Route notice** trước mọi dispatch:

```text
Route - Difficulty: <trivial|standard|moderate|hard|critical>
Planning: <brainstorm-low|brainstorm|skipped (trivial fast path)|skipped (human supplied the plan)>
Worker: <worker-low (trivial/standard)|worker-medium (moderate)|worker-high (hard/critical)|not-dispatched>
Review: <arbiter|sentinel|cross-review|ui-qa|not-required>
```

### 3.3 Ràng buộc khi nào test cái nào (test selection)

Nguồn: `E:\config_harmess\testing\README.md` — **Verification ladder** (short-circuit, không phải pipeline):

| Rung | Khi nào chạy | Khi nào DỪNG |
|---|---|---|
| 1. Lint / typecheck | **Luôn** (rẻ nhất) | Không lint-clean → không chạy test |
| 2. Diff-scoped test | **Luôn khi change có behavior** — test nhỏ nhất liên quan change | Không behavior đổi → ghi `not-applicable`, **không bịa test** |
| 3. Integration | **Chỉ khi** change vượt module/boundary (DB, API, cross-service, shared contract) | Không vượt boundary → dừng |
| 4. Full suite | **Một lần mỗi vòng review**, do `tools/verify.py` chạy và ghi `.forge/checks.md` | Không chạy khi còn đang sửa; người review đọc bản ghi |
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
    W --> Q[ui-qa verify: Forge QA browser]
    Q --> V{matches reference?}
    V -->|yes| D[Done]
    V -->|no / no reference| B[proposal or blocked]
```

- Không reference approved → `proposal`/`blocked`; **không bịa "khớp design"**.
- `ui-qa` không nhập credential, không chạm payment/2FA/production.

### 4.4 Learning (feedback → lesson)

Raw review = untrusted → validate vs code/spec/test → fix → verify + verdict độc lập → test/rule/skill + **một bài học đã sanitized** lưu vào Hindsight (`retain`) → optional OpenChamber Note sau human approval.
Prevention: regression test/CI > rule/config > reusable skill > bài học trong Hindsight.

---

## 5. Config files

| File/Dir | Vai trò |
|---|---|
| `opencode.json` | MCP servers (codegraph, hindsight, figwright, miro), plugins, default model (agent Claude qua plugin claude-code; không khai báo `provider` riêng, không khai báo `default_agent`: chọn `forge` trong OpenChamber; khối `agent` JSON đã xoá) |
| `AGENTS.md` | Global instructions: Hindsight memory, forge routing, coding discipline, skill loading, GitHub routing |
| `agent/*.md` (15, junction) | Định nghĩa agent loadable (frontmatter model/mode) |
| `commands/*.md` (10) | Slash commands: routing, task-lifecycle, ticket-to-worktree, learning, cross-pr-review, context-continuity, continuous-learning-usage, ui-ux-evidence, recall, remember |
| `skills/` | Mọi skill harness và skill vendored, kèm `volt/` (bộ skill bên thứ ba) và file ghi nguồn `*.upstream.json` (discover qua junction `~/.config/opencode/skills`; xem mục 6) |
| `plugins/` (junction) | agentpet.js, gk-hooks.js, hindsight-memory.js |
| `package.json` | `@opencode-ai/plugin` 1.14.x, `@warp-dot-dev/opencode-warp`, `superpowers` |
| `~/.local/share/opencode/auth.json` | OAuth/API keys (secret, không push git) |

**Slash command routing** chỉ là wrapper trỏ tới `E:\config_harmess\workflows\*` — nội dung chính nằm ở harness.

---

## 6. Skills & Repo cài skills

### Skill nằm ở đâu
1. `E:\config_harmess\skills\` là nguồn duy nhất cho skill của harness và skill vendored (trừ 6 skill ở mục 4). OpenCode đọc qua junction `~/.config/opencode/skills` → `E:\config_harmess\skills` (quét đệ quy, nên cả `volt/<pack>/SKILL.md`).
2. Claude Code đọc `~/.claude/skills/`, nơi `python tools/sync_claude_code.py` tạo **một link cho mỗi skill** (thư mục con trực tiếp của `skills/` có `SKILL.md`), không link cả thư mục. Skill mới ở `skills/` phải chạy lại sync mới thấy trong Claude Code. `volt/` không có `SKILL.md` ở gốc nên sync không link các pack bên trong: pack volt chỉ dùng được trên OpenCode.
   `~/.claude/skills/synced/<id>/` giữ các skill đồng bộ theo tài khoản Claude (`pptx`, `docx`, `xlsx`, `pdf`, `skill-creator`, ...): chúng quay lại khi đăng nhập Claude, không do `tools/sync_claude_code.py` tạo và không nằm trong repo.
3. `.opencode/skills/` (per-project) vẫn được quét nếu project có.
4. `~/.opencode/skills/` (thư mục riêng của máy, **không** nằm trong repo) vẫn còn 6 skill sống: `banner-design`, `brand`, `design`, `design-system`, `slides`, `ui-styling` (phần còn lại của bộ ui-ux-pro-max; chính `ui-ux-pro-max` đã vendored vào `skills/`). Khi cài lại máy phải backup và chép lại thư mục này; đưa 6 skill đó vào repo là việc riêng. `~/.agents/skills` không còn dùng: `diagram-design` đã vendored.

> **Quan trọng:** opencode **không đọc `skills.paths` trong config**, chỉ quét các thư mục cố định ở trên. Skill mới đặt vào `E:\config_harmess\skills\<name>` là được discover qua junction.
> **Không** tạo thêm junction từng skill ở `~/.opencode/skills` (gây nạp trùng; 5 junction cũ đã gỡ 2026-10-23). Cài lại máy dùng `tools/install-opencode.ps1`.
> `pick-ui-library` có `disable-model-invocation: true` nên bị ẩn khỏi danh sách skill của model; `ux-ui` đọc thẳng file `SKILL.md` của nó.
> `design`, `brand`, `banner-design`, `ui-styling`, `design-system` (`~/.opencode/skills`) đặt `disable-model-invocation: true`; chỉ chạy khi gọi tay. Khi cập nhật bộ ui-ux-pro-max phải đặt lại dòng này.

### Canonical `E:\config_harmess\skills\`
Danh sách dưới đây phải khớp thư mục có `SKILL.md` ngay dưới `skills/` (test `tests/test_setup_docs.py` kiểm; thêm hay bỏ skill thì sửa cả đây).

<!-- skills:list:start -->
`apple-design`, `apple-hig-ios`, `boring-guardrail`, `codebase-harden-audit`, `context-handoff`, `contract-first-workflow`, `cross-pr-review`, `diagram-design`, `differential-review`, `emil-design-eng`, `forge-fullstack`, `grammar-checker-vi`, `huly`, `humanizer`, `humanizer-vi`, `impeccable`, `insecure-defaults`, `memory-governance`, `miro-code-explain-on-board`, `miro-code-review`, `miro-code-spec`, `pick-ui-library`, `playwright-project-setup`, `ponytail`, `ponytail-debt`, `ponytail-review`, `semgrep`, `sentinel-risk`, `session-retro`, `system-design-review`, `ticket-worktree`, `ui-qa-browser-use`, `ui-ux-pro-max`, `worker-dispatch`, `writing-skills`.
<!-- skills:list:end -->

Ngoài danh sách trên còn `skills/volt/` (bộ skill bên thứ ba, xem dưới) và các file ghi nguồn `skills/*.upstream.json`.

### Skill vendored: nguồn, bản ghim, giấy phép
Skill bên thứ ba được chép vào repo (không clone ngoài repo, không `.gitignore`). Mỗi nguồn có một file ghi lại repo gốc, bản ghim (commit SHA hoặc tag), kết quả quét (skillspector trước 13/12/2026, sau đó `ak skills audit`), thay đổi cục bộ và phần bỏ qua:

| File ghi nguồn | Skill |
|---|---|
| `skills/impeccable/UPSTREAM.json` | `impeccable` |
| `skills/ui-ux-pro-max.upstream.json` | `ui-ux-pro-max` |
| `skills/emilkowalski-skills.upstream.json` | `apple-design`, `emil-design-eng` (giấy phép MIT nằm trong từng thư mục `LICENSE`) |
| `skills/diagram-design.upstream.json` | `diagram-design` |
| `skills/ponytail.upstream.json` | `ponytail`, `ponytail-review`, `ponytail-debt` |
| `skills/humanizer.upstream.json` | `humanizer` |
| `skills/vietnamese-humanizer.upstream.json` | `humanizer-vi`, `grammar-checker-vi` |
| `skills/volt.upstream.json` | mọi pack trong `skills/volt/` (bản ghim, giấy phép, hash nội dung) |

5 skill bên thứ ba chưa có file ghi nguồn: `semgrep`, `pick-ui-library`, `miro-code-explain-on-board`, `miro-code-review`, `miro-code-spec`; các skill còn lại do harness tự viết hoặc đã có file ghi nguồn. Cập nhật một skill vendored: lấy đúng bản ghim mới, quét lại, rồi sửa file ghi nguồn của nó cùng lúc.

### Skill ngoài repo (superpowers)
`skills/external-skills.json` liệt kê skill không nằm trong repo: gói `superpowers` (dependency trong `opencode/package.json`, cài bằng `npm install` ở `~/.config/opencode`). Trạng thái: OpenCode `installed`, Claude Code `installed`. Danh sách lấy từ file đó: `brainstorming`, `writing-plans`, `using-git-worktrees`, `finishing-a-development-branch`, `verification-before-completion`, `requesting-code-review`, `test-driven-development`, `systematic-debugging`, `subagent-driven-development`, `executing-plans`. Claude Code dùng chung đúng bản đã cài cho OpenCode: `python tools/sync_claude_code.py --only skills` tạo một link trong `~/.claude/skills` cho từng skill, trỏ tới thư mục ghi ở `claude_code_skills_dir` (`~/.config/opencode/node_modules/superpowers/skills`), nên hai runtime luôn cùng một phiên bản. Nâng phiên bản: đổi bản ghim `superpowers` trong `opencode/package.json`, chạy `npm install` ở `~/.config/opencode`, rồi chạy lại lệnh sync. Chỉ 10 skill trong danh sách được link; phần còn lại của gói (kể cả `using-superpowers` và hook khởi động) không vào Claude Code.

### Bộ volt (`skills/volt/`)
Các pack bên thứ ba (auth0, trailofbits, vercel, hashicorp, supabase, sentry, ...). Mỗi pack là một thư mục chỉ chứa `SKILL.md`, được ghim trong `skills/volt.upstream.json` (repo gốc, commit SHA, giấy phép, hash nội dung) và đã quét, kết quả nằm trong `skills/volt.scan.md`. Pack chưa truy được nguồn hoặc thiếu giấy phép có `status: unresolved` và không được tải lại.
- Tải lại hoặc kiểm tra: `powershell -NoProfile -ExecutionPolicy Bypass -File E:\config_harmess\skills\volt\download-all.ps1` (thêm `-DryRun` để chỉ in kế hoạch). Script chỉ tải đúng commit đã ghim, kiểm hash sau khi tải, sai hash thì xoá bản tải dở và báo lỗi; chạy lại nhiều lần an toàn.
- `skills/volt/download-remaining.ps1` chỉ tải các pack còn thiếu, cùng quy tắc ghim.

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
| AgentPet | `agentpet.js` | Pet/tracking (routing trigger) |
| GK Hooks | `gk-hooks.js` | Chuyển sự kiện phiên sang GitKraken CLI |
| Hindsight | `hindsight-memory.js` | Recall đầu phiên, retain theo lô |

Plugin `claude-mem` đã tắt (2026-10-23): Hindsight là hệ nhớ duy nhất.

**Hindsight:** daemon `http://127.0.0.1:9177`, bank `pookchill`, LLM trích xuất = `claude-code` (Claude CLI login). Recall bằng `python E:/config_harmess/tools/recall.py --repo <repo> [--rules] "<câu hỏi>"`; `retain`, `reflect`, `sync_retain`, `list_memories`, `list_tags`, `create_mental_model`, ... qua MCP `hindsight` (`http://127.0.0.1:9177/mcp/pookchill/`).
**Routing:** tag `project:<tên chuẩn trong rules/project-tags.json>` cho project knowledge; không tag = global.
**Luật:** PM/review feedback → lưu lesson ngay bằng `retain`: tags `lesson`, `project:<repo>`, `type:<bug|pattern|preference|workflow>`; lesson tóm được **phòng tránh**.

---

## 8. MCP

Trạng thái và ranh giới từng server: [OPERATING-GUIDE mục 7](OPERATING-GUIDE.md#7-mcp-plugins-và-tooling); Huly dùng qua skill `huly` (local, runtime secrets, xác nhận trước ghi).

Policy: MCP = capability infra, không phải install-all catalog. Mỗi server cần manifest, source reviewed, least privilege, `mcp test` sau cài. Disable sampling cho untrusted server.

---

## 9. GitHub routing (ràng buộc)

| Repo | SSH alias | gh CLI | Profile |
|---|---|---|---|
| `E:\Nexora_system\Nexora-Management-System` | `github-nexora` | `gh-nexora` | — |

- **Không** đổi `user.name`/`user.email`/SSH remote local của repo này; **không** dùng `gh auth switch` (đổi global state) — dùng alias `gh-nexora` (bản `.cmd` cho PowerShell, bản bash cùng tên cho Git Bash trong `~/.local/bin`).

---

## 10. Lệnh kiểm tra nhanh

```bash
# Agent roster + model
Get-ChildItem "$env:USERPROFILE\.config\opencode\agent" -Filter *.md
Select-String -Path "$env:USERPROFILE\.config\opencode\agent\*.md" -Pattern '^model:'

# Agent dir phải là junction -> E:\config_harmess\agents
(Get-Item "$env:USERPROFILE\.config\opencode\agent").Target

# Validate harness
python E:/config_harmess/tools/validate-harness.py
cd E:/config_harmess && python -m unittest discover -s tests -v

# Services
Get-NetTCPConnection -State Listen | ? LocalPort -in 9177,57123
```

---

## 11. Lịch sử quyết định quan trọng

- **2026-11-28 (skill vendored):** skill bên thứ ba chuyển vào `skills/` kèm file ghi nguồn, bản ghim và giấy phép (impeccable, ui-ux-pro-max, apple-design, emil-design-eng, diagram-design, ponytail*, humanizer, humanizer-vi, grammar-checker-vi, volt); `skills/external-skills.json` ghi skill chỉ có trên OpenCode (superpowers); Claude Code link từng skill qua `tools/sync_claude_code.py`; `install-opencode.ps1` không còn clone ponytail; `~/.agents/skills` không còn dùng; `~/.opencode/skills` vẫn giữ 6 skill chưa vendored (banner-design, brand, design, design-system, slides, ui-styling).
- **2026-10-23:** `brainstorm`/`brainstorm-low` được research web, ghi nguồn trong `## Sources`; gỡ skill `codebase-memory` (3 bản), 5 junction trùng ở `~/.opencode/skills` và `ppt-master`; Figwright nối vào `ux-ui` (đọc Figma; vẽ chỉ khi human duyệt) và `ui-qa`; `doc-writer` dùng `humanizer` (EN), `grammar-checker-vi` + `humanizer-vi` (VI), `diagram-design`; `ux-ui` đọc DESIGN.md brand từ `E:\tools\awesome-design-md`; `~/.claude/settings.json` gỡ 5 hook `cbm-*`, tắt plugin `claude-mem` (backup `settings.json.bak-20261023`); `skills/ponytail` sparse-checkout loại `.openclaw/` để không nạp trùng 6 skill.
- **2026-10-21 (plan review + 1M):** thêm agent `plan-review` (`claude-opus-5-5[1m]` high) review plan moderate+ với repo trước khi human duyệt; `revise` → brainstorm sửa 1 vòng → human duyệt. Forge, worker-low/medium/high và model mặc định lên `claude-sonnet-5-5[1m]`. `claude-haiku-5-5` bản thường đã là 1M nên context-explorer, doc-writer, agentgit giữ nguyên id.
- **2026-10-20 (gỡ Hermes + 9router):** bỏ mọi tích hợp Hermes (ticket tool `--hermes-project`, verifier cross-review profile, integration agentpet-hermes, metadata `hermes:` trong skill, OPERATING-GUIDE viết lại theo OpenCode); bỏ 9router khỏi docs, tắt autostart và skill `harness` (oh-wrapper/orchestration.ps1); đồ gỡ ngoài repo đã xoá hẳn.
- **2026-10-20 (permission v2):** OpenCode v2 đổi tên tool `bash`→`shell`, `task`→`subagent` và bỏ qua key cũ trong frontmatter, nên các rule chặn shell/subagent trước đó không có hiệu lực. Đã đổi key; worker thêm `subagent: deny`. Pattern shell chỉ khớp lệnh bắt đầu bằng `git <subcommand>` (chạy với `workdir` của repo); `git -C <path>` không khớp.
- **2026-10-20 (sau review):** gỡ agent `matt` + skill `matt-pocock` (chỉ dùng forge); gỡ provider `openai`/`xai` và `agent.explorer` khỏi `opencode.json`; reviewer/forge bị `edit: deny`; routing docs cập nhật sang Claude.
- **2026-10-20:** chuyển toàn bộ agent Claude từ 9router `cc/*` sang provider `claude-code` (Claude CLI), effort qua `variant:`; worker* từ `xai/grok-4.7` sang `claude-sonnet-5-5`; gộp `worker` vào `worker-low` (worker-low/medium/high = low/medium/high); agentgit sang `claude-haiku-5-5` low; gỡ provider 9router khỏi `opencode.json`.
- **2026-10-16:** model sang Claude (9router `cc/*`) cho forge/brainstorm/review/context/docs, worker lên `grok-4.7`; xoá testbench/reviewer/explorer; `luna-ops` → `agentgit`; agent dir thành junction một nguồn.
- **2026-08-21:** migrate agents từ 9router `cx/*` → **openai/gpt-5.6-\***; worker từ `gcli/grok-4.6-*` → **xai/grok-4.6-\***; **luna-ops giữ** `9router/ds/deepseek-v4.1-flash`.
- **2026-08-18:** xóa grok-variant agents (brainstorm-low/medium/high, context-explorer-grok...); xóa `agent-browser` skill (dùng `openchamber_web`); **Browser Use retired**.
- **2026-08-16:** testbench retired — worker self-check, arbiter verify.
- **2026-08-09:** gộp planning vào `brainstorm`; Terra removed; reviewer disabled (trùng arbiter).
- **2026-08-08:** bỏ numeric scoring → **binary checklist + arbiter loop** (tối đa 3 vòng); xóa `brain-sol-high` (hard security/architecture escalate lên `sentinel` hoặc human); thêm `context-explorer`, `doc-writer`, `brainstorm`, `ux-ui`; `reviewer` disable 2026-08-09, xoá 2026-10-16.

---

## 12. Source-of-truth & phòng tránh sai lầm

- **Agent và skill:** xem mục 1 (junction, một nguồn duy nhất).
