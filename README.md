# Forge Harness

Bộ cấu hình agent cho OpenCode và Claude Code, dùng để làm việc full-stack theo ticket. Có **hai agent điều phối**, mỗi ticket chỉ giao cho một trong hai:

| Agent | Chạy ở đâu | Làm việc bằng | Khi nào dùng |
|---|---|---|---|
| **Pook** (ưu tiên) | Claude Code (terminal, T3 Code) | Skill và agent của **AgentKit** (`ak-*`), thêm 4 gate riêng: recall, UI, bảo mật, review độc lập | Mặc định cho ticket mới |
| **forge** | OpenCode | 14 subagent riêng của harness | Ticket anh đã giao cho forge thì forge làm tới cùng |

Cả hai dùng chung bộ nhớ dài hạn Hindsight (bank `pookchill`), các MCP (hindsight, codegraph, figwright, miro), quét skill bên thứ ba bằng `ak skills audit` và cùng bộ quy tắc cứng trong [`rules/global-AGENTS.md`](rules/global-AGENTS.md). Cả hai chỉ báo xong khi có bằng chứng (test, lint, build) và có một reviewer độc lập đồng ý. Không bao giờ merge; người review mới merge.

Repo này chỉ chứa rule, workflow, template và tool. Không chứa code sản phẩm, không chứa secret.

