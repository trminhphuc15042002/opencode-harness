# Đồng bộ harness sang Claude Code CLI (dùng với T3 Code) — thiết kế

> **Trạng thái:** DRAFT, chờ anh Phúc duyệt. Chưa cài hay sửa gì ngoài file này.
> **Nguồn duy nhất:** `E:\config_harmess`. Mọi thứ sinh ra cho Claude Code đều suy ra từ đây.

## 1. Mục đích và lý do

Anh Phúc dùng OpenChamber + OpenCode 2 hằng ngày (giao task cho Forge, Forge điều phối subagent, kèm skill/MCP/plugin). Anh muốn thêm **T3 Code** làm giao diện (công ty cũng dùng, nhẹ, chạy được nhiều harness, điều khiển được từ điện thoại) và dần chuyển sang **Claude Code CLI** làm engine vì thích harness của nó. OpenCode 2 và OpenChamber vẫn dùng song song, không bị thay thế.

T3 Code chỉ là giao diện: nó chạy CLI thật nên đọc cấu hình của chính CLI đó. Claude Code hiện **chưa đọc được** Forge và subagent vì khác định dạng và khác nơi đọc. Thiết kế này lo phần đó.

## 2. Mục tiêu, không mục tiêu, anti-goal

**Mục tiêu**
- Sửa một chỗ ở `E:\config_harmess` thì cả OpenCode lẫn Claude Code cùng cập nhật.
- Forge chạy trên Claude Code với cùng vai trò, cùng subagent, cùng cổng kiểm tra (arbiter, ui-qa, sentinel) như trên OpenCode.
- Chạy được trong T3 Code (provider Claude) và trong terminal.

**Không mục tiêu**
- Không đổi hay làm hỏng bản OpenCode hiện có.
- Không đồng bộ plugin JS của OpenCode theo kiểu giữ nguyên mã; chỉ làm phần tương đương cho Claude Code.
- Không cố giống hệt 100%: phần nào lệch thì ghi lại (mục 6).

**Anti-goal (coi như thất bại dù chạy được)**
- Có hai bộ agent sửa tay tách rời nhau.
- Subagent chạy trên Claude Code mà mất giới hạn quyền (ví dụ `arbiter` hay `brainstorm` sửa được file, `forge` sửa được code).
- Ghi đè hoặc xoá cấu hình Claude Code sẵn có của anh (`~/.claude/settings.json`, hooks AgentPet, thư mục `skills/synced`).

## 3. Hiện trạng đã kiểm chứng

- `~/.config/opencode/agent`, `skills`, `commands` là junction trỏ vào `E:\config_harmess\agents|skills|commands`.
- 15 agent (1 primary `forge`, 14 subagent). Model đã là Claude (`claude-agent/sonnet|opus|haiku`), `variant` low/medium/high.
- Quyền khai báo trong frontmatter: `edit: deny`, `shell: deny`, `subagent: deny`, `webfetch/websearch: allow`; `cross-review` cho shell chỉ các lệnh git đọc; `forge` chỉ sửa `.forge/*` và shell chỉ cho một danh sách git đọc, còn lại hỏi.
- File agent không có `name`, nên Claude Code bỏ qua hoàn toàn.
- 28 skill dạng `SKILL.md` (cùng định dạng với Claude Code). `~/.claude/skills` đã chứa thư mục `synced` (của ứng dụng khác), không được đụng.
- Plugin OpenCode: `agentpet.js`, `gk-hooks.js`, `hindsight-memory.js`. Hook AgentPet đã có trong `~/.claude/settings.json`.
- MCP khai báo riêng từng công cụ (`opencode.json` vs `~/.claude.json`).
- `AGENTS.md` toàn cục của OpenCode là bản sao riêng (hash khác `rules/global-AGENTS.md`).
- Claude Code: chỉ đọc `.claude/agents` và `~/.claude/agents`; `AGENTS.md` chỉ được đọc khi không có `CLAUDE.md`; `/import` không hỗ trợ OpenCode.

## 4. Thiết kế

Một script `scripts/sync-claude-code.ps1` (chạy lại được nhiều lần, có `-Check` chỉ so sánh) đọc nguồn và tạo phần dành cho Claude Code ở **cấp user** (`~/.claude`), để dùng được mọi repo.

