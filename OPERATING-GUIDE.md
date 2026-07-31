# Forge Harness — Hướng Dẫn Vận Hành

> Canonical workflow/configuration repository: `E:\config_harmess`
> Runtime Hermes/OAuth/session history: `C:\Users\trmin\AppData\Local\hermes`
> Obsidian knowledge vault: `C:\Users\trmin\ObsidianMind`

## 1. Mục tiêu và ranh giới

Harness này là **nguồn sự thật có version control** cho cách làm việc. Nó không chứa code của sản phẩm, OAuth token, API key, transcript thô, hay secret.

```text
Huly/Jira ticket → brief → isolated worktree → plan/approval
→ implementation → deterministic evidence → independent review
→ human gate → lesson candidate → approved durable knowledge
```

Nguyên tắc: decision-first, evidence over assertion, boring is beautiful, ticket-first isolation.

## 2. Folder map

| Folder/file | Dùng để lưu | Không dùng để lưu |
|---|---|---|
| `agents/` | Vai trò, quyền hạn, boundaries của Forge, Luna, TestBench, Arbiter, Sentinel | Prompt task tạm thời, secrets |
| `skills/` | Quy trình tái sử dụng: ticket/worktree, dispatch, test, review, handoff, UI QA | Dữ liệu ticket/project cụ thể |
| `workflows/` | Thứ tự bắt buộc của lifecycle: worktree, routing, context, learning, UI evidence | Source code sản phẩm |
| `rules/` | Quy tắc không thương lượng: security, evidence, decision-first | Lesson chưa được duyệt |
| `templates/` | Mẫu brief, dispatch, verdict, handoff, lesson, UI evidence matrix | Artifact đã hoàn tất của một ticket |
| `mcp/` | Manifest/policy/provenance cho capability integrations | Token hoặc connection string |
| `tools/` | Script harness: validator, durable ticket worktree/session adapter, review-feedback capture/promote/retrieve, QA browser launcher, safe SkillSpector wrapper | Tool output dài hoặc package runtime |
| `memory/candidates/` | Lesson có evidence, đang chờ reviewer/owner duyệt | Kết luận suy đoán hoặc raw transcript |
| `memory/accepted/` | Lesson đã được duyệt, scoped và có owner/expiry | Global rule chưa có human approval |
| `memory/sessions/` | Handoff hẹp theo project/ticket giữa session/agent | Full chat transcript |
| `sources/` | Provenance, upstream references, legacy exports đã audit | Source package/runtime không được pin/audit |
| `plans/` | Blueprint/plan đã có decision context | Implementation log liên tục |
| `frontend/`, `backend/`, `testing/` | Index/guidance theo domain; mở rộng bằng policy/checklist dùng chung | App source code |
| `review/`, `security/` | Điều kiện khi nào escalation review/security chạy | Bypass/secret/security finding chưa xử lý |
| `.runtime/` | Isolated local tool runtime, hiện có Browser Use | Git-tracked canonical docs hoặc credentials |
| `backups/` | Hermes backup local trước thay đổi lớn | Git history |

Ngoài repository:

| Location | Mục đích |
|---|---|
| `E:\worktrees\<repo>\<TICKET>-<slug>` | Nơi maker thật sự viết code cho từng ticket, cô lập branch/worktree |
| `C:\Users\trmin\AppData\Local\hermes` | Hermes profile/config/runtime state; không hand-edit `config.yaml` |
| `C:\Users\trmin\ObsidianMind` | Knowledge base dài hạn, đọc được bởi người; không thay Git/evidence |

## 3. Agent roles và model routing

| Role/profile | Mục đích | Default model/effort | Không được làm |
|---|---|---|---|
| `Forge` / `default`, `forge` | Intake, discovery, spec, plan, routing, coordination | Sol / low | Tự certify maker đã done |
| `Luna Ops` / `luna-ops` | Markdown, ticket brief, worktree/branch, Git/PR prep, evidence format | Luna / low | Quyết định architecture/security hoặc mutate ticket chưa duyệt |
| Maker worker | Code trong worktree riêng sau approval | Grok 4.5; low/medium/high theo subtask | Final approval chính thay evaluator/reviewer |
| `TestBench` | Chuyển acceptance criteria thành test/evidence | Sol / low, escalate when needed | Implement production change mình đang chấm |
| `Arbiter` | Fresh-context review diff, regression, compatibility | Sol / medium | Implement hoặc approve không có evidence |
| `Sentinel` | Security review khi risk trigger | Sol / high | Auto-approve auth/payment/PII/infrastructure risk |
| `ui-qa` | Verify UI/UX với reference và isolated Browser Use | Sol / medium | Vào browser profile cá nhân, dùng credentials/2FA, đoán design intent |

Planner effort và worker effort **không map 1:1**. Forge có thể dùng reasoning cao cho risk/architecture nhưng dispatch một change nhỏ cho worker low; hoặc ngược lại.

## 4. Skills: dùng khi nào

