# Context Continuity

Áp dụng cho OpenCode/OpenChamber (session Forge và subagent).

## Quyết định nhanh

| Tình huống | Dùng | Giữ gì | Không thay thế |
|---|---|---|---|
| Cùng ticket/session nhưng context dài | `/compact` (hoặc auto-compaction của OpenCode) | Session, bản tóm tắt và phần gần nhất | Durable handoff, Git hoặc code rollback |
| Muốn bắt đầu session mới khi ticket chưa xong | durable handoff **before `/clear`** (`/new`) | Artifact portable để session sau đọc và verify | Source history hoặc filesystem restore |
| Agent sửa code sai | `/undo` (hoàn lại lượt chat cuối và file nó sửa), rồi kiểm tra bằng Git | Trạng thái file trước lượt đó | Git commit, test, hay review evidence |
| Cần source history/audit code | Git | Branch, commit, diff và collaboration history | Conversation context |

`/compact` là nén context có mất mát. Nó không tạo Markdown handoff cho user và không yêu cầu `/clear` sau đó. Lịch sử session vẫn lưu, nhưng không có nghĩa mọi chi tiết cũ còn trong prompt đang hoạt động.

## Mode A - Normal continuation

Dùng khi vẫn đang làm cùng ticket và chỉ cần giảm context.

```text
/compact
→ tiếp tục cùng session
```

- Không tạo handoff chỉ vì compact thông thường.
- Giữ ticket brief, accepted decisions, branch/HEAD và evidence quan trọng trong artifact/version control, không chỉ trong summary.
- Không dùng `/clear` sau normal compact.

## Mode B - Hard reset, pause dài hoặc transfer

**Hard reset requires a durable handoff before `/clear`** khi ticket chưa hoàn thành.

1. Tạo `memory/sessions/<project>/<ticket>/...-handoff.md` từ `templates/session-handoff.md` (hoặc dùng skill `context-handoff`).
2. Ghi và verify: worktree, branch, base/HEAD, Git state, approved scope, changed paths, evidence thực tế, blockers, human gates và next atomic action.
3. Handoff must contain **no secrets**, copied credential, cookie, private key, `.env` content hoặc raw transcript/raw logs.
4. Chỉ sau khi validate handoff mới `/clear` (`/new`) hoặc tạo session mới trong **cùng ticket worktree**.
5. Session mới phải đọc handoff, rồi independently verify CWD, branch, HEAD, working tree và evidence trước khi tiếp tục.

A handoff indexes durable evidence; it is not a transcript replacement and does not mark pending work as done.

## Mode C - Recovery sau code change sai

```text
/undo
→ git status / git diff
→ rerun targeted tests
```

- `/undo` là safety net theo lượt chat, không thay Git.
- Thay đổi do subagent, lệnh shell, Git hay remote tạo ra có thể không được `/undo` hoàn lại; khi đó dùng Git evidence và ticket handoff, không đoán trạng thái.

## Durable fact placement

| Dữ kiện | Canonical nơi lưu |
|---|---|
| Code state | Git branch/commit/diff/test |
| Unfinished ticket transfer | ticket handoff |
| Approved reusable engineering lesson | accepted lesson, test/rule/skill, agentmemory |
| Cross-project, human-readable summary | optional approved OpenChamber Note |
| Raw chat/review | session transcript only; not durable knowledge |
