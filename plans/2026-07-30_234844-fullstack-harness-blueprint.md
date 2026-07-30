# Global Full-Stack AI Harness — Brainstorm & Implementation Plan

> **Trạng thái:** DRAFT — chỉ thiết kế, chưa cài skill/MCP/agent, chưa sửa Hermes runtime.
>
> **Source of truth dự kiến:** `E:\config_harmess`
>
> **Nguyên tắc:** Superpowers điều khiển process; Harness Engineering thiết kế context/tool/proof; Loop Engineering định nghĩa goal/verify/stop; Ponytail chống over-engineering.

## 0. Operating principles

1. **Không giải thích lại** — durable context phải nằm trong vault/repo/handoff, không phụ thuộc trí nhớ của một chat.
2. **Decision-first** — ghi quyết định, trade-off và acceptance trước khi code; code là hệ quả.
3. **Evidence over assertion** — test/build/lint/typecheck output và reproducible commands mới là truth.
4. **Boring is beautiful** — ưu tiên giải pháp quen thuộc, đơn giản, dễ rollback; clever code là technical debt trừ khi có evidence chứng minh cần thiết.
5. **Ticket-first isolation** — công việc bắt đầu từ named Huly/Jira ticket; mỗi ticket code change có branch + git worktree riêng.

### Durable context authority

```text
Huly/Jira          = requirement/status/owner nguồn
Repo AGENTS/ADR    = project rules + technical decisions nguồn
Git + CI/tests     = implementation/evidence nguồn
ObsidianMind       = cross-project knowledge và durable human notes
Forge handoff      = session continuity, không thay các nguồn trên
```

Không copy toàn bộ ticket vào nhiều nơi. Handoff chỉ giữ ticket id/title/URL, acceptance snapshot cần thiết, decisions, evidence và next step.

## 1. Goal

Xây một bộ cấu hình global, Markdown-first cho full-stack development có:

- một agent cha full-stack dùng thường xuyên;
- agent cha chuyên testing và security, chỉ gọi khi cần;
- Sol làm brain/planner/reviewer, Grok 4.5 làm implementation worker theo effort;
- maker khác evaluator;
- TDD, verification và human gate rõ ràng;
- OCR và Codex Security chạy có điều kiện theo risk, không tiêu quota cho task nhỏ;
- CodeGraph là code-intelligence mặc định;
- RTK giảm terminal noise nhưng giữ raw output khi lỗi;
- Forge Memory có governance để học từ lỗi đã xác minh, không lặp lại lỗi cũ;
- Git, tests, repo-local `AGENTS.md`/ADR và ObsidianMind vẫn là durable external state.

## 2. Kiến trúc đề xuất

### 2.1 Agent cha và alias

| Alias gọi | Tên | Vai trò |
|---|---|---|
| `/forge` | **Forge** | Main full-stack orchestrator: intake → discovery → brainstorm/spec/plan → approval → dispatch → verify → review → finish |
| `/testbench` | **TestBench** | Test orchestrator: strategy, test matrix/data, unit/integration/API/E2E, flaky/repro, evidence |
| `/sentinel` | **Sentinel** | Security orchestrator: threat surface, Codex Security/SAST, validation, severity, remediation plan |
| nội bộ | **Arbiter** | Fresh-context independent reviewer; không implement feature |

`Forge` được đề xuất vì khớp với Forge Memory. Tên kỹ thuật trong file vẫn rõ nghĩa: `forge-fullstack`, `testbench-testing`, `sentinel-security`, tránh phụ thuộc vào tên thương hiệu.

### 2.2 Ranh giới trách nhiệm

```text
Human
  └─ goal, acceptance criteria, architecture/risk decision, approve spec/plan

Forge / TestBench / Sentinel (parent brain)
  └─ classify difficulty + risk, tạo spec/plan/verifier, chọn worker/gate

Grok worker (maker)
  └─ implement trong worktree, TDD, chạy local checks, trả evidence

Deterministic evaluator
  └─ format/lint/typecheck/unit/integration/e2e/build

Arbiter / OCR / Sentinel (independent evaluators)
  └─ spec compliance, code quality, regression, security khi có trigger

Human gate
  └─ approve merge/deploy, bắt buộc cho auth/payment/migration/prod/destructive
```

