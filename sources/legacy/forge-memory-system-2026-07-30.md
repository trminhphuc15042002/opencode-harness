# Forge Memory System — Cơ Chế Ghi Lesson & Evolution

> Export ngày 2026-07-30. Tài liệu hoá cơ chế **tự động ghi lại bài học và tiến hoá** của Forge.
> Đây KHÔNG phải skill — nó là **3 hook/script Node.js** chạy ngầm, không cần AI can thiệp.
> Nguồn sự thật: `~/.claude/hooks/forge-memory-{load,save}.cjs`, `~/.claude/forge/scripts/forge-consolidate.cjs`, `~/.claude/settings.json`.

---

## 1. Tổng quan kiến trúc

Hệ thống gồm **3 thành phần** và chạy theo mô hình **Inbox Pattern** — không ghi trực tiếp vào file production, mà đệm qua inbox rồi mới validate và promote.

```
                    ┌──────────────────────────────────────────┐
                    │  PHIÊN LÀM VIỆC (transcript .jsonl)      │
                    └────────────────┬─────────────────────────┘
                                     │
              ┌──────────────────────┴──────────────────────┐
              │                                             │
        [SessionStart]                              [PreCompact | Stop]
              │                                             │
              ▼                                             ▼
   ╔═══════════════════════╗                    ╔═══════════════════════╗
   ║ forge-memory-load.cjs ║                    ║ forge-memory-save.cjs ║
   ║   (ĐỌC — nạp context) ║                    ║   (GHI — trích xuất)  ║
   ╚═══════════════════════╝                    ╚═══════╦═══════════════╝
              │                                         │
              │ nạp vào context:                        ├─► memory/inbox/*.md      (lesson thô)
              │  • preferences.md                       ├─► memory/sessions/*.md   (log phiên)
              │  • lessons.md (30 dòng cuối)            ├─► agents/{ag}/evolution.md (nếu khớp agent)
              │  • projects/{project}.md                │
              │  • sessions/ (phiên gần nhất)           └─► maybeConsolidate()
              │  • agents/{ag}/identity.md                        │
              ▼                                                   ▼
        Forge biết mình là ai                    ╔═══════════════════════════╗
        + bối cảnh dự án                         ║  forge-consolidate.cjs    ║
                                                 ║  (VALIDATE → PROMOTE)     ║
                                                 ╚═══════╦═══════════════════╝
                                                         │
                       ┌─────────────────────────────────┼──────────────────────────┐
                       ▼                 ▼               ▼              ▼           ▼
                 lessons.md        decisions.md      graph.md   inbox/processed/  consolidation-log.md
                 (max 100)          (max 100)     (pattern chéo)   (lưu trữ)        (metrics)
                       │
                       └─► agents/{agent}/memory/lessons.md   (routeToAgent — bản sao theo agent)
```

### Nguyên tắc thiết kế
| Nguyên tắc | Ý nghĩa |
|---|---|
| **Silent operation** | Không in stdout, không spam reminder. Hook khoẻ là hook vô hình. |
| **Non-blocking** | Mọi lỗi đều `catch {}` rồi `exit 0` — tuyệt đối không làm vỡ session. |
| **Inbox trước, promote sau** | Chống hỏng file production (bài học từ 08/04, khi `lessons.md` từng bị mục lần đầu). |
| **Không cần AI** | Toàn bộ trích xuất bằng regex trên transcript, chạy tự động. |

---

## 2. Đăng ký hook (`~/.claude/settings.json`)

| Event | Matcher | Script |
|---|---|---|
| `SessionStart` | `startup\|resume\|clear\|compact` | `forge-memory-load.cjs` |
| `PreCompact` | `manual\|auto` | `forge-memory-save.cjs` |
| `Stop` | `*` | `forge-memory-save.cjs` |

`forge-consolidate.cjs` **không** đăng ký hook và **không** có cron — nó chỉ được gọi từ trong `forge-memory-save.cjs` qua `maybeConsolidate()`. (Comment đầu file ghi *"Cron: Weekly Sunday 22:00 via CronCreate"* nhưng cron đó chưa từng được tạo.)

---

## 3. Bản đồ file

