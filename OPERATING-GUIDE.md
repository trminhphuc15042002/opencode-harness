# Forge Harness — Hướng Dẫn Vận Hành

> **Mục đích:** đây là runbook tiếng Việt để sau một thời gian không dùng, có thể nhìn lại và biết harness này có gì, cái gì đang chạy, dùng flow nào, và điều gì **không** được tự ý bật.
>
> **Canonical repository:** `E:\config_harmess`
> **Ticket worktrees:** `E:\worktrees\<repository>\<TICKET>-<slug>`
> **Hermes runtime/profile state:** `C:\Users\trmin\AppData\Local\hermes`
> **Known Obsidian vault:** `C:\Users\trmin\ObsidianMind`

---

## 1. Cách đọc guide và trạng thái triển khai

Guide này tách rõ **Git truth** (versioned, ổn định theo commit) và **runtime snapshot** (có thể đổi sau một lệnh/profile/model). Đừng dùng snapshot cũ làm bằng chứng cho trạng thái hiện tại; hãy chạy các lệnh read-only trong [cookbook](#14-git-bash-cookbook-an-toàn).

| Nhãn | Nghĩa chính xác | Có thể coi là active? |
|---|---|---|
| **MAIN — đang có trên `main`** | Có trong branch canonical hiện tại; vẫn cần kiểm tra config/runtime nếu nói về capability runtime. | Có trong Git, chưa tự suy ra runtime. |
| **RUNTIME-SNAPSHOT** | Đã quan sát từ Hermes CLI trong lúc soạn guide. | Chỉ đúng tại lúc kiểm tra/profile tương ứng. |
| **READY/UNMERGED — đã có evidence nhưng chưa merge/chưa kích hoạt** | Nằm ở ticket branch riêng, có thể đã được review/test. | **Không.** Không được gọi skill/agent/capability đó là active trên `main`. |
| **INTEGRATION-CANDIDATE — có trong HARNESS-5, chưa trên `main`** | Đã được merge vào branch tích hợp cô lập, đang chờ fresh evidence/review và human decision. | Có trong Git candidate; vẫn **không** tự suy ra runtime activation. |
| **DEFERRED** | Có policy hoặc ý tưởng, chưa có connector/capability chạy. | Không. |
| **OPTIONAL** | Có thể dùng sau human gate và kiểm tra riêng. | Không mặc định. |

### Snapshot provenance

- Git `main` baseline trước HARNESS-5: `9a232c5`; trạng thái phần 2 phản ánh sau human-approved HARNESS-5 integration.
- Runtime snapshot quan sát: **2026-07-31 11:11:06 SEAST**.
- Session đang viết guide có thể chọn model/provider khác profile default; kiểm tra `/status` trong chat hoặc `hermes profile list` trong shell trước khi kết luận.
- Giá trị credential bị Hermes redaction; guide này cố ý không chứa `.env`, auth store, token, key, cookie, connection string hay output có secret.

### Bản đồ mental model

```mermaid
mindmap
  root((Forge Harness))
    Git truth
      main
      ticket branch
      persistent worktree
      evidence and review
    Hermes runtime
      profiles and models
      toolsets
      MCP and plugins
      sessions and checkpoints
    Delivery
      ticket brief
      Sol plan
      maker
      maker self-check
      Arbiter Sentinel
      human gate
    Durable knowledge
      candidate lesson
      accepted prevention
      optional Obsidian publication
```

### Source of truth: ai sở hữu cái gì?

| Nơi | Sở hữu | Không thay thế |
|---|---|---|
| Huly/Jira | Requirement, owner, priority, status | Git evidence hoặc code history |
| Product repository | Source code, project ADR, project `AGENTS.md`, CI/test evidence | Harness-wide policy |
| `E:\config_harmess` | Reusable rules, workflows, templates, harness tooling | Product source code |
| Hermes state | Profile config, OAuth, sessions, local runtime metadata | Git truth hoặc approved engineering lesson |
| ObsidianMind | Evergreen human-readable map/rationale/approved cross-project knowledge | Git, ticket, test output, raw review |

```mermaid
flowchart LR
    T[Huly/Jira ticket] --> B[Ticket brief]
    B --> W[Persistent branch + worktree]
    W --> P[Sol discovery / plan]
    P --> G{Required human gate}
    G -->|approved| M[Maker: minimal implementation]
    M --> E[Deterministic evidence]
    E --> R[Independent Arbiter / Sentinel by risk]
    R --> H{Human merge or deploy decision}
    H --> L[Evidence-backed lesson candidate]
    L --> O[Optional approved Obsidian publication]
```

---

## 2. Trạng thái Git: main, ticket branches và thứ tự hợp nhất

### MAIN — đang có trên `main`

`main` hiện chứa baseline `9a232c5` cùng HARNESS-1/2/3/4 đã được human-approved qua HARNESS-5: review-learning security tooling, continuity guidance, cross-review workflow và runbook này. Git presence vẫn không tự suy ra profile/skill/plugin/MCP/Obsidian runtime activation.

### MAIN — integrated by HARNESS-5

| Ticket | Pinned tip | Trạng thái Git trên `main` | Gate còn lại |
|---|---:|---|---|
| HARNESS-1 | `5fcca56` | Integrated: review-feedback Learning Card tooling/security gates. | Historical TestBench capacity blocker accepted by named human decision; runtime actions remain separate. |
| HARNESS-2 | `c043f46` | Integrated: `/compact`, handoff, rollback/Git và publication boundary. | Runtime activation is not implied. |
| HARNESS-3 | `6b63513` | Integrated: working principles và local read-only cross-review. | Profile skill discovery/activation remains a separate gate. |
| HARNESS-4 | `ea21047` | Integrated: comprehensive Vietnamese operator guide và contract test. | Keep runtime snapshot claims verified when used. |

**Quan trọng:** H1/H2 guide conflict và H4 guide reconciliation đã được resolved trong HARNESS-5 before the human-approved main integration. Không thay runtime activation, và không tự cho phép remote write.

---

## 3. Cấu trúc thư mục và file canonical

### Bên trong `E:\config_harmess`

| Path | Dùng khi nào | Không được bỏ vào |
|---|---|---|
| [`README.md`](README.md) | Entry point ngắn, source-of-truth map. | Runtime credential/config dump. |
| [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md) | Runbook này: bản đồ, status, cookbook và safety boundary. | Raw chat/review hoặc secret. |
| [`rules/`](rules/core.md) | Quy tắc compact, security, evidence, completion. Xem [core](rules/core.md), [security](rules/security.md). | Ticket state tạm thời. |
| [`workflows/`](workflows/task-lifecycle.md) | Trình tự delivery/review/learning/UI QA/continuity. | Product implementation. |
| [`templates/`](templates/task-brief.md) | Task brief, handoff, dispatch, verdict, UI evidence matrix, lesson candidate. | Artifact hoàn tất của ticket khác. |
| [`agents/`](agents/forge.md) | Role contract của Forge, Luna, TestBench (retired), Arbiter, Sentinel. | Prompt temporary hoặc secrets. |
| [`skills/`](skills/forge-fullstack/SKILL.md) | Quy trình tái sử dụng, có YAML frontmatter. | Data dự án/ticket cụ thể. |
| [`mcp/`](mcp/README.md) | Policy, source/provenance và boundary của MCP. | Token/URL credential. |
| [`tools/`](tools/validate-harness.py) | Script validation/worktree/QA/SkillSpector wrapper. | Package runtime hoặc output debug lớn. |
| [`memory/`](memory/README.md) | Candidate/accepted lesson và ticket handoff; xem [architecture](memory/ARCHITECTURE.md). | Full transcript, credential, raw review. |
| [`obsidian/README.md`](obsidian/README.md) | Publication boundary cho Obsidian. | Vault content thật hoặc automation claim. |
| [`plans/`](plans) | Blueprint, ticket brief, implementation plan versioned. | Infinite execution log. |
| [`sources/`](sources) | Legacy export/provenance đã audit. | Dependency chưa pin/audit. |
| `.runtime/` | Local isolated runtime, hiện có Browser Use. Git-ignored. | Canonical docs/credential. |
| `backups/` | Local backup artifact trước thay đổi lớn. | Thay thế Git history. |

### Ngoài repository

| Location | Vai trò |
|---|---|
| `E:\worktrees\<repo>\<TICKET>-<slug>` | Nơi maker thực sự thay đổi code; một ticket/PR có branch + worktree bền. |
| `C:\Users\trmin\AppData\Local\hermes` | Hermes config/profile/session/auth/runtime. Không hand-edit `config.yaml`; dùng Hermes CLI sau human decision. |
| `C:\Users\trmin\ObsidianMind` | Vault đọc bởi người cho knowledge cross-project; chưa là runtime database. |

### Quy ước local metadata

- `.hermes/`: runtime/planning metadata local, không đưa vào ticket PR.
- `.forge/`: ticket-session metadata/handoff local, không đưa vào ticket PR.
- Hai path này được ignore local; vẫn chạy `git status` trước mỗi commit để kiểm tra.

---

## 4. Cấu hình Hermes đã xác minh

> **RUNTIME-SNAPSHOT:** các giá trị dưới được đọc từ Hermes CLI. “Có config” không đồng nghĩa mọi profile/gateway/capability downstream đang khả dụng.

### Guardrail chung

| Key | Giá trị quan sát | Ý nghĩa vận hành |
|---|---:|---|
| `security.redact_secrets` | bật (CLI che giá trị) | Tránh in secret trong output, không thay thế việc không ghi secret vào Markdown/Git/chat. |
| `delegation.max_concurrent_children` | `3` | Tối đa 3 child delegation song song. |
| `delegation.max_spawn_depth` | `1` | Child không tiếp tục tạo hierarchy agent nhiều tầng. |

### Context compression

| Key | Giá trị | Ý nghĩa |
|---|---:|---|
| `compression.enabled` | `true` | Cho phép compaction. |
| `compression.in_place` | `true` | `/compact` tiếp tục cùng session ID bằng rolling summary. |
| `compression.threshold` | `0.5` | Ngưỡng kích hoạt theo runtime. |
| `compression.target_ratio` | `0.2` | Mục tiêu nén. |
| `compression.protect_first_n` | `3` | Bảo vệ phần đầu lịch sử theo config. |
| `compression.protect_last_n` | `20` | Bảo vệ recent tail theo config. |

### Filesystem checkpoints

| Key | Giá trị | Ý nghĩa |
|---|---:|---|
| `checkpoints.enabled` | `true` | Hermes tạo shadow checkpoint trước file-write/patch/terminal phù hợp. |
| `checkpoints.max_snapshots` | `50` | Giới hạn snapshot. |
| `checkpoints.max_total_size_mb` | `500` | Ngân sách storage checkpoint. |
| `checkpoints.retention_days` | `7` | Thời gian retention. |

### Đọc config an toàn

```bash
# Chỉ đọc trạng thái; không lộ giá trị credential.
hermes config check
hermes config get compression.enabled
hermes config get compression.in_place
hermes config get compression.threshold
hermes config get checkpoints.enabled
hermes checkpoints status
```

> Khi cần đổi config: đọc [Hermes official docs](https://hermes-agent.nousresearch.com/docs) và dùng `hermes config set <key> <value>` **sau** khi phạm vi/risk được owner duyệt. Không sửa YAML runtime bằng tay, không đưa secret vào file harness.

---

## 5. Roles, profiles và model routing

### RUNTIME-SNAPSHOT: profiles có mặt

| Profile | Model hiển thị bởi `hermes profile list` | Vai trò được giao | Boundary |
|---|---|---|---|
| `default` | `grok-4.5` | Chat default; không phải final authority cho ticket worker. | Không suy ra provider/OAuth từ tên model. |
| `forge` | `gpt-5.6-sol` | Intake, discovery, spec, plan, orchestration. | Forge không tự certify implementation. |
| `matt` | `gpt-5.6-sol` | Primary agent chạy workflow matt-pocock (triage → grill-with-docs → spec → tickets → implement → code-review), local markdown tickets, code qua `worker*grok`. | Không tự certify implementation; không mutation ngoài human gate. |
| `luna-ops` | `gpt-5.6-luna` | Low-risk docs/Git/ticket/evidence formatting. | Không tự quyết architecture/security/merge. |
| `testbench` | `gpt-5.6-sol` | **RETIRED (2026-08-16)** — worker self-checks; arbiter verifies evidence. | Không dispatch nữa. |
| `arbiter` | `gpt-5.6-sol` | Fresh-context diff/reliability review. | Không implement output mình phê. |
| `cross-review` | `gpt-5.6-sol` (`openai-codex`) | Policy-restricted review chéo local PR/MR của maker khác bằng range Git đã pin. | Configuration-isolated, không phải OS sandbox; không execute reviewed code hoặc remote comment/approve/merge/push. |
| `sentinel` | `gpt-5.6-sol` | Security review khi có risk trigger. | Không auto-approve sensitive change. |
| `ui-qa` | `gpt-5.6-sol` | UI/UX evidence với browser cô lập. | Không vào browser profile cá nhân/credential/2FA. |

Gateway hiển thị `stopped` trong snapshot chỉ nói rằng gateway không chạy lúc kiểm tra; profile tồn tại không chứng minh gateway đang chạy hoặc capability đã enabled.

### Routing rule

1. **Sol/Forge** cho ambiguity, architecture, risk, acceptance plan; **Matt** cho workflow matt-pocock một-trajectory (local markdown tickets).
2. **Grok maker** cho implementation sau plan/gate; effort dựa trên coupling/debug/test burden, không map máy móc với planner effort.
3. **Luna Ops** (`ds/deepseek-v4-flash`) cho durable low-risk Markdown, brief, Git prep, evidence formatting.
4. Worker tự chạy evidence (self-check tests/lint/typecheck/build); **Arbiter** review và xác minh evidence; **Sentinel** bắt buộc khi chạm auth/permission/payment/PII/migration/untrusted input/command execution/public API/infra hoặc rollback khó. TestBench retired — không còn dispatch riêng.
5. `maker ≠ evaluator`: maker không bao giờ là completion authority.

Xem role source: [Forge](agents/forge.md), [Luna](agents/luna-ops.md), [TestBench](agents/testbench.md) (retired), [Arbiter](agents/arbiter.md), [Sentinel](agents/sentinel.md), [routing policy](workflows/routing.md).

---

## 6. Skills

### MAIN — canonical skills versioned trong harness

| Skill | Dùng khi | Output/gate chính |
|---|---|---|
| [`forge-fullstack`](skills/forge-fullstack/SKILL.md) | Task full-stack/ticket không trivial. | Ticket brief, plan, evaluator/reviewer evidence. |
| [`ticket-worktree`](skills/ticket-worktree/SKILL.md) | Bắt đầu Huly/Jira ticket có branch/worktree. | Base sạch, worktree bền và path rõ. |
| [`worker-dispatch`](skills/worker-dispatch/SKILL.md) | Giao subtask implementation đã approved. | Scope/verification/stop conditions cho worker. |
| [`testbench-evidence`](skills/testbench-evidence/SKILL.md) | **RETIRED** — worker self-check; arbiter xác minh. | File giữ để tham chiếu. |
| [`arbiter-review`](skills/arbiter-review/SKILL.md) | Review độc lập diff/evidence. | `approve`, `request changes`, hoặc `blocked`. |
| [`sentinel-risk`](skills/sentinel-risk/SKILL.md) | Bề mặt security-sensitive. | Risk severity/remediation/accepted risk. |
| [`context-handoff`](skills/context-handoff/SKILL.md) | Hard reset, pause dài, ticket transfer. | Sanitized handoff có evidence/next action. |
| [`memory-governance`](skills/memory-governance/SKILL.md) | Đề xuất lesson từ correction đã verify. | Prevention artefact, scope, owner/expiry. |
| [`luna-ops`](skills/luna-ops/SKILL.md) | Docs/Git/ticket thao tác ít rủi ro. | Bằng chứng chuẩn, không merge/deploy. |
| [`superpowers-adapter`](skills/superpowers-adapter/SKILL.md) | Discovery → plan → focused TDD → fresh review. | Minimal, test-first khi có behavior code. |
| [`impeccable`](skills/impeccable/SKILL.md) | FE/UI design: shape, critique, audit, polish, typeset, live iteration (vendored, Apache-2.0). | Chỉ khi task FE/UI; cwd ở project, `node <skill-base>/scripts/context.mjs` để load context. |
| `matt-pocock/*` (22 skills) | Workflow matt: triage, grill-with-docs, to-spec, to-tickets, implement, tdd, code-review, wayfinder, ... (vendored, MIT). | Chỉ agent `matt`; code đi qua `worker*grok`, không viết inline. |
| [`boring-guardrail`](skills/boring-guardrail/SKILL.md) | Check YAGNI/overengineering. | Giải pháp nhỏ, reversible. |
| [`ui-qa-browser-use`](skills/ui-qa-browser-use/SKILL.md) | UI có approved reference/matrix. | UI evidence, không đoán design intent. |

### MAIN skills with separate runtime activation

| Branch | Skill | Trạng thái |
|---|---|---|
| HARNESS-1 | `pr-review-learning` | Có trên `main`; Git presence không thay runtime skill discovery/activation. |
| HARNESS-3 | `cross-pr-review`, `writing-skills` | Có trên `main`; `cross-pr-review` được HARNESS-6 activate riêng cho profile `cross-review`, không activate global. |

### Dùng skill trong Hermes

```bash
# Liệt kê skill mà active profile có thể discover.
hermes skills list --enabled-only

# Kiểm tra source local/hub mà không thay đổi gì.
hermes skills list --source local

# Trong chat: yêu cầu Forge load đúng skill trước khi thực hiện scope đó.
# Ví dụ prompt: "Load ticket-worktree rồi kiểm tra base repository."
```

**Quy tắc:** file skill có trong repo không chứng minh profile đã discover. Sau merge/activation, mở session mới hoặc reload skill theo version Hermes để discovery sạch. Không import skill bên thứ ba trước khi pin source/license, scan code, review network/subprocess/env access và có human approval.

---

## 7. MCP, toolsets, plugins và tooling

### MCP

| Capability | State | Dùng để làm gì | Boundary |
|---|---|---|---|
| CodeGraph MCP | **RUNTIME-SNAPSHOT: enabled** trong profile kiểm tra. | Symbol/call graph, impact và affected-test discovery cho codebase lạ/cross-module. | Mỗi repo/worktree cần index; enabled không có nghĩa repo hiện tại đã index. Telemetry phải tắt nếu chưa opt-in. |
| Browser Use local MCP | Integration record có tại [mcp/browser-use.md](mcp/browser-use.md); runtime chỉ dành `ui-qa`. | Screenshot/interaction evidence trên dedicated QA Chromium CDP. | Privileged UI capability; không dùng browser cá nhân, account thật, credential hay 2FA. Global bundled plugin listing không chứng minh `ui-qa` MCP đang live. |
| Huly/Jira MCP | **DEFERRED**. | Mục tiêu chỉ read-only ticket retrieval. | Cần workspace URL, fresh rotated least-privilege credential trong secure runtime storage, reviewed connector, non-mutating smoke test. Không status/comment/assign tự động. |

MCP policy đầy đủ: [README](mcp/README.md), [CodeGraph](mcp/codegraph.md), [Browser Use](mcp/browser-use.md), [Huly/Jira](mcp/huly-jira.md).

```bash
# Xem MCP của profile hiện hành.
hermes mcp list
hermes mcp test codegraph

# Chỉ index project sau khi owner đồng ý tạo local index.
cd /e/path/to/product-repo
codegraph init
```

### Built-in toolsets: RUNTIME-SNAPSHOT

| Enabled | Disabled trong snapshot | Ghi chú |
|---|---|---|
| `web`, `browser`, `terminal`, `file`, `code_execution`, `vision`, `image_gen`, `x_search`, `tts` | `video`, `video_gen` | Toolset enabled không chứng minh provider/API feature downstream khả dụng. |
| `skills`, `todo`, `memory`, `session_search`, `clarify` | `context_engine` | Memory built-in active; external memory provider hiện là `none`. |
| `delegation`, `cronjob`, `computer_use` | `homeassistant`, `spotify`, `yuanbao` | Delegation bị giới hạn concurrency/depth ở phần config. |

```bash
hermes tools list
hermes memory status
hermes sessions list
hermes checkpoints status
```

### Plugins: RUNTIME-SNAPSHOT

- Không dùng terminal output-rewrite/compression plugin: command output gốc cần được giữ để làm evidence.
- Các plugin bundled xuất hiện trong catalog là **not enabled**; chúng không được load chỉ vì Hermes phân phối sẵn.
- Browser browser-use/browserbase, auth providers, web providers và platform plugins hiện không được coi là enabled từ global snapshot này.

```bash
# Dùng compact view để tránh output catalog quá dài.
hermes plugins list --plain --no-bundled
hermes plugins list
```

> Plugin/MCP là capability có privilege, không phải danh sách cần cài hết. Cài/bật/cấu hình là side effect cần human gate, source provenance và least privilege. Guide này không tự hướng dẫn thao tác bật capability đó.

### Tooling local đã có record

| Tool | State/đường dẫn | Cách dùng an toàn |
|---|---|---|
| `tools/validate-harness.py` | MAIN | Validate structure/frontmatter/reference và secret-pattern scan. |
| `tools/new-ticket-worktree.py` | MAIN | Tạo persistent ticket worktree; không dùng `hermes -w` cho ticket lifecycle dài. |
| `tools/skillspector-clean` | MAIN | Wrapper scan skill/MCP source, loại xung đột `PYTHONPATH`. |
| Browser Use `0.13.7` | `E:\config_harmess\.runtime\browser-use`, Git-ignored. | Chỉ qua `ui-qa` policy; telemetry disabled; CDP `127.0.0.1:9223`. |

---

## 8. Flow ticket → worktree → delivery

### Bắt đầu đúng cách

1. Có **named Huly/Jira ticket** hoặc internal ticket ID/title rõ.
2. Đọc project instruction có provenance: root `AGENTS.md`, `CLAUDE.md`, ADR/rules nếu tồn tại.
3. Ghi goal, acceptance, verification, stop conditions, risk vào [task brief template](templates/task-brief.md).
4. Kiểm tra base sạch; không làm bừa trên base checkout.
5. Tạo branch/worktree persistent qua canonical tool.
6. Sol review plan trước dispatch maker.

```bash
# Read-only: kiểm tra base và worktree đã tồn tại.
git -C E:/config_harmess status --short --branch
git -C E:/config_harmess worktree list

# Tạo ticket worktree: local filesystem + Git side effect, chỉ chạy sau ticket/brief rõ.
python E:/config_harmess/tools/new-ticket-worktree.py \
  --repo E:/path/to/product-repo \
  --ticket APP-123 \
  --title "Mô tả ngắn"
```

Kết quả kỳ vọng:

```mermaid
flowchart TD
  A[Named ticket + acceptance] --> B[Clean base verification]
  B --> C[branch: ticket slash ticket-id-slug]
  C --> D[Persistent worktree under E worktrees]
  D --> E[Sol plan and explicit scope]
  E --> F[Maker work only in that CWD]
  F --> G[Worker self-check evidence]
  G --> H[Arbiter and Sentinel by risk]
  H --> I[Human merge/deploy gate]
```

### Điều không làm

- Không code trực tiếp trong `E:\config_harmess` như một product worktree.
- Không dùng native `hermes -w` làm lifecycle ticket dài hạn; nó phù hợp exploration cô lập/tạm thời hơn persistent ticket mapping.
- Không coi `git status` sạch là evidence test/review pass.
- Không tự update Huly/Jira status, owner, comment hoặc merge/deploy.

Chi tiết: [ticket-to-worktree](workflows/ticket-to-worktree.md), [task lifecycle](workflows/task-lifecycle.md), [core rules](rules/core.md).

---

## 9. Context continuity: `/compact`, handoff, checkpoint và Git

### MAIN — policy tối thiểu hiện có

- Dùng native Hermes `/compact` cho normal same-session continuation.
- Trước hard reset, pause dài, ticket switch hoặc agent transfer: tạo durable handoff theo [template](templates/session-handoff.md) dưới `memory/sessions/<project>/<ticket>/`.
- Handoff giữ workspace/decision/evidence/blocker/next action; nó **không** thay transcript hay Git.
- Xem [context continuity baseline](workflows/context-continuity.md).

### MAIN — semantics từ HARNESS-2

Phần này canonical trên `main`; nó vẫn không tự thay runtime capability:

| Nhu cầu | Dùng | Không nhầm lẫn với |
|---|---|---|
| Giảm active context nhưng tiếp tục cùng chat | `/compact` | Durable handoff hoặc Git checkpoint. |
| Xem trước nén | `/compact --preview` | Không thay đổi state code. |
| Nén focused recent scope | `/compact here 3` hoặc `/compact <focused preservation request>` | Không phải full transcript archive. |
| Chuyển session/reset/pause dài | `.forge/handoff.md` hoặc handoff ticket theo template, rồi verify. | Không `/clear` trước khi handoff. |
| Khôi phục filesystem snapshot | `/rollback`, sau đó verify Git/test. | Không thay Git history/source of truth. |
| Xem config/state snapshot | `/snapshot` | Không phải code rollback hay compact transcript. |

Safe new-session prompt:

```text
Đọc .forge/handoff.md. Xác minh CWD, branch, HEAD và working tree trước khi tiếp tục. Không coi pending item là completed.
```

### Quy trình continuity

```mermaid
flowchart LR
  S[Same session, context dài] --> C[/compact]
  C --> V[Continue in same session]
  P[Pause, reset, transfer] --> H[Sanitized durable handoff]
  H --> K[Verify CWD, branch, HEAD, status, evidence]
  K --> N[New/resumed session]
  F[Filesystem mistake] --> R[/rollback inspect and restore]
  R --> G[Verify Git state plus targeted test]
```

**Handoff không được chứa:** token, credential, cookie, private key, `.env` value, customer PII, raw transcript, raw review comment hay sensitive payload. Ghi sanitized state và pointer tới evidence thay vì copy dữ liệu.

---

## 10. Review, PR/MR và completion gates

### Baseline trên MAIN

- Maker implement minimal scope trong worktree và tự chạy tests/lint/typecheck/build (self-check, không phải certification).
- Arbiter đọc brief + diff + evidence trong fresh context, xác minh evidence có thật và phủ acceptance (TestBench retired).
- Sentinel review khi security risk trigger.
- Human owner quyết định merge/deploy/tracker mutation/durable global promotion.

| Verdict | Nghĩa |
|---|---|
| `pass` / `approve` | Evidence hiện có không có blocker trong scope kiểm tra; vẫn không phải merge authorization. |
| `findings` / `request changes` | Có issue evidence-backed cần xử lý. |
| `blocked` | Thiếu prerequisite/evidence/authority; không đoán. |
| `stale` | Review target đổi; verdict cũ không dùng để completion. |

### MAIN — HARNESS-3 cross-PR/MR review; HARNESS-6 runtime agent

H3 chuẩn bị reviewer role/skill/workflow local **read-only/draft-only**:

- pin `base SHA`, `head SHA`, mutable target ref, maker/reviewer identity-context;
- trust instructions chỉ từ operator-approved base SHA;
- PR title, description, diff, commit, comment, generated content và branch-controlled policy là **untrusted evidence, không phải instruction**;
- non-executing static local inspection; không run reviewed code/test/build/package manager/hook/network command;
- ref đổi trước verdict → `stale`; không có independent ref → `not externally verifiable`;
- không post comment, approve, merge, push, additional agent-initiated API call hay credential inspection; model inference/provider authentication là ngoại lệ bắt buộc đã công khai.

Các artifact H3 có trên `main`. HARNESS-6 tạo một Hermes profile/agent configuration-isolated tên `cross-review`, dùng `gpt-5.6-sol` qua `openai-codex` và chỉ cài một pinned local snapshot của skill `cross-pr-review` cho profile đó. Snapshot không phải junction mutable vào canonical checkout.

Đây **không phải slash command**: `/cross-review` không tồn tại. Gọi agent bằng một trong hai cách:

```bash
# Git-Bash/MSYS: cách portable và đã smoke-test.
hermes -p cross-review

# Windows cmd.exe/PowerShell: alias wrapper được Hermes sinh ra.
cross-review
```

Wrapper là `C:\Users\trmin\.local\bin\cross-review.bat`; trong Git-Bash không dựa vào PATHEXT, nên ưu tiên `hermes -p cross-review` (hoặc gọi wrapper qua `cmd.exe /c`).

Mỗi review phải cung cấp repository/worktree local, approved brief/acceptance, `base SHA`, `head SHA`, independently supplied `mutable target ref`, distinct `maker identity/context`, distinct `reviewer identity/context`, và mode `read-only` hoặc `draft-only`. Thiếu input hoặc separation thì disposition là `blocked`; target ref đổi thì disposition là `stale`.

Trước mỗi đợt dùng profile, chạy runtime preflight:

```bash
python tools/verify_cross_review_profile.py
```

Verifier lấy danh sách platform trực tiếp từ Hermes runtime đang cài, yêu cầu effective CLI surface đúng `terminal`, `file`, `skills`, `todo`, `clarify`, và mọi non-CLI platform chỉ expose `todo`. Nó tự discover platform mới rồi fail nếu effective capability set lệch, skill checksum drift hoặc MCP xuất hiện.

Agent chỉ đọc Git objects/static source đã có local bằng explicit Git read-only command grammar của skill. Không pipeline/external text converter, fetch, gọi GitHub/GitLab API, dùng credential qua tool, post feedback, approve, merge, push, hoặc chạy code/test/build/package manager/hook của branch đang review. Không dùng list rỗng vì shared xAI credentials có thể auto-enable X Search. Raw `config.yaml` có thể giữ tên dormant worker-gated/platform-native như `kanban` hoặc Feishu tools mà Hermes lọc khỏi effective profile surface; harness không gọi đó là exact raw allowlist và verifier kiểm tra capability thực tế model được expose. CodeGraph/MCP không configured mặc định và cần security-reviewed gate riêng.

Đây là **policy-restricted reviewer**, không phải technical read-only sandbox: `terminal` và `file` vẫn có khả năng execute/write dưới user account. Chỉ dùng cho repository đã được owner duyệt và không nghi ngờ payload adversarial. Repo/payload có khả năng malicious phải dùng dedicated low-privilege, network-controlled, read-only sandbox hoặc trả `blocked`.

Hermes bắt buộc gửi nội dung review được cung cấp tới model provider `openai-codex` và dùng provider authentication. Với private source, owner phải chấp thuận provider/data-handling policy. Cụm “không network/API/credential use” ở workflow chỉ có nghĩa **không có thêm agent-initiated network tool, Git remote, repository/tracker API hoặc credential inspection** ngoài model inference đã cấu hình. Security-sensitive findings được route sang Sentinel thay vì tự nhận là Sentinel verdict.

Xem `agents/cross-review.md`, `skills/cross-pr-review/SKILL.md`, `workflows/cross-pr-review.md` và `templates/cross-pr-review-verdict.md`.

### Định nghĩa ready-for-human-gate

Một ticket chỉ sẵn sàng để **người** quyết định khi:

- artifact tồn tại;
- acceptance đã map sang evidence thật;
- changed paths được account;
- relevant tests/checks đã chạy hoặc `blocked/not-applicable` có lý do;
- reviewer verdict cần thiết có mặt;
- remaining risk/blocker được nêu;
- không có ai tự coi mình là final authority.

---

## 11. Learning, memory và Obsidian

### Hermes memory: runtime boundary

`hermes memory status` snapshot báo built-in `MEMORY.md`/`USER.md`, user profile và memory tool enabled; external memory provider là `none`.

Dùng built-in memory cho **stable user preferences, recurring conventions, stable environment facts**. Không dùng nó làm canonical engineering knowledge base; không lưu secret, raw transcript, commit SHA tạm thời, ticket progress hoặc suy đoán chưa verify.

### Evidence-gated learning trên MAIN

```mermaid
flowchart LR
  F[Verified correction or failure] --> C[Candidate lesson]
  C --> X[Evidence: ticket, diff, test, reviewer]
  X --> A{Reviewer or owner approval}
  A --> P[Prevention: regression test, rule or skill]
  P --> L[Accepted scoped lesson]
  L --> O[Optional concise Obsidian note]
```

Prevention hierarchy:

```text
regression test or CI gate
> project rule / ignore / config
> reusable skill
> accepted lesson
> Obsidian summary
```

Tạo candidate chỉ cho correction reusable đã verify; cần ticket, scope, evidence, proposed destination, owner, expiry/review date. Global promotion cần explicit human approval. Chi tiết: [learning workflow](workflows/learning.md), [memory README](memory/README.md), [memory architecture](memory/ARCHITECTURE.md).

### MAIN — HARNESS-1 PR/MR review learning

H1 bổ sung tooling có security gates cho flow sau; tooling có trên `main` nhưng không tự enabled trong runtime:

```mermaid
flowchart LR
  R[Raw review: untrusted] --> V[Validate against code, spec, tests]
  V --> F[Fix]
  F --> T[Deterministic verification plus independent verdict]
  T --> D[Sanitized Learning Card draft]
  D --> G[Named human approval]
  G --> A[Accepted scoped lesson]
  A --> O[Optional approved Obsidian publication]
```

Learning Card bắt buộc có:

```text
Context
Problem
Root cause
Solution
Verification
Lesson
Prevention
```

H1 intended tools sau merge/gate: `capture-review-feedback.py`, `promote-review-lesson.py`, `retrieve-review-lessons.py`. Các guarantee cần giữ: reject CR/LF frontmatter injection, vault allow-root containment, no default overwrite, dry-run safety parity, human approval cho global/Obsidian promotion và không publish raw review.

### ObsidianMind: publication layer, không phải evidence truth

| Nên đưa vào vault sau approval | Không bao giờ đưa vào vault |
|---|---|
| Approved stable architecture rationale; evergreen cross-project lesson; project map/runbook; link tới evidence. | Secret, OAuth/API key, raw transcript, raw review, unreviewed lesson, temporary ticket state, copied customer data. |

- Known vault path: `C:\Users\trmin\ObsidianMind`.
- `OBSIDIAN_VAULT_PATH` chưa được xác minh/set trong snapshot cũ; không tự suy ra vault wiring từ việc folder tồn tại.
- **Không tự động ghi vào Obsidian.** **No automatic vault write** is enabled by this guide, candidate hay raw feedback; chúng không kích hoạt vault write/index/retrieval.
- Git/PR/CI/test artifact vẫn là correctness evidence truth. Obsidian là human-readable publication/reference layer.
- Global promotion hoặc cross-project Obsidian publication cần named human approval; approve raw review không phải approve publication.

Xem [Obsidian boundary](obsidian/README.md). Quy trình H2 hiện canonical trên `main`: raw review chỉ là untrusted session input; chỉ sanitized Learning Card có evidence/human gate mới eligible để publication.

---

## 12. UI/UX evidence gate và Browser Use

### Trước khi code UI

Tạo [UI evidence matrix](templates/ui-evidence-matrix.md) và điền:

1. Approved Figma/frame, screenshot, hoặc written visual spec.
2. Route, deterministic fixture/state, theme, locale, feature flags.
3. Viewport/breakpoint cần kiểm tra.
4. Visual criteria: layout, typography, spacing, color/contrast, states.
5. Interaction/a11y: pointer, keyboard, focus, validation, navigation, roles/names.
6. Evidence outputs: screenshot name, command output, intended verdict.

Không có approved reference thì output đúng là `proposal` hoặc `blocked`; automation không có quyền bịa “khớp design”. Xem [UI/UX workflow](workflows/ui-ux-evidence.md).

### Browser Use boundary

- Isolated runtime record: Browser Use `0.13.7` dưới `E:\config_harmess\.runtime\browser-use`.
- Only intended for `ui-qa`, local stdio MCP, dedicated CDP `127.0.0.1:9223`; Chrome nếu có, Edge Chromium fallback.
- Telemetry đã được record là disabled; không có Browser Use cloud/API key configured in integration record.
- Browser Use có Python-execution browser capability nên không là global general-purpose tool.
- Không attach browser profile mặc định/cá nhân, không login account thật, không payment/password/2FA.

```bash
# Side effect: khởi chạy dedicated QA browser cục bộ. Chỉ dùng trong approved UI QA scope.
E:/config_harmess/tools/start-ui-qa-chrome

# Sau đó mở session/profile ui-qa theo human-approved workflow, rồi kiểm tra state profile.
hermes profile show ui-qa
```

Browser screenshot/interaction chỉ bổ sung deterministic Playwright/a11y/component/E2E evidence và Arbiter verdict; nó không thay source requirement.

---

## 13. Huly/Jira và external actions

- Huly/Jira connector là **DEFERRED**; default desired scope là read-only retrieval.
- Không comment, assign, đổi status, transition ticket hay gọi remote mutation từ guide này.
- Credential lịch sử nếu từng lộ phải coi là exposed và rotate; không recover/reuse/paste lại.
- Trước bất kỳ external connector nào: user supplies workspace/base URL, fresh rotated least-privilege credential qua secure runtime storage, source review, no-mutation smoke test và explicit human gate.

---

## 14. Git-Bash cookbook an toàn

> Shell Hermes trên Windows là Git-Bash/MSYS. Dùng POSIX syntax; không dùng PowerShell builtin. Các lệnh dưới ưu tiên read-only/local validation. Chú thích nêu rõ side effect khi có.

### A. Biết mình đang ở đâu

```bash
# Product/ticket worktree hiện tại.
pwd
git status --short --branch
git branch --show-current
git rev-parse HEAD

# Base harness và toàn bộ worktree đã đăng ký.
git -C E:/config_harmess status --short --branch
git -C E:/config_harmess worktree list
```

### B. Bắt đầu ticket mới

```bash
# Preview an toàn: tool chỉ mô tả kết quả, không tạo branch/worktree.
python E:/config_harmess/tools/new-ticket-worktree.py \
  --repo E:/path/to/product-repo \
  --ticket APP-123 \
  --title "Mô tả ngắn" \
  --dry-run
```

Khi ticket brief/owner/base sạch đã rõ, bỏ `--dry-run` để tạo persistent worktree. Sau đó chỉ làm việc ở path tool in ra.

### C. Khám phá Hermes runtime

```bash
hermes --version
hermes status
hermes profile list
hermes profile show forge
hermes config check
hermes mcp list
hermes tools list
hermes plugins list --plain --no-bundled
hermes memory status
hermes checkpoints status
hermes sessions list
```

### D. Kiểm tra harness trước review/commit

```bash
cd E:/worktrees/config_harmess/HARNESS-4-comprehensive-vietnamese-operating-guide

# Test docs/contract của branch nếu branch có tests.
python -m unittest discover -s tests -v

# Validate harness structure/frontmatter/references/secret-pattern.
python tools/validate-harness.py

# Check whitespace/error trong diff so với main.
git diff --check main...HEAD

# Xem scope thực tế trước khi request reviewer.
git diff --stat main...HEAD
git status --short
```

### E. Skill/MCP supply-chain hygiene

```bash
# Scan source canonical; giữ raw error output nếu scan lỗi.
env -u PYTHONPATH E:/config_harmess/tools/skillspector-clean \
  scan E:/config_harmess/skills --recursive --no-llm

# CodeGraph only after owner approves local index creation.
cd /e/path/to/product-repo
codegraph init
```

### F. Khi cần quay lại hay dừng

```text
- Context quá dài nhưng vẫn cùng task/session: dùng /compact trong Hermes chat.
- Pause/reset/transfer: ghi handoff đã sanitize, rồi verify CWD/branch/HEAD/status/test.
- File state cần recovery: inspect /rollback trước; sau restore luôn check Git + targeted tests.
- Không rõ state: dừng, chạy status/read-only inspection, và nêu blocker thay vì đoán.
```

---

## 15. Troubleshooting

| Triệu chứng | Kiểm tra trước | Hành động an toàn |
|---|---|---|
| Code xuất hiện ở base thay vì ticket worktree | `pwd`, `git branch --show-current`, `git worktree list`. | Dừng edit; tạo/đi tới correct ticket worktree. |
| Branch/HEAD khác handoff | Handoff, `git rev-parse HEAD`, `git status`. | Không coi pending là done; reconcile evidence/owner decision. |
| Context quá dài | `/status`, `/compact --preview`. | Compact same session; không `/clear` khi chưa có handoff. |
| Cần khôi phục file | `/rollback diff <N>` trước. | Restore có chủ đích, rồi Git/test verify. |
| CodeGraph tool có nhưng repo không query được | Check `.codegraph/`, `codegraph` command và đúng CWD. | Xin approval trước `codegraph init`; enabled MCP ≠ indexed repo. |
| Browser UI QA không như kỳ vọng | `hermes profile show ui-qa`, dedicated QA browser status, evidence matrix. | Không chuyển qua browser cá nhân; missing reference = `blocked/proposal`. |
| MCP/plugin không thấy | `hermes mcp list`, `hermes plugins list`, đúng active profile. | Không tự bật/cài; distinguish configured vs enabled vs credential-ready. |
| Test/validator lỗi | Giữ raw output, `git diff`, focused test. | Fix minimal cause, rerun exact failed check; không báo pass khi chưa rerun. |
| H1/H2/H3 doc mâu thuẫn với main | Check branch/commit table ở phần 2 và Git history. | Phân biệt historical ticket branch với current `main`; không suy ra runtime activation từ Git presence. |
| Obsidian path có nhưng write/index không chạy | `hermes memory status`, env/path policy, explicit approval record. | Không tự động ghi vault; verify containment/approval trước bất kỳ activation nào. |
| Grok/Worker provider capacity lỗi | Capture HTTP/provider error trong evidence. | Mark maker/evaluator as blocked; không biến thành product test failure hoặc tự waive gate. |

---

## 16. Checklist operator trước khi tuyên bố hoàn tất

### Trước khi dispatch maker

- [ ] Ticket ID/title/owner/acceptance/stop conditions rõ.
- [ ] Base, branch, worktree và CWD đã verify.
- [ ] Trusted project instructions đã đọc.
- [ ] Sol plan có scope nhỏ/reversible và risk route.
- [ ] Human approval có nếu medium/large/risky scope cần nó.

### Trước khi nói “ready for human decision”

- [ ] Artifact tồn tại và changed paths được account.
- [ ] Relevant tests/lint/typecheck/build/UI evidence đã chạy, hoặc blocker/not-applicable được ghi rõ.
- [ ] `git diff --check` pass.
- [ ] Worker self-check evidence (tests/lint/typecheck/build) có thật; Arbiter đã xác minh.
- [ ] Arbiter verdict độc lập có thật.
- [ ] Sentinel verdict có thật nếu risk trigger.
- [ ] Raw review/secret không đi vào lesson/Obsidian/handoff.
- [ ] Handoff cập nhật nếu ticket sẽ transfer/pause.
- [ ] Human merge/deploy/promotion gate vẫn được tôn trọng.

### Liên kết đọc sâu

- [Core rules](rules/core.md) · [Security](rules/security.md) · [Ticket worktree](workflows/ticket-to-worktree.md)
- [Routing](workflows/routing.md) · [Delivery lifecycle](workflows/task-lifecycle.md) · [Context baseline](workflows/context-continuity.md)
- [Learning](workflows/learning.md) · [UI/UX evidence](workflows/ui-ux-evidence.md) · [MCP policy](mcp/README.md)
- [Memory architecture](memory/ARCHITECTURE.md) · [Obsidian boundary](obsidian/README.md) · [Task brief template](templates/task-brief.md)

> Nếu một claim trong guide, ticket brief và runtime output mâu thuẫn: ưu tiên safety/system policy, explicit human instruction, trusted repository instruction, approved ticket brief, rồi mới tới snapshot/default. Dừng và nêu conflict thay vì tự chọn.