| Skill | Khi dùng |
|---|---|
| `forge-fullstack` | Bắt đầu task full-stack không trivial |
| `ticket-worktree` | Named Huly/Jira ticket cần branch + worktree |
| `worker-dispatch` | Sau plan/approval, trước khi giao maker |
| `testbench-evidence` | Viết/chạy validation từ acceptance criteria |
| `arbiter-review` | Independent reviewer verdict |
| `sentinel-risk` | Auth, permission, PII, payment, migration, external input, infrastructure |
| `context-handoff` | Hard reset, pause dài, transfer agent/ticket |
| `memory-governance` | Promote lesson có evidence |
| `pr-review-learning` | Paste PR/MR review feedback → candidate có gate; promote có approver |
| `luna-ops` | Low-risk operations/documentation/Git preparation |
| `superpowers-adapter` | Discovery → executable plan → relevant TDD → fresh review |
| `boring-guardrail` | Check anti-overengineering/YAGNI |
| `ui-qa-browser-use` | UI có approved reference + screenshot/interaction evidence |

Canonical skills nằm tại `E:\config_harmess\skills\`. Chúng được link vào Hermes default và các role profiles. Mở session mới sau khi thêm/sửa skill để discovery sạch.

## 5. MCP và tools

| Capability | Scope | Cách dùng |
|---|---|---|
| CodeGraph MCP | Default + role profiles | Index project trước: `cd <repo> && codegraph init`; dùng để khám phá impact/code relationship |
| Browser Use MCP | **Chỉ `ui-qa`** | Browser control/screenshot qua dedicated QA Chromium CDP `127.0.0.1:9223` |
| Huly/Jira | Chưa active | Chỉ thêm read-only sau khi có workspace URL và credential mới đã rotate qua secure storage |
| RTK | Default Hermes runtime | Giảm token terminal output; raw failure evidence vẫn phải giữ |
| SkillSpector | `tools/skillspector-clean` | Scan skill/MCP source trước import; wrapper loại `PYTHONPATH` conflict |

MCP là capability có privilege, không phải marketplace cài tất cả. Mỗi MCP cần manifest, source/provenance, least privilege, sampling disabled khi không tin cậy, và `hermes mcp test <name>`.

## 6. Một ticket code: quy trình chuẩn

### A. Intake và worktree (durable Hermes session CWD)

1. Ghi ticket ID, title, URL, goal, acceptance criteria vào `templates/task-brief.md`.
2. Kiểm tra base checkout sạch.
3. Tạo **worktree ticket bền** (không dùng `hermes -w` cho lifecycle ticket):

```bash
python E:/config_harmess/tools/new-ticket-worktree.py \
  --repo <PATH-REPO> --ticket APP-123 --title "Short ticket title"
# Optional Hermes Project bind (activation only with --activate-project):
#   ... --hermes-project <slug>
#   ... --hermes-project <slug> --activate-project
# Preview only (no git/Hermes mutation):
#   ... --dry-run --hermes-project <slug>
```

Nó tạo / in metadata:

```text
branch:      ticket/app-123-short-ticket-title
worktree:    E:\worktrees\<repo>\APP-123-short-ticket-title
SESSION_CWD: same as worktree (mọi session Hermes của ticket dùng CWD này)
PROJECT:     <slug> nếu có --hermes-project
```

Mô hình: **một repo ≈ Hermes Project**; **một ticket/PR ≈ một worktree+branch bền**; **nhiều session chat** có thể share cùng worktree. `hermes -w` chỉ cho exploration tạm (path random dưới `<repo>/.worktrees/`, cleanup-oriented) — không thay ticket worktree.

`.forge/task.md` chỉ được ghi **sau** khi tool đã local-ignore `.forge/` (`info/exclude`); metadata harness không được vào PR theo mặc định.

4. Chỉ code trong `SESSION_CWD` in ra. Copy `templates/AGENTS.md` và task brief vào project/worktree khi cần. Xem `workflows/ticket-to-worktree.md`.

### B. Decision và approval

1. Forge phân loại difficulty **và** risk độc lập.
2. Viết spec/plan: behavior, contract/data, edge cases, verification, stop conditions.
3. Human/client approve với medium/large/risky work trước dispatch.

### C. Make → evaluate → review

1. Maker implement tối thiểu trong worktree.
2. TestBench chạy relevant unit/integration/E2E/lint/typecheck/build.
3. Arbiter review độc lập với diff + evidence.
4. Sentinel chỉ chạy khi risk triggers.
5. Không có check pass thì verdict là `fail`, `blocked`, hoặc `not-applicable` có lý do—không phải `done`.

### D. Handoff/compact

Trước `/clear`, ticket switch, hard reset hoặc transfer agent:

1. Tạo handoff từ `templates/session-handoff.md` vào `memory/sessions/<project>/<ticket>/`.
2. Ghi branch/worktree, changed paths, decisions, evidence, blockers, next atomic action.
3. Verify handoff file.
4. Dùng `/compact` cho normal continuation; chỉ hard reset sau handoff hợp lệ.

## 7. UI/UX: làm sao không cho AI đoán

Browser Use là **evidence collector**, không phải authority cho design intent.

### Input bắt buộc

Tạo file từ `templates/ui-evidence-matrix.md` và điền:

- Figma/frame URL, approved screenshot hoặc written visual spec;
- route, fixture/state, theme, locale, feature flags;
- viewport/breakpoints;
- visual, interaction, keyboard/focus, loading/error/empty-state criteria;
- screenshot/flow evidence cần giao.

Không có reference thì agent chỉ được trả `proposal` hoặc `blocked`, không được claim “khớp requirement”.

### Chạy UI QA

```bash
hermes profile use ui-qa
E:/config_harmess/tools/start-ui-qa-chrome
```

Mở **session Hermes mới** rồi đưa prompt có ticket, reference, URL local, state, viewport, acceptance matrix. Browser Use chỉ được kiểm tra local/staging route được duyệt trong dedicated QA browser; không dùng account thật, payment, password, 2FA hoặc browser profile cá nhân.

Bằng chứng cuối gồm: deterministic test/a11y/Playwright screenshot (nếu project có) + Browser Use screenshots/interactions + verdict độc lập của TestBench/Arbiter + human approval cho intentional design deviation.

Quay về profile chính:

```bash
hermes profile use default
```

## 8. Memory và Obsidian

Chi tiết cơ chế Hermes × Forge legacy × Obsidian và trạng thái automation hiện tại: [`memory/ARCHITECTURE.md`](memory/ARCHITECTURE.md).

### Memory trong harness

Không tự động biến mọi chat thành memory. **Push git không tạo lesson** — chỉ sau khi có review/fix evidence.

```text
Verified correction
  → memory/candidates/<lesson>.md
  → reviewer/owner + scope + expiry
  → memory/accepted/<lesson>.md hoặc project-local rule/test/skill