Worker không bao giờ tự declare `done`. `Done` chỉ do parent kết luận sau evidence và independent review theo policy.

## 3. Folder tree đề xuất

```text
E:\config_harmess\
├── README.md
├── MANIFEST.md
├── ARCHITECTURE.md
├── CHANGELOG.md
├── agents\
│   ├── parents\
│   │   ├── forge-fullstack\AGENT.md
│   │   ├── testbench-testing\AGENT.md
│   │   └── sentinel-security\AGENT.md
│   ├── workers\
│   │   ├── grok-worker-low\AGENT.md
│   │   ├── grok-worker-medium\AGENT.md
│   │   └── grok-worker-high\AGENT.md
│   └── evaluators\
│       ├── arbiter-reviewer\AGENT.md
│       └── deterministic-verifier\AGENT.md
├── workflows\
│   ├── shared\
│   │   ├── task-intake.md
│   │   ├── difficulty-risk-routing.md
│   │   ├── approval-gates.md
│   │   ├── definition-of-done.md
│   │   └── learning-gate.md
│   ├── fullstack\
│   │   ├── workflow.md
│   │   ├── brainstorm-spec-plan.md
│   │   └── implementation-review-finish.md
│   ├── testing\workflow.md
│   └── security\workflow.md
├── skills\
│   ├── core\
│   │   ├── superpowers\SKILL.md
│   │   ├── ponytail\SKILL.md
│   │   └── harness-loop-principles\SKILL.md
│   ├── frontend\
│   ├── backend\
│   ├── testing\
│   ├── review\
│   ├── security\
│   ├── memory\
│   └── ui-ux\
├── mcp\
│   ├── README.md
│   ├── codegraph.md
│   ├── codebase-memory-mcp.md
│   ├── browser-playwright.md
│   ├── github.md
│   ├── ticketing-huly-jira.md
│   └── selection-policy.md
├── tools\
│   ├── rtk.md
│   ├── open-code-review.md
│   ├── codex-security.md
│   └── skillspector.md
├── rules\
│   ├── global.md
│   ├── least-privilege.md
│   ├── tdd.md
│   ├── worktree-isolation.md
│   ├── quota-budget.md
│   └── no-self-approval.md
├── frontend\
│   ├── react-next-typescript.md
│   ├── accessibility.md
│   ├── design-system.md
│   └── ui-ux-trigger.md
├── backend\
│   ├── api-contract.md
│   ├── data-migration.md
│   ├── error-observability.md
│   └── integration-boundaries.md
├── testing\
│   ├── test-pyramid.md
│   ├── playwright-e2e.md
│   ├── api-testing.md
│   └── flaky-test-policy.md
├── review\
│   ├── spec-compliance.md
│   ├── code-quality.md
│   ├── ocr-trigger-policy.md
│   └── review-verdict-schema.md
├── security\
│   ├── trigger-policy.md
│   ├── threat-surface-checklist.md
│   ├── codex-security-policy.md
│   └── skill-supply-chain.md
├── memory\
│   ├── README.md
│   ├── governance.md
│   ├── lesson-schema.md
│   ├── routing-policy.md
│   ├── inbox\
│   ├── lessons\
│   ├── decisions\
│   ├── incidents\
│   ├── sessions\
│   │   └── <project>\<ticket-id>\<timestamp>-handoff.md
│   └── archive\
├── templates\
│   ├── AGENTS.md
│   ├── task-brief.md
│   ├── ticket-context.md
│   ├── session-handoff.md
│   ├── spec.md
│   ├── implementation-plan.md
│   ├── adr.md
│   ├── review-report.md
│   └── lesson-candidate.md
├── integrations\
│   ├── hermes\runtime-mapping.md
│   ├── obsidian\obsidianmind-policy.md
│   └── git\repo-adoption.md
├── sources\
│   ├── provenance.md
│   ├── licenses.md
│   └── pinned-versions.md
└── plans\
    └── 2026-07-30_234844-fullstack-harness-blueprint.md
```

