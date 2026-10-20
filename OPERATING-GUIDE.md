# Forge Harness — Hướng Dẫn Vận Hành

> **Mục đích:** đây là runbook tiếng Việt để sau một thời gian không dùng, có thể nhìn lại và biết harness này có gì, cái gì đang chạy, dùng flow nào, và điều gì **không** được tự ý bật.
>
> **Canonical repository:** `E:\config_harmess`
> **Ticket worktrees:** `E:\worktrees\<repository>\<TICKET>-<slug>`
> **Runtime:** OpenChamber desktop (OpenCode bundled) + Forge agent; config ở `C:\Users\trmin\.config\opencode` (xem [OPENCODE-SETUP](OPENCODE-SETUP.md))
> **Human knowledge layer:** OpenChamber project Notes/Plans (ObsidianMind retired 2026-10-17, archived at `E:\backups\retired-2026-10-17\ObsidianMind`)

---

## 1. Cách đọc guide và trạng thái triển khai

Guide này tách rõ **Git truth** (versioned, ổn định theo commit) và **runtime state** (có thể đổi sau một lần sửa config/model). Đừng dùng ghi chép cũ làm bằng chứng cho trạng thái hiện tại; hãy chạy các lệnh read-only trong [cookbook](#14-cookbook-an-toàn).

| Nhãn | Nghĩa chính xác | Có thể coi là active? |
|---|---|---|
| **MAIN — đang có trên `main`** | Có trong branch canonical hiện tại; vẫn cần kiểm tra config/runtime nếu nói về capability runtime. | Có trong Git, chưa tự suy ra runtime. |
| **RUNTIME** | Quan sát từ OpenCode/OpenChamber lúc kiểm tra. | Chỉ đúng tại lúc kiểm tra. |
| **DEFERRED** | Có policy hoặc ý tưởng, chưa có connector/capability chạy. | Không. |
| **OPTIONAL** | Có thể dùng sau human gate và kiểm tra riêng. | Không mặc định. |

Guide cố ý không chứa `.env`, auth store, token, key, cookie, connection string hay output có secret.

### Bản đồ mental model

```mermaid
mindmap
  root((Forge Harness))
    Git truth
      main
      ticket branch
      persistent worktree
      evidence and review
    OpenCode runtime
      agents and models
      MCP and plugins
      sessions
    Delivery
      ticket brief
      brainstorm plan
      worker
      worker self-check
      Arbiter Sentinel
      human gate
    Durable knowledge
      agentmemory
      accepted prevention
      optional OpenChamber Note
```

### Source of truth: ai sở hữu cái gì?

| Nơi | Sở hữu | Không thay thế |
|---|---|---|
| Huly/Jira | Requirement, owner, priority, status | Git evidence hoặc code history |
| Product repository | Source code, project ADR, project `AGENTS.md`, CI/test evidence | Harness-wide policy |
| `E:\config_harmess` | Reusable rules, workflows, templates, agents, skills, harness tooling | Product source code |
| OpenCode/OpenChamber state | Config, auth, sessions, runtime metadata | Git truth hoặc approved engineering lesson |
| agentmemory | Session observations, recalled context, saved prevention lessons | Git, ticket, test output |
| OpenChamber Notes/Plans | Evergreen human-readable map/rationale/approved cross-project knowledge | Git, ticket, test output, raw review |

```mermaid
flowchart LR
    T[Huly/Jira ticket] --> B[Ticket brief]
    B --> W[Persistent branch + worktree]
    W --> P[brainstorm discovery / plan]
    P --> G{Required human gate}
    G -->|approved| M[Worker: minimal implementation]
    M --> E[Deterministic evidence]
    E --> R[Independent Arbiter / Sentinel by risk]
    R --> H{Human merge or deploy decision}
    H --> L[Evidence-backed lesson candidate]
    L --> O[Optional approved OpenChamber Note]
```

---

## 2. Trạng thái Git: main, ticket branches và thứ tự hợp nhất

### MAIN — đang có trên `main`

`main` chứa baseline `9a232c5` cùng HARNESS-1/2/3/4 đã được human-approved qua HARNESS-5: review-learning security tooling, continuity guidance, cross-review workflow và runbook này. Git presence vẫn không tự suy ra runtime activation của agent/skill/plugin/MCP.

### MAIN — integrated by HARNESS-5

| Ticket | Pinned tip | Trạng thái Git trên `main` | Gate còn lại |
|---|---:|---|---|
| HARNESS-1 | `5fcca56` | Integrated: review-feedback Learning Card tooling/security gates. | Historical TestBench capacity blocker accepted by named human decision; runtime actions remain separate. |
| HARNESS-2 | `c043f46` | Integrated: `/compact`, handoff, rollback/Git và publication boundary. | Runtime activation is not implied. |
| HARNESS-3 | `6b63513` | Integrated: working principles và local read-only cross-review. | Skill discovery/activation remains a separate gate. |
| HARNESS-4 | `ea21047` | Integrated: comprehensive Vietnamese operator guide và contract test. | Keep runtime claims verified when used. |

Sau HARNESS-5, runtime chuyển sang OpenCode/OpenChamber (2026-10-20). Không tự cho phép remote write.

---

## 3. Cấu trúc thư mục và file canonical

### Bên trong `E:\config_harmess`

| Path | Dùng khi nào | Không được bỏ vào |
|---|---|---|
| [`README.md`](README.md) | Entry point ngắn, source-of-truth map. | Runtime credential/config dump. |
| [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md) | Runbook này: bản đồ, status, cookbook và safety boundary. | Raw chat/review hoặc secret. |
| [`OPENCODE-SETUP.md`](OPENCODE-SETUP.md) | Cấu hình OpenCode: agents, models, MCP, plugins, skills. | Secret. |
| [`rules/`](rules/core.md) | Quy tắc compact, security, evidence, completion. Xem [core](rules/core.md), [security](rules/security.md). | Ticket state tạm thời. |
| [`workflows/`](workflows/task-lifecycle.md) | Trình tự delivery/review/learning/UI QA/continuity. | Product implementation. |
| [`templates/`](templates/task-brief.md) | Task brief, handoff, dispatch, verdict, UI evidence matrix, lesson candidate. | Artifact hoàn tất của ticket khác. |
| [`agents/`](agents/forge.md) | Role contract + frontmatter OpenCode của mọi agent. Live `~/.config/opencode/agent` là junction tới đây. | Prompt temporary hoặc secrets. |
| [`skills/`](skills/forge-fullstack/SKILL.md) | Quy trình tái sử dụng, có YAML frontmatter. Live skills dir là junction tới đây. | Data dự án/ticket cụ thể. |
| [`opencode/`](OPENCODE-SETUP.md) | Bản sao versioned của `opencode.json` và config liên quan (sync bằng `tools/sync-opencode-config.ps1`). | `service.json` (chứa password local). |
| [`mcp/`](mcp/README.md) | Policy, source/provenance và boundary của MCP. | Token/URL credential. |
| [`tools/`](tools/validate-harness.py) | Script validation/worktree/review learning/SkillSpector wrapper. | Package runtime hoặc output debug lớn. |
| [`memory/`](memory/README.md) | Candidate/accepted lesson và ticket handoff; xem [architecture](memory/ARCHITECTURE.md). | Full transcript, credential, raw review. |
| [`knowledge/README.md`](knowledge/README.md) | Publication boundary cho OpenChamber Notes. | Nội dung note thật hoặc automation claim. |
| [`plans/`](plans) | Blueprint, ticket brief, implementation plan versioned. | Infinite execution log. |
| [`sources/`](sources) | Legacy export/provenance đã audit. | Dependency chưa pin/audit. |
| `.runtime/` | Local isolated runtime (Browser Use retired). Git-ignored. | Canonical docs/credential. |
| `backups/` | Local backup artifact trước thay đổi lớn. | Thay thế Git history. |

### Ngoài repository

| Location | Vai trò |
|---|---|
| `E:\worktrees\<repo>\<TICKET>-<slug>` | Nơi worker thực sự thay đổi code; một ticket/PR có branch + worktree bền. |
| `C:\Users\trmin\.config\opencode` | Config OpenCode live; `agent/` và `skills/` là junction vào repo này. |
| `C:\Users\trmin\.agentmemory` | SQLite của agentmemory (server `:3111`, viewer `:3113`). |
| `E:\backups\retired-2026-10-17\ObsidianMind` | Vault Obsidian cũ, đã ngừng dùng, chỉ để tra cứu. |

### Quy ước local metadata

- `.forge/`: ticket-session metadata/handoff local, không đưa vào ticket PR.
- Path này được ignore local; vẫn chạy `git status` trước mỗi commit để kiểm tra.

---

## 4. Cấu hình OpenCode/OpenChamber

Chi tiết đầy đủ: [OPENCODE-SETUP](OPENCODE-SETUP.md). Tóm tắt guardrail:

| Thiết lập | Giá trị | Ý nghĩa vận hành |
|---|---|---|
| Provider | `claude-code` (plugin `@openchamber/opencode-claude`, Claude CLI) | Mọi agent chạy model Claude; effort đặt bằng `variant:` trong frontmatter. |
| Default/primary agent | `forge` | Forge là primary agent duy nhất; mọi agent khác là subagent. |
| Concurrency | Tuần tự mặc định, tối đa 3 subagent song song, không 2 subagent cùng vai trò trong 1 lượt | Giữ provider error rate thấp, tránh race session của OpenChamber. |
| Quyền | `forge`, `arbiter`, `sentinel`, `cross-review`, `brainstorm*`, `context-explorer` có `edit: deny` | Reviewer/coordinator không tự sửa code. |
| MCP | `codegraph`, `agentmemory`, `skillspector`, `miro` | Xem phần 7. |

> Khi cần đổi config: sửa `C:\Users\trmin\.config\opencode\opencode.json` (hoặc file agent trong `E:\config_harmess\agents`), chạy `tools/sync-opencode-config.ps1`, rồi khởi động lại OpenChamber. Không đưa secret vào file harness.

---

## 5. Roles và model routing

Roster đầy đủ: [OPENCODE-SETUP](OPENCODE-SETUP.md) và [routing policy](workflows/routing.md).

### Routing rule

1. **Forge + brainstorm** cho ambiguity, architecture, risk, acceptance plan. Forge là primary agent duy nhất.
2. **Sonnet worker** (`worker-low`/`worker-medium`/`worker-high`) cho implementation sau plan/gate; effort dựa trên coupling/debug/test burden, không map máy móc với planner effort.
3. **AgentGit** (`claude-code/claude-haiku-5-5`, variant low) cho durable low-risk Markdown, brief, Git prep, evidence formatting.
4. Worker tự chạy evidence theo **verification ladder** (lint/typecheck → diff test → integration khi chạm boundary → full suite chỉ ở release gate; xem [`testing/README.md`](testing/README.md)); **Arbiter** review và xác minh evidence; **Sentinel** bắt buộc khi chạm auth/permission/payment/PII/migration/untrusted input/command execution/public API/infra hoặc rollback khó. TestBench retired — không còn dispatch riêng.
5. `maker ≠ evaluator`: worker không bao giờ là completion authority.

Xem role source: [Forge](agents/forge.md), [AgentGit](agents/agentgit.md), [Arbiter](agents/arbiter.md), [Sentinel](agents/sentinel.md), [routing policy](workflows/routing.md).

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
| [`luna-ops`](skills/luna-ops/SKILL.md) | Quy trình của `agentgit`: docs/Git/ticket thao tác ít rủi ro. | Bằng chứng chuẩn, không merge/deploy. |
| [`superpowers-adapter`](skills/superpowers-adapter/SKILL.md) | Discovery → plan → focused TDD → fresh review. | Minimal, test-first khi có behavior code. |
| [`impeccable`](skills/impeccable/SKILL.md) | FE/UI design: shape, critique, audit, polish, typeset, live iteration (vendored, Apache-2.0). | Chỉ khi task FE/UI. |
| [`boring-guardrail`](skills/boring-guardrail/SKILL.md) | Check YAGNI/overengineering. | Giải pháp nhỏ, reversible. |
| [`ui-qa-browser-use`](skills/ui-qa-browser-use/SKILL.md) | UI có approved reference/matrix. | UI evidence, không đoán design intent. |
| [`pr-review-learning`](skills/pr-review-learning/SKILL.md) | Biến PR/MR review đã verify thành lesson. | Sanitized Learning Card. |
| [`cross-pr-review`](skills/cross-pr-review/SKILL.md) | Subagent `cross-review` review range Git đã pin. | `pass`/`findings`/`blocked`/`stale`. |

**Quy tắc:** skill load theo nhu cầu, tối đa 1-2 skill mỗi lượt chạy (xem `rules/global-AGENTS.md`). Không import skill bên thứ ba trước khi pin source/license, scan bằng `skillspector`, review network/subprocess/env access và có human approval.

---

## 7. MCP, plugins và tooling

### MCP

| Capability | State | Dùng để làm gì | Boundary |
|---|---|---|---|
| CodeGraph MCP | **RUNTIME: enabled** trong `opencode.json`. | Symbol/call graph, impact và affected-test discovery cho codebase lạ/cross-module. | Mỗi repo/worktree cần index; enabled không có nghĩa repo hiện tại đã index. |
| agentmemory MCP | **RUNTIME: enabled**. | Recall/save lesson theo project hoặc global. | Không lưu secret, raw transcript. |
| SkillSpector MCP | **RUNTIME: enabled**. | Scan skill/MCP bên thứ ba trước khi cài. | Chỉ đọc. |
| Miro MCP | **RUNTIME: enabled** (remote). | Board/diagram khi user yêu cầu. | Thay đổi board là outward-facing, cần xác nhận. |
| Browser Use local MCP | **RETIRED (2026-08-18)** — thay bằng OpenChamber web browser (`openchamber_web`); record tại [mcp/browser-use.md](mcp/browser-use.md). | — | Không re-activate. |
| Huly/Jira MCP | **DEFERRED**; Huly dùng qua skill `huly`. | Mục tiêu chỉ read-only ticket retrieval. | Không status/comment/assign tự động. |

MCP policy đầy đủ: [README](mcp/README.md), [CodeGraph](mcp/codegraph.md), [Browser Use](mcp/browser-use.md), [Huly/Jira](mcp/huly-jira.md).

```bash
# Xem MCP đã cấu hình và trạng thái.
opencode mcp list

# Chỉ index project sau khi owner đồng ý tạo local index.
cd /e/path/to/product-repo
codegraph init
```

### Plugins

- `@openchamber/opencode-claude` (provider `claude-code`) và `superpowers` khai báo trong `opencode.json`; `agentmemory-capture` nằm trong `plugins/`.
- Không dùng plugin rewrite/nén output terminal: output gốc cần được giữ làm evidence.

> Plugin/MCP là capability có privilege, không phải danh sách cần cài hết. Cài/bật/cấu hình là side effect cần human gate, source provenance và least privilege.

### Tooling local đã có record

| Tool | State/đường dẫn | Cách dùng an toàn |
|---|---|---|
| `tools/validate-harness.py` | MAIN | Validate structure/frontmatter/reference và secret-pattern scan. |
| `tools/new-ticket-worktree.py` | MAIN | Tạo persistent ticket worktree. |
| `tools/sync-opencode-config.ps1` | MAIN | Copy config live vào `opencode/` trước khi commit. |
| `tools/skillspector-clean` | MAIN | Wrapper scan skill/MCP source, loại xung đột `PYTHONPATH`. |

---

## 8. Flow ticket → worktree → delivery

### Bắt đầu đúng cách

1. Có **named Huly/Jira ticket** hoặc internal ticket ID/title rõ.
2. Đọc project instruction có provenance: root `AGENTS.md`, `CLAUDE.md`, ADR/rules nếu tồn tại.
3. Ghi goal, acceptance, verification, stop conditions, risk vào [task brief template](templates/task-brief.md).
4. Kiểm tra base sạch; không làm bừa trên base checkout.
5. Tạo branch/worktree persistent qua canonical tool.
6. `brainstorm` lập plan, human duyệt trước khi dispatch worker.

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
  D --> E[brainstorm plan and explicit scope]
  E --> F[Worker work only in that CWD]
  F --> G[Worker self-check evidence]
  G --> H[Arbiter and Sentinel by risk]
  H --> I[Human merge/deploy gate]
```

### Điều không làm

- Không code trực tiếp trong `E:\config_harmess` như một product worktree.
- Không dùng worktree tạm (OpenChamber `session.moveToWorktree`) làm lifecycle ticket dài hạn.
- Không coi `git status` sạch là evidence test/review pass.
- Không tự update Huly/Jira status, owner, comment hoặc merge/deploy.

Chi tiết: [ticket-to-worktree](workflows/ticket-to-worktree.md), [task lifecycle](workflows/task-lifecycle.md), [core rules](rules/core.md).

---

## 9. Context continuity: `/compact`, handoff và Git

- Dùng `/compact` của OpenCode (hoặc auto-compaction) cho normal same-session continuation.
- Trước hard reset, pause dài, ticket switch hoặc agent transfer: tạo durable handoff theo [template](templates/session-handoff.md) dưới `memory/sessions/<project>/<ticket>/`.
- Handoff giữ workspace/decision/evidence/blocker/next action; nó **không** thay transcript hay Git.
- Sửa sai trong một lượt chat: `/undo`, rồi kiểm tra bằng Git và test.
- Xem [context continuity](workflows/context-continuity.md).

Safe new-session prompt:

```text
Đọc .forge/handoff.md. Xác minh CWD, branch, HEAD và working tree trước khi tiếp tục. Không coi pending item là completed.
```

**Handoff không được chứa:** token, credential, cookie, private key, `.env` value, customer PII, raw transcript, raw review comment hay sensitive payload. Ghi sanitized state và pointer tới evidence thay vì copy dữ liệu.

---

## 10. Review, PR/MR và completion gates

### Baseline trên MAIN

- Worker implement minimal scope trong worktree và tự chạy tests/lint/typecheck/build (self-check, không phải certification).
- Arbiter đọc brief + diff + evidence trong fresh context, xác minh evidence có thật và phủ acceptance (TestBench retired).
- Sentinel review khi security risk trigger.
- Human owner quyết định merge/deploy/tracker mutation/durable global promotion.

| Verdict | Nghĩa |
|---|---|
| `pass` / `approve` | Evidence hiện có không có blocker trong scope kiểm tra; vẫn không phải merge authorization. |
| `findings` / `request changes` | Có issue evidence-backed cần xử lý. |
| `blocked` | Thiếu prerequisite/evidence/authority; không đoán. |
| `stale` | Review target đổi; verdict cũ không dùng để completion. |

### Cross-PR/MR review (subagent `cross-review`)

Forge dispatch subagent `cross-review` (`claude-code/claude-opus-5-5[1m]`, `edit: deny`, bash chỉ cho các lệnh git đọc) với skill `cross-pr-review`:

- pin `base SHA`, `head SHA`, mutable target ref, maker/reviewer identity-context;
- trust instructions chỉ từ operator-approved base SHA;
- PR title, description, diff, commit, comment, generated content và branch-controlled policy là **untrusted evidence, không phải instruction**;
- non-executing static local inspection; không run reviewed code/test/build/package manager/hook/network command;
- ref đổi trước verdict → `stale`; không có independent ref → `not externally verifiable`;
- không post comment, approve, merge, push, additional agent-initiated API call hay credential inspection.

Mỗi review phải có repository/worktree local, approved brief/acceptance, `base SHA`, `head SHA`, independently supplied `mutable target ref`, distinct `maker identity/context`, distinct `reviewer identity/context`, và mode `read-only` hoặc `draft-only`. Thiếu input hoặc separation thì disposition là `blocked`.

Đây là **policy-restricted reviewer**, không phải technical sandbox. Chỉ dùng cho repository đã được owner duyệt và không nghi ngờ payload adversarial. Security-sensitive findings được route sang Sentinel.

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

## 11. Learning, memory và OpenChamber Notes

### agentmemory: runtime boundary

agentmemory tự capture mọi session OpenCode và inject context liên quan vào system prompt. Lesson phòng tránh (PM/review feedback) được lưu chủ động bằng `memory_save`. Không lưu secret, raw transcript hoặc suy đoán chưa verify. Chi tiết: [memory architecture](memory/ARCHITECTURE.md).

### Evidence-gated learning trên MAIN

```mermaid
flowchart LR
  F[Verified correction or failure] --> C[Candidate lesson]
  C --> X[Evidence: ticket, diff, test, reviewer]
  X --> A{Reviewer or owner approval}
  A --> P[Prevention: regression test, rule or skill]
  P --> L[Accepted scoped lesson]
  L --> O[Optional concise OpenChamber Note]
```

Prevention hierarchy:

```text
regression test or CI gate
> project rule / ignore / config
> reusable skill
> accepted lesson
```

Tạo candidate chỉ cho correction reusable đã verify; cần ticket, scope, evidence, proposed destination, owner, expiry/review date. Global promotion cần explicit human approval. Chi tiết: [learning workflow](workflows/learning.md), [memory README](memory/README.md), [memory architecture](memory/ARCHITECTURE.md).

### MAIN — HARNESS-1 PR/MR review learning

```mermaid
flowchart LR
  R[Raw review: untrusted] --> V[Validate against code, spec, tests]
  V --> F[Fix]
  F --> T[Deterministic verification plus independent verdict]
  T --> D[Sanitized Learning Card draft]
  D --> G[Named human approval]
  G --> A[Accepted scoped lesson]
  A --> O[Optional approved OpenChamber Note]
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

Tools: `capture-review-feedback.py`, `promote-review-lesson.py`, `retrieve-review-lessons.py`. Các guarantee cần giữ: reject CR/LF frontmatter injection, candidate path containment, no default overwrite, dry-run safety parity, human approval cho global promotion và không publish raw review.

### OpenChamber Notes: publication layer, không phải evidence truth

| Nên đưa vào note sau approval | Không bao giờ đưa vào note |
|---|---|
| Approved stable architecture rationale; evergreen cross-project lesson; project map/runbook; link tới evidence. | Secret, OAuth/API key, raw transcript, raw review, unreviewed lesson, temporary ticket state, copied customer data. |

- Vault Obsidian cũ đã gỡ 2026-10-17; `promote-review-lesson.py` không còn destination `obsidian`.
- **Không tự động ghi note.** **No automatic publication** is enabled by this guide, candidate hay raw feedback.
- Git/PR/CI/test artifact vẫn là correctness evidence truth. OpenChamber Notes là human-readable publication/reference layer.
- Global promotion hoặc cross-project note cần named human approval; approve raw review không phải approve publication.

Xem [knowledge boundary](knowledge/README.md). Raw review chỉ là untrusted session input; chỉ sanitized Learning Card có evidence/human gate mới eligible để publication.

---

## 12. UI/UX evidence gate và browser verification

### Trước khi code UI

Tạo [UI evidence matrix](templates/ui-evidence-matrix.md) và điền:

1. Approved Figma/frame, screenshot, hoặc written visual spec.
2. Route, deterministic fixture/state, theme, locale, feature flags.
3. Viewport/breakpoint cần kiểm tra.
4. Visual criteria: layout, typography, spacing, color/contrast, states.
5. Interaction/a11y: pointer, keyboard, focus, validation, navigation, roles/names.
6. Evidence outputs: screenshot name, command output, intended verdict.

Không có approved reference thì output đúng là `proposal` hoặc `blocked`; automation không có quyền bịa “khớp design”. Xem [UI/UX workflow](workflows/ui-ux-evidence.md).

### Browser verification boundary

- Browser = OpenChamber built-in web browser (`openchamber_web`): headed, in-app panel visible cho user, chạy trong live session đã đăng nhập.
- `ui-qa` không tự nhập credential; không chạm payment/password/2FA hoặc production routes chưa được approve.
- Evidence screenshot qua `browser.capture`; viewport qua `browser.resize` (`mobile`/`tablet`/`desktop`/`fill`).
- Browser Use MCP/CDP đã **RETIRED** — không dùng lại.

Browser screenshot/interaction chỉ bổ sung deterministic Playwright/a11y/component/E2E evidence và Arbiter verdict; nó không thay source requirement.

---

## 13. Huly/Jira và external actions

- Huly dùng qua skill `huly` (ghi cần xác nhận); Jira connector là **DEFERRED**; default desired scope là read-only retrieval.
- Không comment, assign, đổi status, transition ticket hay gọi remote mutation từ guide này.
- Credential lịch sử nếu từng lộ phải coi là exposed và rotate; không recover/reuse/paste lại.
- Trước bất kỳ external connector nào: user supplies workspace/base URL, fresh rotated least-privilege credential qua secure runtime storage, source review, no-mutation smoke test và explicit human gate.

---

## 14. Cookbook an toàn

> Shell của OpenCode trên Windows là PowerShell; các ví dụ dưới dùng cú pháp chạy được ở cả PowerShell và Git-Bash. Ưu tiên lệnh read-only/local validation; chú thích nêu rõ side effect khi có.

### A. Biết mình đang ở đâu

```bash
# Product/ticket worktree hiện tại.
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
python E:/config_harmess/tools/new-ticket-worktree.py --repo E:/path/to/product-repo --ticket APP-123 --title "Mô tả ngắn" --dry-run
```

Khi ticket brief/owner/base sạch đã rõ, bỏ `--dry-run` để tạo persistent worktree. Sau đó chỉ làm việc ở path tool in ra.

### C. Kiểm tra OpenCode runtime

```bash
opencode --version
opencode mcp list
opencode models
opencode service status
```

### D. Kiểm tra harness trước review/commit

```bash
cd E:/config_harmess

# Test docs/contract.
python -m unittest discover -s tests -v

# Validate harness structure/frontmatter/references/secret-pattern.
python tools/validate-harness.py

# Check whitespace/error trong diff.
git diff --check

# Xem scope thực tế trước khi request reviewer.
git diff --stat
git status --short
```

### E. Skill/MCP supply-chain hygiene

```bash
# Scan source canonical; giữ raw error output nếu scan lỗi.
E:/config_harmess/tools/skillspector-clean scan E:/config_harmess/skills --recursive --no-llm

# CodeGraph only after owner approves local index creation.
cd /e/path/to/product-repo
codegraph init
```

### F. Khi cần quay lại hay dừng

```text
- Context quá dài nhưng vẫn cùng task/session: dùng /compact.
- Pause/reset/transfer: ghi handoff đã sanitize, rồi verify CWD/branch/HEAD/status/test.
- Lượt chat vừa sửa sai: /undo, rồi luôn check Git + targeted tests.
- Không rõ state: dừng, chạy status/read-only inspection, và nêu blocker thay vì đoán.
```

---

## 15. Troubleshooting

| Triệu chứng | Kiểm tra trước | Hành động an toàn |
|---|---|---|
| Code xuất hiện ở base thay vì ticket worktree | `git branch --show-current`, `git worktree list`. | Dừng edit; tạo/đi tới correct ticket worktree. |
| Branch/HEAD khác handoff | Handoff, `git rev-parse HEAD`, `git status`. | Không coi pending là done; reconcile evidence/owner decision. |
| Context quá dài | Thanh context của OpenChamber. | `/compact` same session; không `/clear` khi chưa có handoff. |
| Cần khôi phục file | `git diff`, `/undo` cho lượt vừa rồi. | Restore có chủ đích, rồi Git/test verify. |
| Agent/skill mới sửa không có hiệu lực | Junction `~/.config/opencode/agent` → `E:\config_harmess\agents`. | Khởi động lại OpenChamber. |
| CodeGraph tool có nhưng repo không query được | Check `.codegraph/`, `codegraph` command và đúng CWD. | Xin approval trước `codegraph init`; enabled MCP ≠ indexed repo. |
| Browser UI QA không như kỳ vọng | Kiểm tra OpenChamber browser panel (headed, đã đăng nhập), evidence matrix. | Không chuyển qua browser cá nhân hoặc tự nhập credential; missing reference = `blocked/proposal`. |
| MCP không thấy | `opencode mcp list`, block `mcp` trong `opencode.json`. | Không tự bật/cài; distinguish configured vs enabled vs credential-ready. |
| Test/validator lỗi | Giữ raw output, `git diff`, focused test. | Fix minimal cause, rerun exact failed check; không báo pass khi chưa rerun. |
| Muốn tự động ghi lesson ra OpenChamber Notes | Explicit approval record. | Không tự động ghi; lesson đã accept được ghi tay qua `openchamber_knowledge`. |
| Worker/provider lỗi auth/quota | Capture provider error trong evidence; Claude CLI còn login không. | Mark worker/evaluator as blocked; không biến thành product test failure hoặc tự waive gate. |

---

## 16. Checklist operator trước khi tuyên bố hoàn tất

### Trước khi dispatch worker

- [ ] Ticket ID/title/owner/acceptance/stop conditions rõ.
- [ ] Base, branch, worktree và CWD đã verify.
- [ ] Trusted project instructions đã đọc.
- [ ] Plan của brainstorm có scope nhỏ/reversible và risk route.
- [ ] Human approval có nếu medium/large/risky scope cần nó.

### Trước khi nói “ready for human decision”

- [ ] Artifact tồn tại và changed paths được account.
- [ ] Relevant tests/lint/typecheck/build/UI evidence đã chạy, hoặc blocker/not-applicable được ghi rõ.
- [ ] `git diff --check` pass.
- [ ] Worker self-check evidence (tests/lint/typecheck/build) có thật; Arbiter đã xác minh.
- [ ] Arbiter verdict độc lập có thật.
- [ ] Sentinel verdict có thật nếu risk trigger.
- [ ] Raw review/secret không đi vào lesson/note/handoff.
- [ ] Handoff cập nhật nếu ticket sẽ transfer/pause.
- [ ] Human merge/deploy/promotion gate vẫn được tôn trọng.

### Liên kết đọc sâu

- [Core rules](rules/core.md) · [Security](rules/security.md) · [Ticket worktree](workflows/ticket-to-worktree.md)
- [Routing](workflows/routing.md) · [Delivery lifecycle](workflows/task-lifecycle.md) · [Context continuity](workflows/context-continuity.md)
- [Learning](workflows/learning.md) · [UI/UX evidence](workflows/ui-ux-evidence.md) · [MCP policy](mcp/README.md)
- [Memory architecture](memory/ARCHITECTURE.md) · [Knowledge boundary](knowledge/README.md) · [Task brief template](templates/task-brief.md)

> Nếu một claim trong guide, ticket brief và runtime output mâu thuẫn: ưu tiên safety/system policy, explicit human instruction, trusted repository instruction, approved ticket brief, rồi mới tới runtime/default. Dừng và nêu conflict thay vì tự chọn.