```

PR/MR review feedback (untrusted):

```text
Ticket intake → tools/retrieve-review-lessons.py (chỉ lesson relevant)
Structured JSON intake → tools/capture-review-feedback.py
  → memory/candidates/review-feedback/*.md (learning card + dedupe + reject secrets;
     date ISO-only, path confined)
  → tools/promote-review-lesson.py --approver … --fix-verification …
  → memory/accepted/ ; Obsidian/global (và scope=global / global_rule) chỉ với --human-approved
  → Obsidian write luôn dưới vault root; fail Obsidian = không để lại accepted
```

Lesson tốt phải là **learning card**: Context, Problem, Root cause, Solution, Verification, Lesson, Prevention + ticket/evidence, scope, owner, expiry, destination. Một test/rule/skill thường tốt hơn free-form memory. Chi tiết: `workflows/pr-review-learning.md`, skill `pr-review-learning`.

### ObsidianMind

Vault hiện có tại `C:\Users\trmin\ObsidianMind` (environment variable `OBSIDIAN_VAULT_PATH` hiện chưa được set). **No automatic vault write** is enabled by this guide or ticket. Obsidian là nơi lưu knowledge dài hạn, decision narrative, hệ thống/mental model và link đến artifact—không thay source code Git hay test output. Raw review và secret không được coi là nội dung publication.

Nên lưu vào Obsidian:

- Architecture decisions đã stable và rationale;
- Lesson đã approved / pattern cross-project;
- Project map, glossary, operational runbook;
- Link đến ticket, PR, worktree artifact, test evidence.

Không nên lưu vào Obsidian:

- Secrets, OAuth/API key;
- Raw transcript/session dump;
- Lesson chưa review;
- State tạm thời mà ticket/worktree/handoff đã sở hữu.

Luồng khuyến nghị:

```text
Ticket/worktree evidence → lesson candidate trong harness
→ reviewer/human approve → accepted lesson
→ concise evergreen note/link trong ObsidianMind (nếu cross-project)
```

## 9. File “Forge Memory System — Cơ Chế Ghi Lesson & Evolution” ở đâu?

File **không mất**. Nó đã được chuyển khỏi root vào:

```text
E:\config_harmess\sources\legacy\forge-memory-system-2026-07-30.md
```

Đây là **legacy export** của hệ hook Claude cũ (`~/.claude/...`), không phải runtime Hermes đang hoạt động. Nó mô tả auto-extraction bằng Node hooks. Harness hiện tại chủ động **không bật auto-promote/auto-memory**: lesson phải đi qua `memory/candidates/` → evidence/review → `memory/accepted/`. Quyết định này ngăn suy đoán hoặc noisy transcript biến thành global rule.

Nếu sau này muốn migrate từng phần từ hệ cũ, hãy đưa từng hook/script qua review độc lập, pin source, test trên non-production profile, rồi mới bật theo phase.

## 10. Health checks và maintenance

```bash
# Validate canonical docs, skill frontmatter, secret-pattern scan
python E:/config_harmess/tools/validate-harness.py

# Scan canonical skills before import/after material change
env -u PYTHONPATH E:/config_harmess/tools/skillspector-clean scan E:/config_harmess/skills --recursive --no-llm

# Verify MCP in active profile
hermes mcp list
hermes mcp test codegraph

# Browser Use only after: hermes profile use ui-qa
hermes mcp test browser-use
```

Use `git status`, review diffs, validate and commit canonical documentation changes. Runtime folders (`.runtime/`, backups, secrets) are Git-ignored by design.