### Cách tránh trùng lặp

- `skills/` chứa instruction có trigger rõ để agent load.
- `frontend/`, `backend/`, `testing/`, `review/`, `security/` chứa policy/playbook domain, được skill tham chiếu.
- `workflows/` chỉ chứa state machine và gate, không lặp domain knowledge.
- `agents/` chỉ định identity, authority, model routing và tool permissions.
- `memory/` không được dùng để thay thế rule/test/ADR.

## 4. Markdown-first nhưng runtime vẫn cần adapter

Markdown không tự biến thành Hermes profile, MCP hoặc model config. Vì vậy:

1. `E:\config_harmess` là canonical, nên là một Git repository.
2. Skills Markdown sẽ được expose global bằng junction/symlink hoặc cơ chế install được kiểm chứng, không copy thủ công nhiều bản.
3. MCP Markdown chỉ là source declaration/policy; activation thực tế phải đi qua `hermes mcp add/configure/test` và Hermes runtime config.
4. Model/provider/tool permissions cần runtime mapping; không lưu secret/token trong Markdown hoặc Git.
5. Mỗi activation phải có drift check giữa source Markdown và runtime.
6. Nếu ổ `E:` không mount, Hermes phải fail-soft: bỏ custom harness thay vì crash.

Không hand-edit `config.yaml`; mọi thay đổi Hermes sẽ dùng CLI chính thức.

## 5. Difficulty/risk routing

Chấm theo sáu trục: blast radius, số module/file, ambiguity, reversibility, data/security sensitivity và testability.

| Tier | Ví dụ | Brain | Maker | Evaluator |
|---|---|---|---|---|
| T0 Trivial | typo, 1–2 dòng, docs/config nhỏ | Bootstrap Sol low giữ nguyên; không delegation | parent có thể sửa trực tiếp | targeted deterministic check; không OCR/security |
| T1 Standard | change nhỏ, ít file, contract rõ | Sol low | Grok 4.5 low khi cần; parent có thể làm direct nếu spawn cost lớn hơn task | lint/typecheck/test liên quan; review lightweight |
| T2 Moderate | nhiều file/module, API/UI flow | Sol medium | Grok 4.5 medium | full relevant checks + fresh Sol low review; OCR theo trigger |
| T3 Hard | cross-layer/refactor/complex integration | Sol high | Grok 4.5 high, worktree | fresh Sol review + OCR + full checks |
| T4 Critical | auth/payment/permission/migration/prod/destructive | Sol high + human checkpoints | Grok high, phạm vi giới hạn | Sentinel + Codex Security + fresh review + human merge/deploy gate |

Override lên T4 nếu có auth, authorization, payment, secrets, PII, SQL/data migration, file upload/path handling, command execution, production infrastructure hoặc destructive action.

### Sol bootstrap selector

- Human-facing role là `sol-bootstrap`, model vẫn là `gpt-5.6-sol`; `minimal` là reasoning effort chứ không phải model slug `gpt-5.6-sol-minimal`.
- Yêu cầu mong muốn là `reasoning_effort=minimal`, nhưng transport OpenAI Codex hiện tại của Hermes clamp `minimal → low` vì Codex backend không nhận minimal. Vì vậy effective bootstrap hiện tại phải được ghi trung thực là **Sol low**, không báo giả là minimal.
- `sol-bootstrap` làm intake/classify; sau đó có thể giữ low hoặc dispatch fresh Sol low/medium/high cho brainstorm/spec/plan theo ambiguity, risk và blast radius.
- Routing phải tự động; user không chỉnh effort tay.
- Plain `sol` không truyền effort là provider-default/auto mode, không phải một bậc trong ordered ladder.
- Nếu OpenAI OAuth route sau này hỗ trợ minimal thật, capability test có thể hạ bootstrap xuống minimal mà không đổi workflow contract.
- Direct provider ưu tiên: OpenAI ChatGPT OAuth cho Sol/Luna, xAI OAuth cho Grok. 9Router chỉ fallback khi route/model cần thiết không hoạt động trực tiếp.
- **Luna operations lane:** `gpt-5.6-luna` với effort low xử lý công việc dài hạn nhưng low-risk: spec/Markdown/docs, task brief, worktree/branch, Git/GitHub/PR/Merge Request preparation và evidence formatting. Luna không quyết định architecture/security, không implement production-risk và không tự merge/deploy/mutate ticket.

