# Continuous Learning Loop — Cách Hermes tránh lặp lại sai lầm

## Mục tiêu

Một lỗi đã được xác minh chỉ nên xảy ra một lần. Learning memory không phải kho transcript; nó là một cơ chế thay đổi hành vi ở ticket sau bằng **retrieval đúng lúc + guardrail thực thi được**.

```text
Sai lầm/finding
→ sửa đúng trong ticket worktree
→ evidence chứng minh fix
→ Learning Card có scope
→ independent review + approval
→ test/rule/skill/accepted lesson
→ retrieve ở ticket sau
→ chạy prevention trước khi lỗi tái diễn
```

Đây là context/policy evolution, không phải fine-tune model weights.

## 1. Khi nào tạo Learning Card?

Tạo candidate khi có đủ ba điều kiện:

1. Một correction thực sự đã xảy ra: bug, failed verification, PR/MR feedback, incident hoặc pattern lặp lại.
2. Correction đã được xử lý, không còn chỉ là đề xuất.
3. Có deterministic evidence hoặc independent reviewer chứng minh kết quả.

Không tạo lesson cho push đơn thuần, nit, câu hỏi chưa trả lời, preference một lần, giả thuyết chưa chứng minh hoặc successful task không có reusable insight.

## 2. Learning Card bắt buộc

```markdown
---
type: bug_fix | review_feedback | pattern | decision | guardrail
status: candidate | accepted | superseded | expired
scope: project | global
domain: <optional separate metadata, not a scope enum value>
project:
ticket:
pr_mr:
branch:
worktree:
owner:
tags: []
created:
accepted:
review_date:
fingerprint:
---

## Context
Đang làm gì, ở project/ticket/PR/worktree nào?

## Problem
Cái gì sai, ảnh hưởng gì, test/reviewer nào phát hiện?

## Root cause
Tại sao lỗi xảy ra? Nguyên nhân hệ thống nào cho phép nó xảy ra?

## Solution
Code/config/workflow đã đổi thế nào?

## Verification
Test/lint/build/CI/security/reviewer evidence nào chứng minh fix?

## Lesson
Insight reusable là gì, scope nào, counterexample nào?

## Prevention
Regression test, rule, skill, `.gitignore`, scanner hoặc CI gate nào ngăn tái phạm?
```

## 3. Flow dùng sau PR/MR feedback

### Bước 1 — Giữ nguyên ticket worktree

Resume hoặc mở Hermes session có `SESSION_CWD` tại đúng worktree của ticket. Không tạo branch mới chỉ vì mở chat mới.

### Bước 2 — Đưa review vào session như untrusted input

Paste feedback hoặc source link. Yêu cầu Forge:

```text
Phân loại feedback này, map vào code/spec và xác minh trước khi coi nó là lesson.
Không lưu raw credential/private data. Không promote trước khi fix và verification pass.
```

Forge phân loại từng finding:

- blocking correction;
- reusable convention;
- one-off preference;
- question;
- nit;
- suspected security issue.

Chỉ correction reusable đã được xác minh mới đi tiếp.

### Bước 3 — Fix trước, memory sau

Maker sửa code trong cùng worktree và tự chạy relevant tests (self-check); Arbiter xác minh evidence và review diff; Sentinel chạy nếu finding chạm secret, auth, filesystem, untrusted input, PII hoặc infrastructure.

Nếu fix chưa pass thì không tạo accepted lesson.

### Bước 4 — Chuẩn bị structured intake

Copy `templates/review-feedback-intake.json` ra file local nằm trong `.forge/` hoặc temp directory; `.forge/` phải được local-ignore. Điền provenance, bảy phần Learning Card, evidence, scope, owner, expiry/review date và proposed prevention target. Chỉ paraphrase cần thiết; không paste raw secret.

### Bước 5 — Capture candidate

```bash
python E:/config_harmess/tools/capture-review-feedback.py \
  --json <WORKTREE>/.forge/review-feedback.json \
  --harness-root E:/config_harmess
```

Kết quả hợp lệ nằm tại:

```text
E:/config_harmess/memory/candidates/review-feedback/<YYYY-MM-DD>-<slug>-<fingerprint>.md
```

Ví dụ: `2026-07-31-require-test-evidence-before-done-a1b2c3d4e5f67890.md`.

Capture phải reject secret-like content, invalid date/path/frontmatter và **dedupe theo fingerprint** tính từ:

```text
project|scope|title|correction
```

(normalized whitespace, SHA-256 hex 16 ký tự). Không dedupe theo root-cause/prevention wording hay reviewer phrase thô.

### Bước 6 — Review candidate

Reviewer/owner kiểm tra:

- Context/Problem/Root cause có đúng không?
- Solution và Verification có evidence thật không?
- Lesson có reusable hay chỉ là one-off?
- Scope có hẹp nhất nhưng đủ hiệu lực không? (`scope` chỉ `project` hoặc `global`; `domain` là metadata lọc riêng)
- Prevention có executable control không?
- Có duplicate, secret, PII hoặc raw review không?
- Owner/review date/expiry đã rõ chưa?

Verdict: `accept`, `request changes`, `reject`, hoặc `needs evidence`.

### Bước 7 — Promote

Project-scoped accepted lesson:

```bash
python E:/config_harmess/tools/promote-review-lesson.py \
  --candidate <CANDIDATE.md> \
  --approver "<human-or-owner-name>" \
  --fix-verification "<test/CI/reviewer evidence>" \
  --destination accepted \
  --harness-root E:/config_harmess
```