- [Pook trên AgentKit](#pook-trên-agentkit)
- [Forge và 14 subagent](#forge-là-gì)

---

## Pook trên AgentKit

[AgentKit](https://agentkit.best) (lệnh `ak`, bản stable 3.3.2) là bộ skill và agent cài vào Claude Code. Pook là agent chính của Claude Code (`claude --agent pook`), điều phối ticket qua skill và agent của AgentKit thay vì tự viết quy trình. Định nghĩa nằm ở [`claude-code/agents/pook.md`](claude-code/agents/pook.md); hook bảo vệ ở [`tools/pook_guard.py`](tools/pook_guard.py).

### Cách mở

| Cách | Lệnh |
|---|---|
| Terminal | `pook` (launcher nới ngân sách hiển thị skill để mọi skill đều có mô tả) |
| T3 Code | Provider `Pook`, launch args `--agent pook --settings E:/config_harmess/claude-code/pook-settings.json`; chọn model Opus 5.6, effort Medium |

Rồi gõ "làm ticket NEX-123". Pook không chạy trong OpenChamber, vì agent và hook của AgentKit chỉ có bên Claude Code.

### Luồng ticket

```mermaid
flowchart TB
    A([Ticket]) --> R["0. Recall Hindsight<br/>(chưa recall: hook chặn mọi thao tác)"]
    R --> I["1. Đọc ticket, đánh số AC<br/>Huly / Jira / GitHub"]
    I --> C["2. Phân loại<br/>độ khó · UI/Figma · bề mặt bảo mật"]
    C --> W["3. Worktree riêng"]
    W --> P{"4. Plan"}
    P -->|nhỏ| K
    P -->|vừa trở lên: ak-plan| AP{{"Anh duyệt plan"}}
    AP --> K["5. Code<br/>ak-cook / ak-fix"]
    K --> G["6. Gate trên đúng HEAD<br/>checks · ui-qa · ak-security · code-reviewer"]
    G -->|request changes, tối đa 3 vòng| K
    G -->|approve| S["7. Ship: mở PR/MR<br/>(không merge)"]
    S --> E([8. Lưu bài học + báo cáo])

    classDef human fill:#fff3cd,stroke:#d4a106,stroke-width:2px,color:#000
    class AP human
```

Phạm vi chỉ gồm các AC của ticket; việc ngoài AC thành ticket follow-up, không code. Bug thì `ak-debug` chứng minh nguyên nhân trước khi sửa. Ticket rủi ro cao (auth, thanh toán, migration, public API) chạy thêm `ak-plan red-team` và `validate`. UI có Figma thì `ui-qa` đo bằng số theo Figma, không đánh giá bằng mắt.

### Yêu cầu ngoài luồng ticket (lane)

| Anh nhờ | Pook dùng |
|---|---|
| Gõ thẳng `/ak-...` | Chạy đúng skill đó (skill tự chạy pipeline riêng thì từ chối) |
| Hỏi kỹ thuật, giải thích, tra cứu | `ak-ask`, `ak-explain`, `ak-research`, `ak-debug` |
| Ý tưởng chưa có AC | Skill theo lĩnh vực (`ak-databases`, `ak-web-testing`, `ak-xia`...) hoặc `ak-brainstorm` → `ak-advise` |
| Chỉ lên plan | `ak-scout` → `ak-plan` |
| Review PR/MR của người khác | `ak-review-pr`, `ak-code-review` (chỉ đọc) |
| Rà bảo mật | `ak-security` (không `--fix`) |
| Bọc giáp codebase | [`codebase-harden-audit`](skills/codebase-harden-audit/SKILL.md) (chỉ đọc) |
| Review UX/AX | `ak-enhance-ux-ax` (chế độ báo cáo) |
| Dự án mới, port tính năng | `ak-research` → `ak-brainstorm` → `ak-cook`; `ak-xia` |
| Tài liệu, tình hình, bàn giao | `ak-docs`; `ak-watzup`, `ak-sowat`, `ak-retro`; `ak-handoff` |
| Skill chạy sai | `ak-dogfood` (chạy thử, anh duyệt mới áp dụng) |
| Máy lag, đầy đĩa | `ak host status`; chỉ liệt kê cache, anh duyệt mới xoá |

### Skill, agent và model

- **Skill được phép:** mọi `ak-*` (trừ `ak-vibe`, `ak-atoz`, `ak-orchestrate`, `ak-team`, `ak-loop`, `ak-bootstrap` vì chúng tự chạy pipeline riêng), `anthropic-skills:*`, và 14 skill của harness (`huly`, `ui-qa-browser-use`, `diagram-design`, `miro-*`, `impeccable`, `humanizer-vi`, `grammar-checker-vi`, `insecure-defaults`, `semgrep`, `differential-review`, `codebase-harden-audit`, `artifact-design`). Skill quy trình của forge và superpowers bị chặn.
- **Agent:** Pook chỉ gọi agent của AgentKit cộng `ui-qa`, `Explore` và `general-purpose`. Agent của forge (`worker-*`, `arbiter`, `sentinel`, `agentgit`...) bị chặn.

| Agent | Vai trò | Model · effort |
|---|---|---|
| `pook` | Điều phối | Opus 5.6 · medium |
| `planner`, `debugger`, `brainstormer`, `ui-ux-designer` | Plan, tìm nguyên nhân gốc, bàn phương án, thiết kế UI | Opus · medium |
| `code-reviewer`, `ui-qa` | Gate review độc lập, gate UI | Opus · medium |
| `fullstack-developer` | Viết code | Sonnet · high |
| `researcher`, `code-simplifier` | Tra cứu, làm gọn code | Sonnet · medium / low |
| `tester`, `explore`, `docs-manager` | Chạy test, quét code, tài liệu | Haiku · medium / high / high |
| `git-manager`, `project-manager`, `journal-writer` | Commit, tiến độ plan, nhật ký sự cố | Haiku · low |
| `advisor`, `kongming` | Cố vấn (chỉ khi dùng `--advice`) | Fable · medium |

Model của mỗi agent đặt trong file agent đó, không phụ thuộc model của Pook. Model đổi bằng `ak agents model set`; effort ghi bằng [`tools/ak_agent_effort.py`](tools/ak_agent_effort.py).

### Hook bảo vệ (`tools/pook_guard.py`)

Hook chạy trước mỗi lệnh và chặn cứng, kể cả với subagent:

- Chưa recall Hindsight thì chặn mọi lệnh shell, skill, agent và sửa file.
- Không merge ở đâu hết (`gh pr merge`, `glab mr merge`, auto-merge, push option bật auto-merge). Không push lên `main/master/develop/dev/staging/production/release*`, không force push (kể cả refspec `+`).
- Mở PR/MR cần `.forge/review.md` do `code-reviewer` ghi, có `Verdict: approve` và `SHA` trùng HEAD.
- Repo Nexora: `gh` trần bị chặn, phải dùng `gh-nexora`.
- Nội dung commit, PR/MR, comment và tên branch được quét tên agent theo quy tắc cứng số 1 (cả trong heredoc, `-F -` và push option).
- Không sửa trực tiếp file do AgentKit quản lý (`.claude/skills/ak-*`, agent của kit, `~/.agentkit`), vì sửa kiểu đó làm `ak update` bỏ qua file ấy mãi mãi.
- Lệnh bọc trong `ak host gate` vẫn bị kiểm như lệnh gốc.
- Brief giao cho `fullstack-developer`, hoặc tham số của `ak-cook`, `ak-fix` (kể cả file plan được truyền vào), mà có node id Figma (`305:30594`, `node-id=305-30594`, hoặc id ngắn như `12:45` ngay sau chữ Figma, node, frame) phải trỏ tới thư mục `.forge/figma/` đã có file. Lý do: agent code của AgentKit không gọi được Figwright, còn cook và fix thì code ngay trong luồng chính.

### Thư mục `.forge/` (bằng chứng của mỗi worktree)

Thư mục này nằm ở gốc worktree, đã ignore nên không bao giờ vào commit hay PR. Mỗi gate ghi kết quả vào đây để hook và Pook kiểm bằng file, không tin lời agent.

| File | Ai ghi | Nội dung |
|---|---|---|
| `figma/` | `general-purpose` (Sonnet, medium) | Kết quả Figwright của từng khối (`get_design_context`, token, component, icon, motion) và `index.md`, để agent code lấy giá trị |
| `ui-qa.md` | `ui-qa` | `Verdict: pass/fail/blocked`, `SHA`, số đo theo Figma từng viewport |
| `review.md` | `code-reviewer` | `Verdict`, `SHA`, kết quả từng AC kèm `file:dòng` |
| `checks.md`, `split.md` | `tools/verify.py` | Kết quả test, lint, build; gợi ý tách diff quá lớn (repo harness) |
| `harden-audit.md` | `codebase-harden-audit` | Báo cáo bọc giáp codebase, 8 đến 12 mục kèm bằng chứng |

`arbiter.md` và `sentinel.md` là của forge; Pook không dùng.

### Tải máy (Host Watch của AgentKit)

Nhiều agent cùng lúc tranh nhau ổ đĩa trước khi hết CPU hay RAM. Trước khi chạy song song Pook kiểm `ak host status` (`go`: chạy; `throttle`: tối đa 2 việc nặng; `hold`/`clean`/`unknown`: từng việc một). Lệnh nặng (install, test đầy đủ, build) chạy qua `ak host gate -- <lệnh>`. Pook không tự dọn cache; chỉ liệt kê, anh duyệt mới xoá.

### Cập nhật AgentKit

Nói "update AK" với Pook. Pook chạy `ak self-update --check` trước (`ak update` chỉ cập nhật kit, không cập nhật binary `ak`; có bản mới thì Pook báo changelog, chờ anh đồng ý rồi mới chạy `ak self-update --yes`), rồi `python tools/ak_agent_effort.py update --dry-run`, rồi `update` (gỡ dòng effort, chạy `ak update`, ghi lại effort), rồi kiểm `ak agents model list` báo `in-sync`. Làm như vậy để 16 file agent vẫn nhận được bản cập nhật mới mà vẫn giữ effort đã chọn. `ak skills self-improve` đang bật ở chế độ chỉ ghi nhận; sửa skill của kit đi qua `/ak-dogfood`, không sửa tay.

### Kiểm tra Pook

- Sau khi sửa `pook.md` hay hook: `python tools/sync_claude_code.py`, rồi `python tools/sync_claude_code.py --check` phải báo `ok: 16 agents`.
- Test của hook: `python -m unittest tests.test_pook_guard`.
- Repo test có sẵn trên GitHub: `pook-sandbox` (private, ticket giả → PR thật → merge phải bị chặn; test xong đóng PR).

---

## Forge là gì?

Forge là agent chính (primary) bên OpenCode. Anh giao việc cho forge, forge làm năm bước:

1. **Nhận yêu cầu:** đọc yêu cầu, tra memory, làm rõ chỗ mơ hồ trước khi giao việc.
2. **Phân loại:** đánh giá độ khó và rủi ro (trivial, standard, moderate, hard; có chạm bảo mật hay UI không).
3. **Giao việc:** chọn đúng subagent cho từng phần. Không gọi cả đội mỗi lần.
4. **Đối chiếu bằng chứng:** so kết quả với checklist pass/fail rút ra từ yêu cầu.
5. **Báo kết quả:** tóm tắt việc đã làm, bằng chứng, và những gì còn lại.

Forge **không** tự viết code trong checkout gốc và **không** tự duyệt code của đội.

```mermaid
flowchart TB
    U([Anh Phúc: yêu cầu + tiêu chí hoàn thành]) --> F

    F["<b>forge</b><br/>nhận yêu cầu · phân loại · giao việc<br/>đối chiếu bằng chứng · báo kết quả"]

    F --> G1
    F --> G2
    F --> G3
    F --> G4

    subgraph G1["① Hiểu code & lên phương án"]
        direction TB
        CE[context-explorer]
        BL[brainstorm-low]
        BS[brainstorm]
        PR[plan-review]
    end

    subgraph G2["② Thiết kế, tài liệu & Git"]
        direction TB
        UX[ux-ui]
        DW[doc-writer]
        AG[agentgit]
    end

    subgraph G3["③ Viết code + tự chạy test"]
        direction TB
        W1[worker-low]
        W2[worker-medium]
        W3[worker-high]
    end

    subgraph G4["④ Kiểm tra độc lập"]
        direction TB
        AR[arbiter]
        SE[sentinel]
        CR[cross-review]
        QA[ui-qa]
    end
```

Forge gọi subagent **tuần tự** theo mặc định. Khi các phần việc thật sự độc lập, forge chạy song song **tối đa 3** subagent, và không bao giờ gọi hai subagent cùng vai trò trong một lượt.

---

## Các subagent

### ① Hiểu code & lên phương án

| Agent | Làm gì |
|---|---|
| `context-explorer` | Tìm file/symbol nhanh, hoặc lần theo luồng, phụ thuộc và phạm vi ảnh hưởng. Chỉ đọc, không sửa code. |
| `brainstorm-low` | Làm rõ yêu cầu và lập kế hoạch ngắn cho việc dễ, yêu cầu đã rõ. |
| `brainstorm` | Phân tích việc mơ hồ hoặc khó, so sánh phương án, chia task lớn thành phần nhỏ. Không implement. |
| `plan-review` | Soi plan của task moderate trở lên với repo trước khi human duyệt. Có lỗi chặn thì brainstorm sửa một vòng rồi mới đưa human duyệt. Chỉ đọc. |

### ② Thiết kế, tài liệu & Git

| Agent | Làm gì |
|---|---|
| `ux-ui` | Thiết kế UX/UI, viết brief giao diện để worker làm theo. Không tự code. |
| `doc-writer` | Viết spec, README, ADR (quyết định kiến trúc) và tài liệu bàn giao. |
| `agentgit` | Việc Git máy móc: tạo worktree/branch, commit, chuẩn bị PR, kiểm kê shortcut. Push cần duyệt; không tự merge. |

### ③ Viết code + tự chạy test — chọn một tầng

| Agent | Dùng khi |
|---|---|
| `worker-low` | **Trivial/Standard:** sửa nhỏ đến vài file, spec rõ (effort low). |
| `worker-medium` | **Moderate:** nhiều file, cần tích hợp hoặc test (effort medium). |
| `worker-high` | **Hard/Critical:** nhiều liên đới, lỗi khó, rủi ro cao (effort high). |

Cả ba đều trả về diff, lệnh kiểm tra và output thật. Worker tự chạy test nhưng **tự test không có nghĩa là tự chứng nhận hoàn thành**. Nếu worker lỗi, forge báo blocker chứ không âm thầm đổi sang agent khác.

### ④ Kiểm tra độc lập — chỉ gọi đúng cái cần

| Agent | Làm gì |
|---|---|
| `arbiter` | Đối chiếu yêu cầu, diff và bằng chứng test. Kết luận `approve`, `request changes` hoặc `blocked`. Không sửa code mình đang duyệt. |
| `sentinel` | Review bảo mật khi ticket chạm auth, phân quyền, secret, PII, thanh toán, migration, dữ liệu không tin cậy, chạy lệnh, crypto, dependency hoặc deploy. Chỉ đọc; thử tấn công trong worktree riêng. |
| `cross-review` | Review PR/MR trên một khoảng Git `base..HEAD` cố định; kiểm tra review còn khớp với code mới nhất không. |
| `ui-qa` | Mở UI thật trong trình duyệt, thao tác, kiểm tra responsive và ảnh chụp theo thiết kế đã duyệt. |

Để arbiter thật sự độc lập, forge chỉ gửi cho arbiter brief đã duyệt, checklist, diff và bằng chứng thô của worker. Không gửi lập luận của brainstorm.

---

## Luồng điển hình của một task không nhỏ

```mermaid
flowchart TB
    N1(["📥 Yêu cầu / ticket"]) --> N2["<b>forge · Nhận việc</b><br/>tra Hindsight, bật codegraph<br/>viết brief + checklist<br/>agentgit tạo worktree"]
    N2 --> N3{"<b>forge · Phân loại</b><br/>trivial … critical"}
    N3 -->|trivial: 1 file, có check thật| FP["⚡ Đường tắt<br/>worker-low → forge tự soát"]
    N3 --> N4["<b>context-explorer</b> · Haiku<br/>đọc code qua codegraph"]
    N4 --> N5["<b>brainstorm-low / brainstorm</b> · Opus<br/>2–3 phương án → plan<br/>tự tra web khi cần (## Sources)"]
    N5 -.task giao diện.-> UI["🎨 <b>ux-ui</b> · Opus<br/>tự chọn skill, đọc Figma, DESIGN.md brand<br/>→ brief thiết kế"]
    N5 --> N6["<b>plan-review</b> · Opus<br/>chỉ task moderate+"]
    UI --> N6
    N6 -.revise 1 lần.-> N5
    N6 --> N7{{"✋ Anh duyệt plan + brief"}}
    N7 --> N8["<b>worker-low / medium / high</b> · Sonnet<br/>code + tự chạy test, trả bằng chứng<br/>(forge ghi git baseline trước)"]
    N8 --> N9{"<b>forge soát checklist</b><br/>→ <b>arbiter</b> · Opus (phiên mới)<br/>+ sentinel / ui-qa khi cần"}
    N9 -->|request changes, tối đa 3 vòng<br/>vòng 2 fail → brainstorm chẩn đoán| N8
    N9 -->|quá 3 vòng| X["Báo blocker<br/>chờ anh quyết"]
    N9 -->|approve| N10(["✅ Đóng task<br/>agentgit commit/PR (anh duyệt push)<br/>lưu bài học Hindsight"])

    classDef human fill:#fff3cd,stroke:#d4a106,stroke-width:2px,color:#000
    class N7 human
```

### Model và skill của từng agent

| Agent | Model | Skill hay dùng (load khi cần, 1–2 mỗi lượt) |
|---|---|---|
| `forge` | Sonnet 5.5 · medium | không load skill |
| `context-explorer` | Haiku 5.5 · high | không skill; dùng tool codegraph, Hindsight |
| `brainstorm-low` / `brainstorm` | Opus 5.5 · low / medium | `brainstorming`, `writing-plans`; tool `websearch`, `webfetch` |
| `plan-review` | Opus 5.5 · high | `boring-guardrail` |
| `ux-ui` | Opus 5.5 · medium | `ui-ux-pro-max`, `impeccable` + tối đa 1: `emil-design-eng` / `apple-design` / `pick-ui-library`; tham chiếu awesome-design-md, Figwright |
| `worker-low/medium/high` | Sonnet 5.5 · low/medium/high | `ponytail`, `test-driven-development`, `systematic-debugging` |
| `arbiter` | Opus 5.5 · medium | `verification-before-completion`, `ponytail-review` |
| `sentinel` | Opus 5.5 · medium | `sentinel-risk`, `insecure-defaults`, `differential-review`; lệnh `semgrep` khi máy có cài |
| `ui-qa` | Opus 5.5 · medium | `ui-qa-browser-use`; tool browser OpenChamber, Figwright `get_screenshot` |
| `cross-review` | Opus 5.5 · medium | `cross-pr-review`, `ponytail-review` |
| `doc-writer` | Haiku 5.5 · high | `humanizer` (EN) · `humanizer-vi` + `grammar-checker-vi` (VI) · `diagram-design` |
| `agentgit` | Haiku 5.5 · low | `using-git-worktrees`, `finishing-a-development-branch`, `ponytail-debt` |

- Review yêu cầu sửa thì quay lại worker, tối đa **3 vòng**. Vòng 2 vẫn fail thì forge mở một session `brainstorm` mới để chẩn đoán nguyên nhân từ log lỗi, rồi vòng 3 làm theo chẩn đoán đó. Vẫn chưa đạt thì forge báo blocker kèm bằng chứng.
- Task chỉ sửa một file, không đụng code dùng chung, schema, migration, config dùng chung hay bề mặt bảo mật, và worker có output của một lệnh kiểm tra thật thì đi **fast path**: bỏ bước brainstorm và review độc lập, forge tự đối chiếu bằng chứng của worker với checklist. Có nghi ngờ là quay về luồng đầy đủ.
- Với repo git, forge ghi mốc `HEAD` và `git status` trước mỗi lần giao worker, để không nhầm file anh đang sửa dở với file worker sửa. `/undo` của OpenCode chỉ là tiện ích, không hoàn tác được lệnh shell (`npm install`, migration, database), nên khi cần quay lại thì đi qua git và forge phải hỏi anh trước.
- Brief khai `- Sentinel: yes` thì cổng trước khi push (`tools/forge_gate.py`) từ chối nếu chưa có kết quả duyệt bảo mật `approve` phủ đúng HEAD; chỉ dòng chấp nhận rủi ro do chính anh viết trong brief mới thay được.
- Model hoặc provider lỗi thì báo blocker, **không** âm thầm đổi model để làm tiếp.

### Luồng UI

```mermaid
flowchart LR
    R[Reference / thiết kế<br/>đã duyệt] --> UX[ux-ui<br/>viết brief]
    UX --> W[worker-*<br/>implement]
    W --> Q[ui-qa<br/>kiểm tra trên trình duyệt]
    Q -->|lệch thiết kế| W
    Q -->|đạt| Done[Báo kết quả]
```

UI chỉ bắt đầu khi `templates/ui-evidence-matrix.md` đã ghi rõ reference, route/state, viewport và tiêu chí chấp nhận. Chi tiết: [`workflows/ui-ux-evidence.md`](workflows/ui-ux-evidence.md).

---

## Học từ review

```mermaid
flowchart LR
    R[Review thô<br/>không tin cậy] --> V[Đối chiếu code/test] --> F[Sửa + verify]
    F --> P[Test / rule / skill] --> L[Bài học đã làm sạch<br/>lưu vào Hindsight]
    L -.tùy chọn, anh duyệt.-> N[OpenChamber Note]
```

Lesson chỉ được tạo sau khi có review thật (không tạo khi push) và được lưu bằng `retain` vào Hindsight; ticket sau đọc lại bằng `tools/recall.py`. Chi tiết: [`workflows/learning.md`](workflows/learning.md). Ranh giới nội dung note: [`knowledge/README.md`](knowledge/README.md).

---

## Nguyên tắc

1. **Không giải thích lại:** ngữ cảnh lâu dài nằm trong ticket, tài liệu repo, quyết định và handoff ngắn.
2. **Quyết định trước, code sau:** viết spec/quyết định trước khi viết code production.
3. **Bằng chứng hơn lời nói:** output của test, typecheck, lint, build mới là sự thật.
4. **Đơn giản là đẹp:** ít dependency, ít tầng, tránh độ phức tạp không đảo ngược được.
5. **Mỗi ticket một worktree:** mỗi task code có ticket và một Git worktree riêng, bền.

## Nguồn sự thật

| Nguồn | Sở hữu |
|---|---|
| Huly/Jira | Yêu cầu, người phụ trách, trạng thái |
| Repo dự án | Code, ADR, `AGENTS.md` của dự án, bằng chứng |
| Repo này | Rule, workflow, template dùng lại được |
| OpenChamber Notes/Plans | Kiến thức lâu dài cho người đọc |
| Hindsight | Memory dài hạn và bài học, dùng chung OpenCode, Claude Code và Hermes (bank `pookchill`) |

## Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| [`agents/`](agents/forge.md) | Định nghĩa forge và các subagent. `~/.config/opencode/agent` là junction tới đây; Claude Code nhận bản sinh ra từ `tools/sync_claude_code.py`. |
| [`workflows/`](workflows/routing.md) | Quy trình: routing, ticket → worktree, review, learning, UI QA, continuity. |
| [`rules/`](rules/core.md) | Rule cốt lõi, bảo mật, bằng chứng; `global-AGENTS.md` là nguồn duy nhất; `~/.config/opencode/AGENTS.md` là symlink tới nó và `~/.claude/CLAUDE.md` import nó. |
| [`templates/`](templates/task-brief.md) | Task brief, handoff, verdict, UI evidence matrix. |
| [`claude-code/`](claude-code/agents/pook.md) | Phần chỉ có bên Claude Code: agent Pook (`agents/pook.md`) và `pook-settings.json`. OpenCode không đọc thư mục này. |
| [`skills/`](skills/forge-fullstack/SKILL.md) | Skill dùng lại được, gồm skill của harness mà Pook được phép dùng (ví dụ `codebase-harden-audit`). |
| [`tools/`](tools/validate-harness.py) | Script validate, worktree, dựng brief, cổng trước khi push, recall Hindsight, đồng bộ sang Claude Code; `pook_guard.py` (hook của Pook) và `ak_agent_effort.py` (cập nhật AgentKit giữ effort). |
| [`memory/`](memory/README.md) | Handoff theo ticket và đề xuất sửa skill; bài học nằm trong Hindsight. |
| [`mcp/`](mcp/README.md) | Policy và nguồn gốc các MCP server. |
| [`tests/`](tests) | Test cho tool và contract của tài liệu. |

Bên OpenCode, forge là agent chính duy nhất; mọi agent còn lại là subagent của forge. Bên Claude Code, Pook là agent chính và gọi agent của AgentKit.

## Bắt đầu

- Vận hành chi tiết: [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md)
- Cài lại máy: [`REINSTALL-SETUP.md`](REINSTALL-SETUP.md)
- Cài đặt OpenCode và Claude Code: [`OPENCODE-SETUP.md`](OPENCODE-SETUP.md)
- Routing đầy đủ của forge: [`workflows/routing.md`](workflows/routing.md)
- Tài liệu AgentKit: <https://docs.agentkit.best/vi/stable/kits/engineer/skills>
- Sau khi sửa repo:

```bash
python tools/validate-harness.py
python -m unittest discover -s tests
```

- Sau khi merge vào `main`: OpenCode nhận ngay qua junction. Claude Code cần chạy lại lệnh dưới, **từ checkout `main`** (không chạy trong worktree), rồi mở phiên mới:

```bash
python tools/sync_claude_code.py
```