### Hai trục routing độc lập

Brain effort và worker effort không ghép cứng theo tier:

```text
Brain selector  = độ khó hiểu đúng bài toán, ambiguity, architecture, risk
Worker selector = độ khó thực thi subtask cụ thể, số file, coupling, test burden
```

Ví dụ hợp lệ:

- Sol high → Grok low: quyết định kiến trúc/security khó nhưng patch implementation rất nhỏ.
- Sol low → Grok medium: requirement rõ nhưng thay đổi cơ khí qua nhiều file và tests.
- Sol medium → nhiều worker với low/medium khác nhau: mỗi subtask được classify độc lập.
- Sol high → Grok high: chỉ khi cả reasoning lẫn implementation đều khó.

Parent phải ghi lý do chọn effort cho từng worker trong dispatch brief; không dùng mapping máy móc `Sol low = Grok low`, `Sol medium = Grok medium`, `Sol high = Grok high`.

### Runtime constraint cần thiết kế đúng

Hermes `delegate_task` có thể pin toàn bộ child sang Grok và cho từng child effort low/medium/high. Tuy nhiên khi pin delegation sang Grok, Sol reviewer không thể dùng cùng đường delegation đó. Independent Sol review nên chạy bằng fresh isolated Hermes process/profile với explicit `openai-codex/gpt-5.6-sol`, read-only toolsets và fresh context. Main Sol tự review chỉ là fallback, không đạt mức độc lập cao nhất.

## 6. Ticket/worktree protocol

```text
Read Huly/Jira ticket
→ capture ticket id/title/URL + acceptance snapshot
→ check existing branch/worktree for same ticket
→ create isolated branch + worktree
→ discovery/decision/spec/plan inside worktree
→ human approval
→ implementation
```

Naming convention dự kiến:

```text
branch:   ticket/<TICKET-ID>-<slug>
worktree: <worktree-root>/<repo>/<TICKET-ID>-<slug>
```

Worktree creation phải kiểm tra base branch, dirty state, duplicate ticket worktree và `.gitignore` nếu worktree nằm trong project tree. Không dùng `E:\config_harmess` để chứa source worktree; root worktree là cấu hình riêng theo từng máy/repo.

Ticket connector mặc định read-only: đọc title/description/acceptance/comments liên quan. Update status, comment, assign hoặc transition Jira/Huly là side effect và cần explicit approval. Nếu chưa có MCP/API phù hợp, browser/direct URL là fallback; không đưa token vào Markdown.

## 7. Workflow full-stack chuẩn

```text
Intake
→ Discovery
→ Brainstorm
→ Spec
→ Human approval
→ Implementation plan
→ Human approval (task Moderate+)
→ Worktree + TDD implementation
→ Deterministic verification
→ Independent review
→ Selective OCR/Security/UI-E2E gates
→ Fix/reverify loop (max 2)
→ Human merge/deploy gate khi cần
→ Learning gate
→ Finish
```

Mỗi task lớn dùng schema:

```markdown
## Goal
- End state cần đạt

## Acceptance criteria
- User-visible behavior
- API/data contract
- Edge cases

## Verification
- Unit
- Integration/API
- E2E khi có critical user flow
- Lint/typecheck/build

## Stop conditions
- Tất cả required gates pass
- Blocked, cần human decision
- Vượt budget/max turns/max two fix loops
```

## 8. Selective quality/security gates

### OCR chạy khi

- tier T2 trở lên và diff non-trivial;
- cross-module/API contract/refactor;
- reviewer deterministic hoặc Sol phát hiện ambiguity;
- trước merge của task T3/T4.

Skip OCR cho docs-only, typo, config thuần và change cực nhỏ đã có deterministic evidence đầy đủ.

### Codex Security/Sentinel chạy khi