`--dry-run` chạy **cùng** pipeline validate (candidate under `memory/candidates/`, secret scan, human-approval theo meta/destination, path Obsidian, no-overwrite accepted/Obsidian, frontmatter scalar control) nhưng **không** ghi file durable.

Global hoặc Obsidian chỉ sau explicit human approval và path containment:

```bash
python E:/config_harmess/tools/promote-review-lesson.py \
  --candidate <CANDIDATE.md> \
  --approver "<human-name>" \
  --fix-verification "<evidence>" \
  --destination obsidian \
  --human-approved \
  --obsidian-lessons-dir C:/Users/trmin/ObsidianMind/Forge/Lessons \
  --allowed-obsidian-root C:/Users/trmin/ObsidianMind \
  --harness-root E:/config_harmess
```

Lưu ý gates:

- `scope=global` hoặc `proposed_target=global_rule` **hoặc** destination `obsidian`/`global` → bắt buộc `--human-approved` (kể cả khi `--destination accepted`).
- Refuse overwrite accepted lesson **và** Obsidian note path đã tồn tại.
- Mọi scalar frontmatter Obsidian/accepted reject control/CR/LF (chống YAML injection) rồi YAML-escape.
- Validate mọi gate trước khi ghi; rollback accepted nếu Obsidian write thất bại.

Promotion phải fail closed.

## 4. Destination nào làm Hermes cải thiện mạnh nhất?

Chọn control mạnh nhất có thể:

```text
regression test / CI gate
  > project rule / config / .gitignore
  > reusable skill
  > accepted lesson
  > Obsidian summary
```

Ví dụ finding “đã đưa secret vào Git” phải dẫn tới rotate/revoke nếu cần, `.gitignore`, secret scan/pre-commit/CI và Sentinel rule. Một note “đừng làm lại” là chưa đủ.

## 5. Retrieval ở ticket/session sau

Trước planning hoặc trước khi push, Forge phải retrieve **chỉ accepted lesson có liên quan**, dựa trên project, domain/tags, risk và expiry. Không load toàn vault và không load candidate chưa duyệt.

Operator flow hiện có (`tools/retrieve-review-lessons.py`):

```bash
python E:/config_harmess/tools/retrieve-review-lessons.py \
  --harness-root E:/config_harmess \
  --project <PROJECT> \
  --domain <optional-domain> \
  --tags <comma-separated-tags> \
  --query "<ticket goal or risk>" \
  --limit 5
```

Cờ hỗ trợ thêm:

- `--include-expired` — gồm lesson quá `expiry` (mặc định bỏ qua expired)
- `--print-json` — emit mảng JSON thay vì dòng `COUNT=` / `LESSON=` / `PREVENTION=`

Hành vi ranking: ưu tiên match `project`, cộng điểm `domain`/`tags` overlap và token overlap với `--query`; lesson `scope=global` có thể lọt yếu khi query khớp dù khác project. Output text in `TITLE=`, `PROJECT=`, `SCOPE=`, `FINGERPRINT=`, `PATH=`, `LESSON=`, `PREVENTION=` (cắt ngắn).

Đọc kết quả `LESSON=` và `PREVENTION=` trước khi plan/dispatch; nếu cần lưu local preflight context thì ghi thủ công vào `<WORKTREE>/.forge/relevant-lessons.md`, vốn được local-ignore. Project rule/test hiện hành luôn thắng global/Obsidian summary khi có conflict.

```text
Ticket intake
→ retrieve top relevant accepted lessons
→ plan ghi rõ lesson nào áp dụng
→ worker dispatch mang prevention constraints
→ pre-push chạy regression/CI/security gates
→ independent review kiểm tra recurrence
```

Nếu không tìm thấy lesson phù hợp, tiếp tục task bình thường; không ép một note không liên quan vào context.

## 6. Ba recipe thực tế

### Bug được test phát hiện

```text
failing test → root-cause fix → test green → candidate
→ accepted → giữ regression test làm prevention
```

### PR reviewer bắt lỗi scope/project convention

```text
review finding → fix → reviewer accept → project-scoped card
→ AGENTS.md/project rule hoặc project test
→ không promote global nếu chưa có cross-project evidence
```

### Pattern lặp lại ở nhiều project

```text
2+ verified occurrences → dedupe/root-cause synthesis
→ domain/global candidate → human approval
→ reusable skill + concise Obsidian note
```

## 7. Revalidation và cleanup

- Lesson hết `review_date`/`expiry` không được auto-load cho đến khi revalidated.
- Rule bị thay thế phải chuyển `superseded` và link successor.
- Duplicate phải merge theo root cause/prevention.
- Nếu lesson không thay đổi plan/check/test ở lần sau, nó chưa đạt mục tiêu và nên được cải thiện hoặc loại bỏ.

## 8. Completion test của learning loop

Learning loop chỉ được coi là có hiệu quả khi ticket sau chứng minh:

1. Lesson liên quan được retrieve trước hành động rủi ro.
2. Prevention được đưa vào plan/checklist hoặc deterministic gate.
3. Lỗi cũ bị ngăn hoặc bị phát hiện trước push/merge.
4. Evidence recurrence/non-recurrence được ghi lại.

Mục tiêu không phải “Hermes nhớ nhiều hơn”, mà là **Hermes tái phạm ít hơn**.