| Nguồn | Đầu ra cho Claude Code | Cách |
|---|---|---|
| `agents/*.md` (15 file) | `~/.claude/agents/<tên>.md` | **Sinh ra** (khác định dạng). Đầu file ghi "GENERATED, không sửa tay". Phần thân (nội dung hợp đồng) copy nguyên văn. |
| `skills/<tên>/` (28) | `~/.claude/skills/<tên>` | Junction từng skill. Không đụng `synced`. |
| `commands/*.md` | `~/.claude/commands/` hoặc skill tương đương | Cần spike (mục 7). |
| `rules/` + `AGENTS.md` toàn cục | `~/.claude/CLAUDE.md` chỉ chứa dòng `@` trỏ tới file nguồn | Import cấp user, không hiện hộp xác nhận. |
| MCP trong `opencode.json` | `claude mcp add --scope user ...` | Sinh từ cùng danh sách; tên tool đổi thành `mcp__<server>__<tool>`. |
| plugin `hindsight-memory.js`, `gk-hooks.js` | hook trong `~/.claude/settings.json` (gộp, không ghi đè) | Làm từng cái, tách việc riêng. |

**Quy tắc dịch frontmatter agent**
- Thêm `name` = tên file. `description` giữ nguyên.
- `model: claude-agent/sonnet|opus|haiku` → `model: claude-sonnet-5-5|claude-opus-5-5|claude-haiku-5-5` (ghim đúng phiên bản như hiện tại). `variant` → `effort`.
- `edit: deny` → `disallowedTools: Edit, Write, NotebookEdit`. `shell: deny` → thêm `Bash, PowerShell`. `subagent: deny` → thêm `Agent`.
- `webfetch/websearch: allow` → để mặc định (không chặn).
- `mode: primary` (Forge) không thành subagent mà dùng làm agent chính (`agent: forge`). Chọn cách bật xem mục 7.
- Quyền chi tiết (allowlist git của `cross-review` và `forge`, "chỉ sửa `.forge/*`") không khai báo thẳng được: làm bằng hook PreToolUse cho riêng agent đó. Có sẵn `hermes/plugins/forge-permissions/guard.py` làm gốc tham khảo.

## 5. Cách chạy và giữ đồng bộ

- Sửa nguồn rồi chạy `sync-claude-code.ps1` một lệnh. Skill thì junction nên cập nhật ngay, agent thì phải chạy lại script.
- `scripts/check.sh` gọi `-Check`: báo nếu file sinh ra đã lệch nguồn.
- Máy mới: một lệnh dựng lại (kèm 2 junction OpenCode hiện có).

## 6. Quy tắc khi có chỗ lệch

- Chọn cách gần nhất, **ghi vào bảng lệch** (`plans/claude-code-divergence.md`: chỗ nào, vì sao, rủi ro) để anh duyệt một lần.
- **Dừng lại hỏi** nếu chỗ lệch liên quan an toàn: quyền ghi file, shell, push, secret, hoặc làm yếu cổng kiểm tra.

Lệch đã biết:
- Prompt của Forge nhắc công cụ chỉ có ở OpenChamber (`openchamber_render`, `openchamber_web`, `session.link`, `question`). Ở T3 Code/Claude Code không có; thay bằng cách hỏi thẳng hoặc `AskUserQuestion`.
- Tên tool MCP và tool `skill` khác tên; chủ yếu ảnh hưởng chữ trong prompt, không ảnh hưởng chức năng.
- OpenCode tiếp tục một subagent bằng `sessionID`; Claude Code có cơ chế khác (resume subagent). Brief của Forge có nhắc `sessionID`.

## 7. Cần spike trước khi làm (chưa biết chắc)

1. **Chọn Forge trong giao diện, như OpenCode** (anh Phúc muốn chọn Forge ngay trong UI chứ không gõ lệnh hay `@agent-forge`; phiên thường vẫn là phiên thường).
   - **T3 Code (đường chính):** thêm một **instance Claude thứ hai tên "Claude Forge"** ở Settings → Providers, ô *Launch arguments* điền `--agent forge`. Khi tạo thread, anh chọn instance "Claude Forge" thay vì "Claude" thường. Tài liệu T3 Code xác nhận instance có ô Launch arguments (ví dụ `--chrome`, `--settings`). Cần spike: `--agent` có được T3 Code (Claude Agent SDK) nhận không.
   - **Claude Code CLI thuần:** không có bộ chọn agent trong phiên như OpenCode (theo tài liệu hiện tại). Cách gần nhất: lệnh tắt `forge` ở PowerShell (chạy `claude --agent forge`), hoặc skill `/forge` chọn từ menu `/` trong chat. Skill `/forge` chạy Forge như subagent nên yếu hơn: subagent không có `AskUserQuestion`, nên Forge không hỏi lại anh trực tiếp được, và không giới hạn được loại subagent nó gọi. Chỉ dùng như phương án dự phòng.