- có security override T4;
- task thay đổi trust boundary, auth, permission, input parsing, DB query, secret, upload/path, shell, dependency nhạy cảm;
- user yêu cầu audit/security review.

Security không chạy mặc định cho mọi task. Static cheap checks có thể luôn chạy; scan LLM/quota-heavy chỉ chạy theo trigger.

### UI/UX Pro Max chạy khi

- task tạo hoặc thay đổi layout/component/page/design system/interaction/accessibility;
- không load cho backend-only, refactor logic hoặc docs không liên quan UI.

## 9. Context compression, checkpoint và session continuity

### Hermes native hiện có

- `/compress` và alias `/compact`: AI-summary middle history để giảm context.
- Automatic compression đang enabled; config hiện tại dùng threshold `0.50`, target ratio `0.20`, bảo vệ tối thiểu 20 recent messages và `in_place: true`.
- Gateway có hygiene safety net ở khoảng 85% context.
- In-place compaction giữ nguyên session id, thay middle bằng structured summary; old turns bị soft-archive trong `state.db`, vẫn searchable/recoverable, không bị xóa.
- `/clear` tạo session mới; không cần dùng sau native in-place `/compact`.
- Hermes checkpoints là filesystem shadow-git rollback trước file mutations (`/rollback`), **khác** context compaction. Checkpoints hiện đang disabled và sẽ được đánh giá bật trong implementation phase.

### Khoảng trống so với yêu cầu

Built-in `/compact` không mặc định ghi summary thành Markdown dưới `E:\config_harmess`. Summary sống trong session store. `/clear` cũng không tự đọc lại một external summary file.

### Context Handoff Protocol đề xuất

```text
Before manual compact / hard reset / session handoff
→ Forge writes structured handoff Markdown
→ verify handoff completeness
→ /compact and continue same session (preferred)
OR /new only when hard reset is necessary
→ new session loads AGENTS + ticket handoff + repo decisions
```

Handoff path:

```text
E:\config_harmess\memory\sessions\<project>\<ticket-id>\
  <YYYY-MM-DD_HHMMSS>-handoff.md
```

Handoff schema phải có: ticket, repo/base/branch/worktree, goal, accepted decisions, constraints, completed/in-progress/blocked, changed/relevant files, exact verification commands + outputs, current errors, next atomic action, lesson candidates và references đến ADR/Obsidian.

### Automation options

1. **Phase A an toàn:** native auto/in-place compression + explicit `/handoff` skill ghi file trước hard reset; không `/clear` sau mỗi compact.
2. **Phase B:** export full/audit transcript bằng `hermes sessions export --format md --session-id ... <E:\...>` khi cần.
3. **Phase C tùy chọn:** custom Hermes plugin/listener cho `session:compress` event để mirror structured summary ra ổ E. Đây cần code/plugin runtime, không thể đạt bằng Markdown thuần; chỉ làm sau E2E test và fail-soft khi ổ E mất.

Không tự `/clear` ngay sau `/compact`: làm vậy vứt bỏ protected recent tail và tăng rủi ro mất context. Hard reset chỉ dùng khi context đã nhiễm, đổi ticket, đổi trust boundary hoặc user chủ động yêu cầu.

## 10. Forge Memory v2 — học từ lỗi có governance

### Không lặp lại lỗi Forge cũ

Không dùng regex bắt một đoạn sau keyword rồi tự promote. Không để một session bất kỳ tự ghi lesson global. Không nạp toàn bộ lessons vào mọi prompt.

### Learning pipeline

```text
Verified signal
→ structured candidate in memory/inbox
→ independent validation + dedup
→ human approval cho global lesson
→ promote theo scope/tag
→ convert thành enforcement mạnh nhất có thể
→ canary/audit
```

### Signal hợp lệ

- user correction rõ ràng;
- failing test/repro đã chứng minh root cause;
- reviewer blocker đã được fix và re-verify;
- production/CI incident có evidence;
- cùng pattern sai lặp lại từ hai task trở lên.

### Lesson schema tối thiểu

