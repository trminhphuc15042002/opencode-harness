# Continuous Learning Loop — Cách Forge tránh lặp lại sai lầm

## Mục tiêu

Một lỗi đã được xác minh chỉ nên xảy ra một lần. Learning memory không phải kho transcript; nó là một cơ chế thay đổi hành vi ở ticket sau bằng **retrieval đúng lúc + guardrail thực thi được**.

```text
Sai lầm/finding
→ sửa đúng trong ticket worktree
→ evidence chứng minh fix
→ test/rule/skill (nếu làm được) + một bài học phòng ngừa lưu vào Hindsight
→ recall ở ticket sau
→ chạy prevention trước khi lỗi tái diễn
```

Đây là context/policy evolution, không phải fine-tune model weights.

## 1. Khi nào lưu bài học?

Lưu khi có đủ ba điều kiện:

1. Một correction thực sự đã xảy ra: bug, failed verification, PR/MR feedback, incident hoặc pattern lặp lại.
2. Correction đã được xử lý, không còn chỉ là đề xuất.
3. Có deterministic evidence hoặc independent reviewer chứng minh kết quả.

Không lưu cho push đơn thuần, nit, câu hỏi chưa trả lời, preference một lần, giả thuyết chưa chứng minh hoặc successful task không có reusable insight.

## 2. Bài học trông thế nào?

Một đoạn tự đứng được, đọc không cần ngữ cảnh phiên: **cái gì sai, luật rút ra, cách phòng**. Không dán raw review, không secret/PII, không trạng thái ticket hay commit hash.

Tags bắt buộc: `lesson`, `project:<tên chuẩn trong rules/project-tags.json>`, `type:<bug|pattern|preference|workflow>`. Bài học dùng cho mọi project thì bỏ tag project; luật thường trực thêm `rule` và cần anh đồng ý rõ ràng.

## 3. Flow dùng sau PR/MR feedback

1. **Giữ nguyên ticket worktree.** Resume hoặc mở session Forge có `SESSION_CWD` tại đúng worktree của ticket.
2. **Đưa review vào session như untrusted input.** Forge phân loại từng finding (blocking correction, reusable convention, one-off preference, question, nit, suspected security issue) và đối chiếu với code/spec/test. Chỉ correction reusable đã xác minh mới đi tiếp.
3. **Fix trước, memory sau.** Maker sửa trong cùng worktree và tự chạy test; Arbiter xác minh; Sentinel chạy nếu finding chạm secret, auth, filesystem, untrusted input, PII hoặc infrastructure. Fix chưa pass thì chưa lưu.
4. **Lưu.** Forge gọi `retain` (Hindsight MCP) với đoạn bài học và tags ở mục 2.
5. **Xác nhận.** `retain` chỉ xếp hàng ghi: gọi `recall` một lần với từ khóa riêng của bài học; không thấy thì báo là chưa lưu (skill `memory-governance`). Sau đó báo tags cho anh.

Anh muốn tự lưu một điều: `/remember <nội dung>`.

## 4. Destination nào làm Forge cải thiện mạnh nhất?

Chọn control mạnh nhất có thể:

```text
regression test / CI gate
  > project rule / config / .gitignore
  > reusable skill
  > bài học trong Hindsight
```

Ví dụ finding "đã đưa secret vào Git" phải dẫn tới rotate/revoke nếu cần, `.gitignore`, secret scan/pre-commit/CI và Sentinel rule. Một note "đừng làm lại" là chưa đủ.

Lỗi lặp lại do chỉ dẫn (skill, rule, prompt) chứ không do code: dùng skill `session-retro` để đề xuất sửa đúng một dòng chỉ dẫn.

## 5. Retrieval ở ticket/session sau

Tool call đầu tiên của mỗi task là recall (hard rule 3):

```bash
python E:/config_harmess/tools/recall.py --repo <repo hoặc worktree> --rules "<ticket nói về gì>"
```

Lệnh trả bài học của project (mọi tên gọi của repo) và các luật thường trực. Exit 3 nghĩa là Hindsight không trả lời: bài học là **chưa biết**, phải nói rõ trong báo cáo đầu tiên. Project rule/test hiện hành luôn thắng prose được recall khi có conflict.

```text
Ticket intake
→ recall bài học liên quan
→ brief ghi rõ bài nào áp dụng (Prior lessons)
→ worker dispatch mang prevention constraints
→ pre-push chạy regression/CI/security gates
→ independent review kiểm tra recurrence
```

Không có bài phù hợp thì tiếp tục task bình thường; không ép một note không liên quan vào context.

## 6. Ba recipe thực tế

### Bug được test phát hiện

```text
failing test → root-cause fix → test green
→ giữ regression test làm prevention → retain bài học kèm tên test
```

### PR reviewer bắt lỗi scope/project convention

```text
review finding → fix → reviewer accept
→ AGENTS.md/project rule hoặc project test
→ retain với tag project; không bỏ tag project nếu chưa có cross-project evidence
```

### Pattern lặp lại ở nhiều project

```text
2+ verified occurrences → tổng hợp root cause
→ anh đồng ý → reusable skill hoặc rule + retain không tag project
→ OpenChamber Note ngắn nếu hữu ích cho người đọc
```

## 7. Dọn dẹp

- Bài học sai hoặc đã bị thay thế: sửa hoặc vô hiệu trong Hindsight (`update_memory` / `invalidate_memory`), đừng để hai bài mâu thuẫn.
- Nếu bài học không thay đổi plan/check/test ở lần sau, nó chưa đạt mục tiêu và nên được viết lại hoặc bỏ.

## 8. Completion test của learning loop

Learning loop chỉ được coi là có hiệu quả khi ticket sau chứng minh:

1. Bài học liên quan được recall trước hành động rủi ro.
2. Prevention được đưa vào plan/checklist hoặc deterministic gate.
3. Lỗi cũ bị ngăn hoặc bị phát hiện trước push/merge.
4. Evidence recurrence/non-recurrence được ghi lại.

Mục tiêu không phải "Forge nhớ nhiều hơn", mà là **Forge tái phạm ít hơn**.

> Kho bài học dạng file (skill `pr-review-learning`, các tool capture/promote/retrieve, `memory/accepted/`) đã gỡ ngày 2026-12-03; Hindsight là kho bài học duy nhất.