```
~/.claude/forge/
├── evolution.md                     ← Journal chính của Forge (viết TAY, 721 dòng)
├── checkpoint.last.json             ← Snapshot lúc PreCompact
├── agents/
│   ├── anvil/  {identity.md, evolution.md, memory/lessons.md}
│   ├── crucible/ {…}
│   └── ember/  {…}
├── scripts/
│   └── forge-consolidate.cjs        ← Validate + promote inbox
└── memory/
    ├── preferences.md               ← Sở thích của anh (viết tay)
    ├── lessons.md                   ← Bảng bài học kỹ thuật (TỰ ĐỘNG, max 100)
    ├── decisions.md                 ← Quyết định kiến trúc (TỰ ĐỘNG, max 100)
    ├── graph.md                      ← Pattern xuất hiện ở ≥2 dự án
    ├── consolidation-log.md          ← Metrics mỗi lần consolidate (577K)
    ├── .last-consolidation           ← Timestamp lần chạy cuối
    ├── projects/{b13,belive,simplify}.md   ← Bối cảnh theo khách (viết tay, ĐÃ ĐÓNG BĂNG từ 09/04)
    ├── sessions/*.md                 ← Log phiên (giữ 30 file gần nhất)
    └── inbox/
        ├── *.md                      ← Lesson thô chờ validate
        └── processed/                ← Đã xử lý, lưu trữ
```

---

## 4. Luồng GHI chi tiết — `forge-memory-save.cjs` (443 dòng)

Chạy khi **PreCompact** hoặc **Stop**.

### Bước 1 — `parseTranscript()` (dòng 67)
Đọc file transcript `.jsonl`, quét từng dòng JSON, thu:

