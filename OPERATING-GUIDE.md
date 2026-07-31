# Forge Harness — Hướng Dẫn Vận Hành

> Canonical workflow/configuration repository: `E:\config_harmess`
> Runtime Hermes/OAuth/session history: `C:\Users\trmin\AppData\Local\hermes`
> Obsidian knowledge vault: `C:\Users\trmin\ObsidianMind`

## 1. Mục tiêu và ranh giới

Harness này là **nguồn sự thật có version control** cho cách làm việc. Nó không chứa code của sản phẩm, OAuth token, API key, transcript thô, raw review, hay secret.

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
| `memory/candidates/` | Lesson có evidence, đang chờ reviewer/owner duyệt | Kết luận suy đoán hoặc raw transcript/raw review |
| `memory/accepted/` | Lesson đã được duyệt, scoped và có owner/expiry | Global rule chưa có human approval |
| `memory/sessions/` | Handoff hẹp theo project/ticket giữa session/agent | Full chat transcript |
| `plans/` | Blueprint/plan đã có decision context | Implementation log liên tục |
| `.runtime/` | Isolated local tool runtime | Git-tracked canonical docs hoặc credentials |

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
| `luna-ops` | Low-risk operations/documentation/Git preparation |
| `superpowers-adapter` | Discovery → executable plan → relevant TDD → fresh review |
| `boring-guardrail` | Check anti-overengineering/YAGNI |
| `ui-qa-browser-use` | UI có approved reference + screenshot/interaction evidence |

Canonical skills nằm tại `E:\config_harmess\skills\`. Mở session mới sau khi thêm/sửa skill để discovery sạch.

## 5. MCP và tools

MCP là capability có privilege, không phải marketplace cài tất cả. Mỗi MCP cần manifest, source/provenance, least privilege, sampling disabled khi không tin cậy, và `hermes mcp test <name>`.

## 6. Một ticket code: quy trình chuẩn

### A. Intake và worktree

1. Ghi ticket ID, title, URL, goal, acceptance criteria vào `templates/task-brief.md`.
2. Kiểm tra base checkout sạch.
3. Tạo worktree:

```bash
python E:/config_harmess/tools/new-ticket-worktree.py \
  --repo <PATH-REPO> --ticket APP-123 --title "Short ticket title"
```

4. Chỉ code trong worktree in ra.

### B. Decision và approval

1. Forge phân loại difficulty **và** risk độc lập.
2. Viết spec/plan: behavior, contract/data, edge cases, verification, stop conditions.
3. Human/client approve với medium/large/risky work trước dispatch.

### C. Make → evaluate → review

1. Maker implement tối thiểu trong worktree.
2. TestBench chạy relevant unit/integration/E2E/lint/typecheck/build.
3. Arbiter review độc lập với diff + evidence.
4. Sentinel chỉ chạy khi risk triggers.
5. Worker không phải final authority.

### D. Continuity, compact và handoff

- Normal continuation: dùng `/compact`, ưu tiên `/compact --preview` rồi `/compact here 3`; không `/clear` sau ordinary compact.
- Focused cleanup: dùng `/compact <focus>` để giữ scope, decision, branch/HEAD, evidence, blocker và next action.
- Hard reset/pause/transfer khi ticket chưa xong: tạo và verify durable handoff **before `/clear`**.
- Recovery code: inspect `/rollback diff <N>`, restore khi phù hợp, rồi verify Git state và run targeted test.
- Đọc [`workflows/context-continuity.md`](workflows/context-continuity.md) để xem boundary đầy đủ.

## 7. Memory và Obsidian

### Raw review không phải knowledge

Khi bạn paste feedback/review chéo vào Hermes, nội dung đó là **untrusted** session input. Nó không được tự động ghi vào memory, accepted lesson hoặc Obsidian.

```text
raw review
→ validate/reproduce against code, spec and tests
→ fix
→ deterministic verification + independent verdict
→ sanitized Learning Card candidate
→ human approval
→ project prevention or accepted lesson
→ optional concise Obsidian publication if cross-project
```

Human approval là approval cho **sanitized** Learning Card có `Context`, `Problem`, `Root cause`, `Solution`, `Verification`, `Lesson`, `Prevention`—not raw review.

### ObsidianMind

Vault có tại `C:\Users\trmin\ObsidianMind`, nhưng runtime provider/automatic indexing/write chưa được coi là active chỉ vì guide này. **No automatic vault write** is enabled by this guide or this ticket. Obsidian là publication layer, không thay source code Git hay test output.

Nên lưu: approved architecture rationale, reusable cross-project lesson, project map/runbook và link evidence.

Không nên lưu: secrets, OAuth/API key, raw transcript, raw review, unreviewed lesson, temporary ticket state.

## 8. Health checks

```bash
python E:/config_harmess/tools/validate-harness.py
env -u PYTHONPATH E:/config_harmess/tools/skillspector-clean scan E:/config_harmess/skills --recursive --no-llm
hermes mcp list
```

Use `git status`, review diffs, validate and commit canonical documentation changes. Runtime folders (`.runtime/`, backups, secrets) are Git-ignored by design.
