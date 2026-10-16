# Context Continuity

## Quyết định nhanh

| Tình huống | Dùng | Giữ gì | Không thay thế |
|---|---|---|---|
| Cùng ticket/session nhưng context dài | `/compact` | Session ID, rolling summary và recent tail | Durable handoff, Git hoặc code rollback |
| Muốn giữ recent exchanges verbatim | `/compact here 3` | Ba exchange gần nhất và compacted history trước đó | Hard reset |
| Muốn nén theo mục tiêu | `/compact <focus>` | Chi tiết liên quan focus được ưu tiên trong summary | Toàn bộ transcript nguyên văn trong active context |
| Muốn bắt đầu session mới khi ticket chưa xong | durable handoff **before `/clear`** | Artifact portable để session sau đọc và verify | Source history hoặc filesystem restore |
| Agent sửa code sai | `/rollback` | Supported filesystem checkpoint; restore toàn project cũng undo chat turn gần nhất | Git commit, test, hay review evidence |
| Muốn snapshot state Hermes | `/snapshot` | Hermes config/state snapshot | Project code checkpoint, Git history hoặc ticket handoff |
| Cần source history/audit code | Git | Branch, commit, diff và collaboration history | Conversation context |

`/compact` is lossy active-context compression. Nó không tạo Markdown handoff cho user và không yêu cầu `/clear` sau đó. Với `compression.in_place=true`, Hermes giữ cùng session ID; archive/session storage không đồng nghĩa mọi detail cũ còn trong active model prompt.

## Mode A — Normal continuation

Dùng khi vẫn đang làm cùng ticket và chỉ cần giảm context.

```text
/status
→ /compact --preview
→ /compact here 3
→ /status
→ tiếp tục cùng session
```

- Không tạo handoff chỉ vì compact thông thường.
- Giữ ticket brief, accepted decisions, branch/HEAD và evidence quan trọng trong artifact/version control—not only summary.
- Không dùng `/clear` sau normal compact.

## Mode B — Focused continuation

Dùng khi history chứa exploration/tool output không còn quan trọng nhưng ticket không đổi.

```text
/compact Preserve ticket scope, approved decisions, current branch/HEAD,
verification evidence, blockers and exact next atomic action.
```

- Focus chỉ chứa dữ kiện đã được phép nêu; no secrets.
- Sau compact, kiểm tra `/status` và tiếp tục same session.
- Nếu cần đổi ticket, owner hoặc pause dài, dùng Mode C thay vì compact thêm.

## Mode C — Hard reset, pause dài hoặc transfer

**Hard reset requires a durable handoff before `/clear`** khi ticket chưa hoàn thành.

1. Tạo `memory/sessions/<project>/<ticket>/...-handoff.md` từ `templates/session-handoff.md`.
2. Ghi và verify: worktree, branch, base/HEAD, Git state, approved scope, changed paths, evidence thực tế, blockers, human gates và next atomic action.
3. Handoff must contain **no secrets**, copied credential, cookie, private key, `.env` content hoặc raw transcript/raw logs.
4. Chỉ sau validate handoff mới `/clear` hoặc tạo session mới trong **cùng ticket worktree**.
5. Session mới phải đọc handoff, rồi independently verify CWD, branch, HEAD, working tree và evidence trước khi tiếp tục.

A handoff indexes durable evidence; it is not a transcript replacement and does not mark pending work as done.

## Mode D — Recovery sau code change sai

```text
/rollback
→ /rollback diff <N>
→ /rollback <N> [file]
→ git status / git diff
→ rerun targeted tests
```

- `/rollback` là safety net của filesystem checkpoint, không thay Git.
- Sau restore, confirm code state và conversation state đều phù hợp trước action kế tiếp.
- Nếu Git/remote/subagent/external change không thể audit qua checkpoint, dùng Git evidence và ticket handoff; không đoán trạng thái.

## Durable fact placement

| Dữ kiện | Canonical nơi lưu |
|---|---|
| Code state | Git branch/commit/diff/test |
| Unfinished ticket transfer | ticket handoff |
| Approved reusable engineering lesson | accepted lesson, test/rule/skill |
| Cross-project, human-readable summary | optional approved OpenChamber Note |
| Raw chat/review | session transcript only; not durable knowledge |