- id, timestamp, source session/task;
- scope: global/project/frontend/backend/testing/security/tool;
- trigger/context;
- mistake/root cause;
- correction;
- evidence và verification command;
- prevention;
- confidence;
- status: candidate/accepted/rejected/superseded;
- owner/reviewed-by và expiry/review date.

### Prevention ladder

Mỗi lesson accepted phải được chuyển thành một enforcement artifact nếu có thể:

1. regression test/check/lint rule — mạnh nhất;
2. workflow gate hoặc tool guard;
3. sửa skill/rule/AGENTS/ADR;
4. memory note — chỉ khi không thể enforce bằng máy.

Chỉ ghi memory mà không thay verifier/rule thường không đủ để ngăn tái phạm.

### Loading policy

- load theo project/domain/tag và task risk;
- ưu tiên 5–10 lesson liên quan nhất;
- global accepted lessons mới có thể áp dụng cross-project;
- candidate không được inject vào normal task;
- review định kỳ để archive/supersede lesson stale.

## 11. Repo/tool adoption

### Adopt sớm

- Superpowers core, Ponytail guardrail;
- selected Matt Pocock TypeScript/React/Next skills;
- CodeGraph mặc định;
- RTK terminal compression;
- SkillSpector trước mọi third-party skill/MCP;
- Playwright/E2E và Open Code Review theo policy;
- Codex Security theo security trigger;
- Obsidian skills cho ObsidianMind.

### Hoãn/pilot sau

- codebase-memory-mcp: benchmark thay CodeGraph, không chạy song song mặc định;
- OpenWiki: chỉ code mode, docs trong Git, CI tạo PR và human review;
- Headroom: chỉ sau khi có token/cost baseline;
- Claude-Mem: không chạy song song Forge Memory;
- SkillClaw: chỉ sau khi memory/skill governance trưởng thành;
- system-prompts-leaks: research/red-team only.

## 12. Implementation phases sau khi user duyệt

### Phase 0 — Confirm decisions và backup

- xác nhận root folder spelling;
- xác nhận naming agent;
- xác nhận Sol effort policy;
- snapshot Hermes state hiện tại;
- init Git ở `E:\config_harmess` nếu được duyệt.

### Phase 1 — Scaffold và contracts

- tạo folder tree + root docs;
- viết global rules, routing, DoD, approval gates;
- viết task/spec/plan/review/lesson templates;
- validate Markdown links và không có secret.

### Phase 2 — Parent agents và workflows

- tạo Forge/TestBench/Sentinel/Arbiter definitions;
- tạo fullstack/testing/security state machines;
- add budget, stop conditions, fail-closed verdict schema;
- smoke-test bằng synthetic T0/T2/T4 tasks, chưa sửa project thật.
- smoke-test ticket → branch/worktree naming, duplicate prevention và cleanup.

### Phase 3 — Skills và supply-chain

- pin source/version/license;
- scan SkillSpector;
- import/chọn lọc Superpowers, Ponytail, Matt Pocock, UI/UX, testing skills;
- loại bỏ flow trùng lặp và prompt bloat;
- junction/install vào Hermes global skill path.

### Phase 4 — Routing và isolation

- configure Sol parent + Grok delegation;
- thiết lập worker efforts low/medium/high;
- tạo isolated Sol reviewer path/profile;
- worktree isolation, least privilege, max concurrency/budget;
- verify provider/model thực tế bằng usage report, không chỉ tin config.

### Phase 5 — MCP/tools

- CodeGraph mặc định; test index/query/change sync;
- RTK với raw-output fallback khi fail;
- Playwright/browser theo task;
- OCR/Codex Security selective policies;
- MCP health, permission và prompt-size audit.

### Phase 6 — Forge Memory v2

- inbox + structured candidate schema;
- validator, dedup, promotion và routing policies;
- human approval cho global lessons;
- learning-gate cuối task;
- canary đo malformed/stale/duplicate rate;
- thử bằng một lỗi giả lập và chứng minh task sau load đúng lesson.
- triển khai handoff Markdown Phase A; kiểm chứng native `/compact` tiếp tục cùng session.
- chỉ pilot event-driven summary mirror sau khi Phase A ổn.