2. ~~Hook gắn trong frontmatter agent có chạy khi là agent chính không~~ **Đã có câu trả lời trong tài liệu:** hook trong frontmatter chạy ở cả hai trường hợp (subagent qua `@`/Agent tool, và agent chính qua `--agent`). Vẫn cần chạy thử một lần để chắc.
3. **Allowlist shell theo từng subagent** (`cross-review`) bằng hook: hook có biết đang chạy subagent nào (`agent_type`) không.
4. **Junction skill trên Windows** có được Claude Code nhận không; `commands/` nên là command hay skill.
5. Provider OpenCode trong T3 Code: có cho chọn agent chính (Forge) không, hay luôn dùng agent mặc định.

## 8. Việc để người xây quyết

- Cấu trúc script, cách phân tích frontmatter, định dạng báo lệch, thứ tự làm (agent → skill → MCP → hook).
- Chia nhỏ thành các ticket, mỗi ticket có tiêu chí chấp nhận riêng.

## 10. Kết quả kiểm tra bởi người xây độc lập

Đã trả lời bằng dữ liệu thật:
- **Secret trong MCP:** `opencode.json` không chứa API key/token (đã quét). Script chỉ chép lệnh và URL, không chép secret. Nếu sau này có secret, dừng lại hỏi.
- **File Claude Code sẵn có:** `~/.claude/CLAUDE.md`, `agents/`, `commands/` hiện **chưa tồn tại**. Chỉ có `settings.json` (hook AgentPet) và `skills/synced`, hai thứ này không được đụng.
- **`gk-hooks.js`:** chỉ chuyển tiếp sự kiện phiên sang GitKraken CLI, **không** ép quy tắc nào. `hindsight-memory.js` làm recall tự động đầu phiên và retain theo lô; quy tắc cứng số 3 (recall trước khi làm) một phần dựa vào nó, nên hook Hindsight là ticket riêng ưu tiên cao.

Quyết định nhỏ em tự chọn:
- **Phạm vi v1:** agents + skills + `CLAUDE.md`. MCP và hook là các ticket sau.
- **Công cụ chỉ có ở OpenCode/OpenChamber trong prompt Forge:** không viết lại thân prompt (giữ nguyên văn để `-Check` ổn định). Thêm một **đoạn mở đầu "Claude Code adapter"** vào file sinh ra, nói rõ tool nào thay bằng gì (giống `hermes/adapter-forge.md` trước đây).
- **Quyền sở hữu file:** chỉ file có dòng `GENERATED` mới do script quản lý; script không bao giờ xoá/ghi đè file không có dấu đó. MCP: chỉ thêm/cập nhật mục do script tạo, không xoá mục khác.
- **Agent chính:** **không** đặt `agent: forge` ở cấp user. Anh Phúc gọi Forge khi giao task, phiên thường vẫn là phiên thường.
- **Nên gọi bằng `claude --agent forge` thay vì `@agent-forge`:** chỉ khi Forge là agent chính thì mới giới hạn được loại subagent nó gọi (`tools: Agent(worker-low, worker-medium, ...)`). Chạy như subagent thì không giới hạn được, Forge có thể gọi cả agent có sẵn `general`/`Explore` mà quy tắc của Forge cấm. Nếu T3 Code chỉ cho `@`-mention, đó là một chỗ lệch cần ghi vào bảng lệch và xử lý bằng hook.
- **Độ sâu lồng nhau:** mặc định cho phép 3 tầng subagent dưới phiên chính, đủ cho Forge (gọi bằng `@`) → worker/arbiter. Không cần đổi.

## 11. Quyết định của anh Phúc

1. **Nếu Claude Code không ép được "Forge chỉ sửa `.forge/*`":** chưa chốt. Làm spike 1-3 trước rồi hỏi lại. Trong lúc chờ, **không** đưa Forge sang Claude Code; các subagent, skill và quy tắc vẫn làm được độc lập với quyết định này.
2. **`AGENTS.md` toàn cục chuẩn:** **gộp hai bản** (`rules/global-AGENTS.md` và `~/.config/opencode/AGENTS.md`). Em đối chiếu từng dòng, bỏ nội dung đã lỗi thời (ví dụ nhắc Hermes), giữ 4 quy tắc cứng, rồi đưa bản gộp cho anh duyệt trước khi dùng làm nguồn chung. Đây là việc đầu tiên của kế hoạch vì cả `CLAUDE.md` lẫn OpenCode đều đọc từ nó.

## 9. Các quyết định em tự chọn (anh có thể đổi)

- Sinh ở **cấp user** (`~/.claude`) thay vì từng repo.
- **Sinh file agent** thay vì dùng chung một file (định dạng quá khác nhau).
- Ghim đúng ID model như hiện tại thay vì alias `opus`/`sonnet`.
- Lệch thì chọn gần nhất + ghi lại, chỉ dừng hỏi khi liên quan an toàn.