| Trường | Cách lấy |
|---|---|
| `messageCount` | Đếm message `type === 'user'` |
| `hasImages` | Có block `type === 'image'` |
| `toolsUsed` | Tên tool từ block `tool_use` (tối đa 20) |
| `editedFiles` | `input.file_path` của tool **Write/Edit** (tối đa 20) |
| `topics` | 5 message đầu của anh, cắt 200 ký tự |
| `cwd` | Regex `/Working Directory:\s*`?([^\n`]+)/i` từ message system |
| `trigger` | Message đầu tiên, cắt 120 ký tự |

**Cổng chặn:** `messageCount < 3` → `exit 0`, bỏ qua phiên vụn.

### Bước 2 — `detectProject(cwd)` (dòng 51)
Khớp keyword trong đường dẫn CWD → ra `{ project, agent }`:

```js
b13 | ono | silvertime | railsacademy   →  { project:'b13',      agent:'anvil'    }
belive | medusa                          →  { project:'belive',   agent:'crucible' }
simplify | bhyt                          →  { project:'simplify', agent:'ember'    }
(không khớp)                             →  { project:'global',   agent:''         }
```

> ⚠️ Map này bị **lặp lại ở 3 chỗ** và phải giữ đồng bộ tay: `forge-memory-save.cjs:54-59`, `forge-memory-load.cjs:21-25` (`AGENT_MAP`), `forge-consolidate.cjs:35-39` (`PROJECT_AGENT_MAP`).

### Bước 3 — `detectLessons()` (dòng 193) — **trái tim của cơ chế**
Chỉ quét **message của assistant** (nơi chứa kiến thức đã tổng hợp), bỏ qua message người dùng. Với mỗi message dài ≥50 ký tự, thử 6 pattern:

| # | Category | Regex trigger | Capture |
|---|---|---|---|
| 1 | `fix` | `fixed\|resolved\|the (issue\|problem\|bug) was\|root cause(d)?\|the fix is\|solution:` | `(.{20,150})` |
| 2 | `warning` | `CRITICAL\|IMPORTANT\|WARNING\|NEVER\|ALWAYS` | `(.{20,150})` |
| 3 | `lesson` | `lesson learned\|takeaway\|note to self\|remember that\|key insight` | `(.{20,150})` |
| 4 | `decision` | `decided to\|chose\|approach:\|strategy:` | `(.{20,150})` |
| 5 | `lesson` | `bài học\|lưu ý\|quan trọng\|phải nhớ\|không được\|luôn phải` | `(.{20,150})` |
| 6 | `fix` | `workaround\|the trick is\|turns out\|gotcha` | `(.{20,150})` |

- Dedup theo 50 ký tự đầu (lowercase).
- Lọc qua `isValidLesson()`.
- **Cap 3 lesson/phiên** (giảm từ 5 trong lần sửa 08/04).

### Bước 4 — `isValidLesson()` (dòng 173) — bộ lọc chất lượng
```js
length >= 25                                  // đủ dài
!/^[,;:.\-—*]/                                // không mở đầu bằng dấu câu
!/[*]$/                                       // không kết thúc bằng *
!(/\w$/ && length > 130)                      // không cắt giữa từ khi quá dài
includes(' ')                                 // không phải 1 từ dính liền
```

### Bước 5 — `writeToInbox()` (dòng 243)
Mỗi lesson thành 1 file `inbox/{YYYY-MM-DD}-{HHMMSS}-{category}-{n}.md`:
```markdown
---
type: fix
date: 2026-07-30
project: global
agent: forge
source: forge-memory-save
---
Nội dung lesson (ký tự | đã đổi thành —)
```

### Bước 6 — `appendAgentEvolution()` (dòng 302)
**Chỉ chạy khi CWD khớp một agent.** Append vào `agents/{agent}/evolution.md`:
```markdown
### 2026-07-30 16:45
- **Topic:** <80 ký tự đầu của message đầu>
- **Messages:** 42
- **Files:** file1.ts, file2.py, …   (tối đa 5, chỉ basename)
```

> 🔴 **`~/.claude/forge/evolution.md` (journal chính của Forge) KHÔNG bao giờ được hook ghi vào.** Nó 100% viết tay. Chỉ evolution của 3 agent con mới tự động — mà cả 3 đều chưa từng khớp CWD nào anh làm việc gần đây.

### Bước 7 — `writeSessionSummary()` (dòng 328)
Ghi `sessions/{date}-{HHMM}-{sessionId8}.md` — Trigger / Messages / Images / Tools / CWD / Files edited / Topics. Append nếu file đã tồn tại (một phiên compact nhiều lần).

### Bước 8 — `pruneOldSessions()` (dòng 282)
Giữ **30 file** mới nhất, xoá phần còn lại.

### Bước 9 — `maybeConsolidate()` (dòng 366)
Chạy `forge-consolidate.cjs` khi **một trong hai** điều kiện đúng:
- `inbox` có **≥ 5 file**, HOẶC
- lần consolidate cuối **> 7 ngày** (đọc từ `.last-consolidation`)

Gọi `execSync`, timeout 10s, `stdio: 'ignore'`.

---

## 5. Luồng VALIDATE & PROMOTE — `forge-consolidate.cjs` (408 dòng)

```
inbox/*.md → parseInboxFile() → phân loại theo type → promote → moveToProcessed()
                    │
                    ├─ type === 'decision'  →  promoteDecision()  →  decisions.md
                    └─ lesson|fix|warning   →  promoteLesson()    →  lessons.md
                                                      │
                                                      └─► routeToAgent() → agents/{ag}/memory/lessons.md
```

### `promoteLesson()` (dòng 98)
- Category ghi thành `{project}/{type}` nếu project ≠ global, ngược lại chỉ `{type}`.
- Escape `|` → `—`, xoá newline.
- Chặn nếu `length < 20` hoặc `isDuplicate()`.
- Append 1 dòng: `| {date} | {category} | {content} |`

### `isDuplicate()` (dòng 85)
So **40 ký tự đầu** (lowercase) với toàn bộ nội dung file đích. Thô nhưng đủ chống trùng lặp hiển nhiên.

### `pruneTableFile()` (dòng 131)
Cắt bảng còn tối đa **100 dòng data**, giữ dòng mới nhất (`slice(-maxRows)`).

### `updateGraph()` (dòng 196)
Tìm pattern xuất hiện ở **≥2 dự án**: tách từ ≥5 chữ cái, loại ~45 stop word, nếu 1 keyword xuất hiện ở 2 project khác nhau → thêm dòng vào `graph.md`.

### `writeMetrics()` (dòng 269)
Append vào `consolidation-log.md`: số promoted/discarded/duplicates, số bị prune, pattern mới, tổng lessons/decisions, inbox pending, số entry evolution của từng agent. Cảnh báo `⚠️ ALERT` nếu inbox pending > 20.

---

## 6. Luồng ĐỌC — `forge-memory-load.cjs` (350 dòng)

Chạy khi `SessionStart` (startup / resume / clear / compact). Nạp vào context:

| Nguồn | Giới hạn | Điều kiện |
|---|---|---|
| `memory/preferences.md` | — | luôn |
| `memory/lessons.md` | 30 dòng cuối | luôn |
| `memory/sessions/` (phiên gần nhất) | — | luôn |
| `memory/projects/{project}.md` | 40 dòng | CWD khớp `AGENT_MAP` |
| `agents/{agent}/identity.md` | 80 dòng | CWD khớp agent |
| `agents/{agent}/memory/lessons.md` | 30 dòng | CWD khớp agent |
| `checkpoint.last.json` | — | nếu có |

`readFile()` khi file dài hơn `maxLines` thì giữ **8 dòng header + N dòng cuối**, chèn `...(truncated)...` ở giữa.

---

## 7. Khiếm khuyết đã xác minh (2026-07-30)

### 🔴 D1 — `lessons.md` hỏng 83%: regex bắt nhầm khúc giữa câu

**Hiện trạng:** 83/100 entry bị cắt cụt, mất đầu câu, không mang được bài học.

**Root cause (đã reproduce bằng chứng tươi):** capture group `(.{20,150})` lấy **một cửa sổ 20-150 ký tự thô ngay sau keyword trigger**, hoàn toàn không biết ranh giới câu. Keyword như `quan trọng` / `root cause` xuất hiện *giữa* câu nên phần bắt được bắt đầu lơ lửng.

Chạy lại chính regex của hook lên câu thật:

| Câu gốc | Entry sinh ra | `isValidLesson` |
|---|---|---|
| `…**quan trọng hơn chuyện giờ giấc:** health-check cron chạy…` | `hơn chuyện giờ giấc:** health-check cron chạy…` | ✅ `true` |
| `…Root cause nghiêng SCD-gap prod-specific, chưa ship…` | `nghiêng SCD-gap prod-specific, chưa ship gì lên prod…` | ✅ `true` |
| `…**quan trọng nhất anh phải làm trước phỏng vấn**…` | `nhất anh phải làm trước phỏng vấn** (mục 7.3)…` | ✅ `true` |

Cả 3 khớp **đúng từng chữ** với entry đang nằm trong `lessons.md` (dòng 15, 89, 96).

**Vì sao `isValidLesson()` không chặn:** nó chỉ loại chuỗi mở đầu bằng **dấu câu** (`/^[,;:.\-—*]/`) — không loại chuỗi mở đầu bằng **chữ thường giữa câu**. Ba entry trên đều mở đầu bằng chữ thường (`hơn`, `nghiêng`, `nhất`) nên lọt sạch.

**Hướng sửa:**
1. Bỏ pattern 5 tiếng Việt hoặc siết trigger — `quan trọng` / `lưu ý` quá phổ biến trong văn nói.
2. Cắt theo **ranh giới câu** thay vì cửa sổ ký tự: bắt cả câu chứa keyword (`[^.!?\n]*[.!?]`), không phải 150 ký tự sau keyword.
3. Thêm vào `isValidLesson()`: loại chuỗi mở đầu bằng chữ thường / liên từ (`hơn`, `nhất`, `và`, `nhưng`, `thì`, `là`, `của`…).
4. Đặt canary — Gate B của chính anh: script tuần đếm % entry hỏng, vượt ngưỡng thì alert.

### 🔴 D2 — Bản sửa 08/04 đã regress
`evolution.md` (08/04) ghi *"Fixed forge-memory-save hook: added `isValidLesson()` validation, pipe sanitization, reduced cap to 3 lessons/session"* và *"cleaned lessons.md (118 lines → 26 valid entries)"*. Ba tháng sau: lại 100 entry, 83% hỏng. Bản fix chỉ dọn triệu chứng (dọn file + giảm cap) mà **không sửa cơ chế trích xuất** — nguồn rác vẫn nguyên.

### 🟡 D3 — `memory/projects/` đóng băng, không code nào ghi vào
Chỉ `forge-memory-load.cjs` ĐỌC; **không script nào GHI**. Cả 3 file dừng ở `Updated: 2026-04-09`.

### 🟡 D4 — `AGENT_MAP` không phủ dự án đang chạy
Map chỉ biết `b13 / belive / simplify`. Các dự án thực tế mấy tháng qua — **Disenparts, HRMS, Fincart, Gakken, Triple Mars, Nexora** — không khớp keyword nào → `agent = ''` → **không nạp project memory, không ghi agent evolution**. Nhánh agent của hệ thống coi như chết lâm sàng.

### 🟡 D5 — `evolution.md` chính lệch metadata
- Header `Last updated: 2026-04-09` nhưng file có entry 13/07 và 25/07.
- Ghi **sai tên anh 3 lần** (`Anh Thuận`, heading `## Anh Thuận's Preferences`) trong khi chính dòng 254 ghi *"Tên đúng: Võ Lâm Duy Thuần (KHÔNG phải Thuận)"*.
- Khoảng trống **09/04 → 13/07**: gần 3 tháng không entry nào, dù `lessons.md` nhận cả trăm entry cùng kỳ.

### 🟢 D6 — Cron chưa tồn tại
Comment đầu `forge-consolidate.cjs` khai *"Cron: Weekly Sunday 22:00"* nhưng không có cron thật. Ảnh hưởng thấp vì `maybeConsolidate()` đã phủ (ngưỡng 5 file / 7 ngày).

---

## 8. Bảng tra nhanh: cái gì tự động, cái gì tay

| File | Ghi bởi | Trạng thái |
|---|---|---|
| `memory/lessons.md` | 🤖 tự động (consolidate) | ⚠️ hỏng 83% |
| `memory/decisions.md` | 🤖 tự động (consolidate) | hoạt động |
| `memory/graph.md` | 🤖 tự động (consolidate) | hoạt động |
| `memory/sessions/*.md` | 🤖 tự động (save hook) | hoạt động |
| `memory/inbox/*.md` | 🤖 tự động (save hook) | hoạt động |
| `memory/consolidation-log.md` | 🤖 tự động (consolidate) | hoạt động |
| `agents/{ag}/evolution.md` | 🤖 tự động (save hook) | 💀 chết — CWD không khớp |
| `agents/{ag}/memory/lessons.md` | 🤖 tự động (routeToAgent) | 💀 chết — cùng lý do |
| **`forge/evolution.md`** | ✍️ **TAY** | ⚠️ lệch metadata |
| `memory/preferences.md` | ✍️ tay | ổn |
| `memory/projects/*.md` | ✍️ tay | 🧊 đóng băng từ 09/04 |

---

## 9. Thứ tự sửa đề xuất

1. **Sửa `detectLessons()` + `isValidLesson()` trước** — dọn file trước khi sửa nguồn thì lần thứ ba lại mục (đúng bài học D2).
2. **Cứu 17 entry còn nguyên**, phục hồi phần cụt bằng cách đối chiếu `consolidation-log.md` (577K, có thể còn bản đầy đủ) thay vì xoá trắng.
3. **Đặt canary** cho chính memory system — đếm % entry hỏng mỗi tuần, alert khi vượt ngưỡng.
4. Sửa D5 (3 chỗ sai tên + header ngày) — rẻ, 1 phút, không rủi ro.
5. Quyết D3/D4: hồi sinh nhánh agent/project (thêm dự án thật vào `AGENT_MAP` + cho `projects/` cơ chế tự ghi), **hoặc** bỏ hẳn theo YAGNI vì mỗi repo đã có `CLAUDE.md` riêng làm nguồn sống tốt hơn.

---

## 10. Câu hỏi chưa chốt

1. Nhánh agent (Anvil/Crucible/Ember) — hồi sinh hay khai tử? Nó chết 4 tháng và anh không mất gì.
2. `forge/evolution.md` nên tiếp tục viết tay, hay cần cơ chế bán tự động (Forge tự đề xuất entry cuối phiên, anh duyệt)?
3. Ngưỡng canary bao nhiêu % entry hỏng thì alert?