### Phase 7 — End-to-end acceptance

Chạy tối thiểu ba scenario:

1. T0: sửa nhỏ — không spawn thừa, targeted checks pass.
2. T2: full-stack feature — approval → Grok worktree → checks → independent review.
3. T4: auth/security change — Sentinel/Codex Security/human gate kích hoạt.

Đo: model/provider/effort thực dùng, số tool calls, token, elapsed time, test evidence, false gate, prompt size và lesson retrieval relevance.

## 13. Validation/acceptance criteria của harness

- source of truth chỉ có một bản tại `E:\config_harmess`;
- không secret trong Markdown/Git;
- global skills gọi được ở session mới;
- task routing chọn đúng Sol/Grok effort;
- T0 không gọi OCR/security/worker không cần thiết;
- T2/T3 maker khác reviewer;
- T4 luôn có security + human gate;
- worker không thể declare final done;
- failed command vẫn truy cập được raw output dù RTK nén;
- CodeGraph query đúng repo và index sync sau edit;
- accepted lesson có evidence và prevention artifact;
- malformed/stale candidate không được inject;
- restart Hermes vẫn hoạt động, ổ E mất thì fail-soft.
- mỗi Huly/Jira ticket có branch/worktree riêng hoặc explicit no-code exception.
- native compact giữ session continuity; hard reset có handoff file load được.
- handoff không mâu thuẫn với ticket/ADR/test evidence và không chứa secret.

## 14. Risks/trade-offs

- Markdown-only không đủ activate runtime; cần adapter và drift audit.
- E drive là single point of failure nếu không mount.
- Quá nhiều skills/rules gây prompt bloat và xung đột; phải progressive-disclosure.
- Superpowers + Matt Pocock full-flow bị overlap; chỉ import domain skills bổ sung.
- TDD tuyệt đối có thể không hợp generated/config/prototype; exceptions phải explicit.
- RTK/context compression có thể che debug evidence; fail path cần raw output.
- Auto-memory có thể biến lỗi thành rule sai; global promotion cần human approval.
- Independent Sol reviewer cần fresh process/profile vì delegated children được pin Grok.
- OCR/Codex Security là evaluator bổ sung, không thay tests/SAST/human review.
- Plain `sol` provider-default không có ordering chắc chắn so với explicit `sol low`; routing ladder nên dùng explicit effort.
- Auto-export sau compact cần plugin code và có thể race với session persistence; Phase A explicit handoff an toàn hơn.
- `/clear` sau mọi `/compact` làm mất protected recent context và không được dùng như default workflow.

## 15. Open decisions cần user duyệt

1. Giữ chính xác `E:\config_harmess` hay sửa tên thành `E:\config_harness`?
2. Duyệt tên: `Forge`, `TestBench`, `Sentinel`, `Arbiter` hay dùng tên thuần chức năng?
3. Duyệt `sol-bootstrap` với requested minimal nhưng effective low trên OpenAI Codex hiện tại; escalation low/medium/high và worker routing là trục độc lập?
4. Global lesson: bắt buộc human approve 100%, hay cho auto-promote project-local khi có test/repro mạnh?
5. TDD exception mặc định có gồm docs/config/generated code/prototype không?
6. CodeGraph sẽ là default ngay từ đầu và CBM chỉ benchmark sau chứ?
7. Muốn Git repository local-only hay có private remote để backup/sync?
8. Cho phép tạo junction từ Hermes skills directory sang ổ E chứ?
9. Duyệt Context Handoff Phase A trước, Phase C plugin mirror sau khi native compact E2E pass?
10. Worktree root mặc định muốn đặt cạnh từng repo hay tại một thư mục tập trung khác ngoài `config_harmess`?
11. Cần Huly workspace/base URL để thiết kế connector; access token không được lưu trong Markdown/Git và phải đi qua secret store/runtime env.

---

## Approval boundary

Chưa được duyệt thì không thực hiện Phase 0–7, không cài repo/skill/MCP, không sửa Hermes config, không tạo profile/junction/hook. File này là planning artifact duy nhất được tạo.
