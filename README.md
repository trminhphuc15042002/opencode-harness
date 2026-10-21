# Forge Harness

Bộ cấu hình agent cho OpenCode, dùng để làm việc full-stack theo ticket. Một agent điều phối là **forge** nhận yêu cầu, chia việc cho **14 subagent** chuyên trách, rồi chỉ báo xong khi có bằng chứng (test, lint, build) và có một reviewer độc lập đồng ý.

Repo này chỉ chứa rule, workflow, template và tool. Không chứa code sản phẩm, không chứa secret.

---

## Forge là gì?

Forge là agent chính (primary). Anh giao việc cho forge, forge làm năm bước:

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
| `sentinel` | Review bảo mật khi chạm auth, secret, PII, migration hoặc dữ liệu không tin cậy. |
| `cross-review` | Review PR/MR trên một khoảng Git `base..HEAD` cố định; kiểm tra review còn khớp với code mới nhất không. |
| `ui-qa` | Mở UI thật trong trình duyệt, thao tác, kiểm tra responsive và ảnh chụp theo thiết kế đã duyệt. |

Để arbiter thật sự độc lập, forge chỉ gửi cho arbiter brief đã duyệt, checklist, diff và bằng chứng thô của worker. Không gửi lập luận của brainstorm.

---

## Luồng điển hình của một task không nhỏ

```mermaid
flowchart LR
    A[Tra memory<br/>+ hiểu code] --> B[Plan<br/>+ anh duyệt]
    B --> C[Worker code<br/>+ test]
    C --> D{Review<br/>phù hợp}
    D -->|approve| E[Báo kết quả]
    D -->|request changes| C
    D -->|quá 3 vòng| X[Báo blocker<br/>chờ anh quyết]
```

- Review yêu cầu sửa thì quay lại worker, tối đa **3 vòng**. Vòng 2 vẫn fail thì forge mở một session `brainstorm` mới để chẩn đoán nguyên nhân từ log lỗi, rồi vòng 3 làm theo chẩn đoán đó. Vẫn chưa đạt thì forge báo blocker kèm bằng chứng.
- Task chỉ sửa một file, không đụng code dùng chung, schema, migration, config dùng chung hay bề mặt bảo mật, và worker có output của một lệnh kiểm tra thật thì đi **fast path**: bỏ bước brainstorm và review độc lập, forge tự đối chiếu bằng chứng của worker với checklist. Có nghi ngờ là quay về luồng đầy đủ.
- Với repo git, forge ghi mốc `HEAD` và `git status` trước mỗi lần giao worker, để không nhầm file anh đang sửa dở với file worker sửa. `/undo` của OpenCode chỉ là tiện ích, không hoàn tác được lệnh shell (`npm install`, migration, database), nên khi cần quay lại thì đi qua git và forge phải hỏi anh trước.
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
    F --> C[Learning Card<br/>đã làm sạch] --> H{Anh duyệt}
    H --> A[Accepted lesson<br/>/ test / rule / skill]
    A -.tùy chọn.-> N[OpenChamber Note]
```

Lesson chỉ được tạo sau khi có review thật (không tạo khi push). Tool: `tools/capture-review-feedback.py`, `tools/promote-review-lesson.py` (cần người duyệt có tên; scope global cần `--human-approved`), `tools/retrieve-review-lessons.py`. Ranh giới nội dung note: [`knowledge/README.md`](knowledge/README.md).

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
| agentmemory | Memory tự động của agent (project + global) |

## Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| [`agents/`](agents/forge.md) | Định nghĩa forge và các subagent. `~/.config/opencode/agent` là junction tới đây. |
| [`workflows/`](workflows/routing.md) | Quy trình: routing, ticket → worktree, review, learning, UI QA, continuity. |
| [`rules/`](rules/core.md) | Rule cốt lõi, bảo mật, bằng chứng; `global-AGENTS.md` là bản sao `~/.config/opencode/AGENTS.md`. |
| [`templates/`](templates/task-brief.md) | Task brief, handoff, verdict, UI evidence matrix, lesson candidate. |
| [`skills/`](skills/forge-fullstack/SKILL.md) | Skill dùng lại được. |
| [`tools/`](tools/validate-harness.py) | Script validate, worktree, review learning. |
| [`memory/`](memory/README.md) | Lesson candidate/accepted và handoff. |
| [`mcp/`](mcp/README.md) | Policy và nguồn gốc các MCP server. |
| [`tests/`](tests) | Test cho tool và contract của tài liệu. |

Forge là agent chính duy nhất; mọi agent còn lại là subagent của forge.

## Bắt đầu

- Vận hành chi tiết: [`OPERATING-GUIDE.md`](OPERATING-GUIDE.md)
- Cài lại máy: [`REINSTALL-SETUP.md`](REINSTALL-SETUP.md)
- Routing đầy đủ: [`workflows/routing.md`](workflows/routing.md)
- Sau khi sửa repo:

```bash
python tools/validate-harness.py
python -m unittest discover -s tests
```
