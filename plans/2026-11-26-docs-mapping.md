# Đối chiếu tài liệu trước và sau khi gom (26/11/2026)

Trước: 5 file, 105.554 byte. Sau: 4 file, khoảng 83.000 byte. `CONFIG-INVENTORY.md` gộp hết vào hai file khác và bị xóa.

## Phần gỡ khỏi `REINSTALL-SETUP.md`

| Phần cũ | Nơi giữ bây giờ |
|---|---|
| 2. Năm trụ cột | `README.md` mục Nguyên tắc (cùng năm ý); `rules/working-principles.md` |
| 2. Source-of-truth boundary | `OPERATING-GUIDE.md` mục 1, "Source of truth" (đầy đủ hơn) |
| 2. Sơ đồ dispatch | `OPENCODE-SETUP.md` mục 1 |
| 3. Providers & Models | `OPENCODE-SETUP.md` mục 2 |
| 4. Roster, ~60 specialist agents, junction một nguồn | `OPENCODE-SETUP.md` mục 1, 2 |
| 4. Quy tắc routing tóm tắt | `OPENCODE-SETUP.md` mục 3.1, 3.2; `workflows/routing.md` |
| 5.1 Ticket → worktree | `OPERATING-GUIDE.md` mục 8; `workflows/ticket-to-worktree.md` |
| 5.2 Checklist + arbiter loop | `OPENCODE-SETUP.md` mục 4.2; `agents/forge.md` |
| 5.3 Review loop, tập kết luận | `OPERATING-GUIDE.md` mục 10; `workflows/cross-pr-review.md`; `agents/arbiter.md` |
| 5.4 UI/UX evidence gate | `OPERATING-GUIDE.md` mục 12; `workflows/ui-ux-evidence.md`; `agents/ui-qa.md` |
| 5.5 Learning, tooling | `OPERATING-GUIDE.md` mục 11; `workflows/learning.md`, `workflows/pr-review-learning.md` |
| 5.6 Context continuity | `OPERATING-GUIDE.md` mục 9; `workflows/context-continuity.md` |
| 6. Core, Security | `rules/core.md`, `rules/security.md` (nguồn gốc, từng câu) |
| 6. Skill loading policy | `OPENCODE-SETUP.md` mục 6; `rules/global-AGENTS.md` |
| 7. Thư mục skill, danh sách skill, junction | `OPENCODE-SETUP.md` mục 6 |
| 8. Plugins, deps, Hindsight | `OPENCODE-SETUP.md` mục 5, 7 |
| 9. MCP, policy | `OPERATING-GUIDE.md` mục 7 (trạng thái); `OPENCODE-SETUP.md` mục 8 (policy) |
| 12. Verification ladder, evidence rules | `testing/README.md` (nguồn gốc); `OPENCODE-SETUP.md` mục 3.3 |
| 12. Lệnh test của harness | `OPERATING-GUIDE.md` mục 14.D; `README.md` mục Bắt đầu |
| 13. GitHub routing | `OPENCODE-SETUP.md` mục 9; `rules/global-AGENTS.md` |

Giữ nguyên trong `REINSTALL-SETUP.md`: bản đồ vị trí, OpenChamber, memory, quy trình tái lập, cookbook, troubleshooting, cây thư mục.

## `CONFIG-INVENTORY.md`

| Phần cũ | Nơi giữ bây giờ |
|---|---|
| 1. Khu vực chính và phụ | `REINSTALL-SETUP.md` mục 1 (thêm `.local/bin`, `E:\tools`) |
| 2.1 `opencode.json` (default_agent, provider, mcp, agent) | `OPENCODE-SETUP.md` mục 5 |
| 2.1 Bảng roster | `OPENCODE-SETUP.md` mục 2 |
| 2.2 Junction agent | `OPENCODE-SETUP.md` mục 1 |
| 2.3 Discover skill, `pick-ui-library` | `OPENCODE-SETUP.md` mục 6 |
| 7. Bản đồ backup | `REINSTALL-SETUP.md` mục 14 bước 1 |
| 8. Lịch sử 2026-10-23, 2026-08-08 | `OPENCODE-SETUP.md` mục 11, mục 6 |

## Câu không chuyển, vì đã sai hoặc lỗi thời

| Câu cũ | Lý do |
|---|---|
| Dispatch tuần tự, tối đa 3 subagent song song | Trái luật hiện tại: theo slice, tối đa 4 (`workflows/routing.md`) |
| "Skill muốn discover thì tạo junction từng skill" (`OPENCODE-SETUP.md`) | Trái câu ở `CONFIG-INVENTORY.md` và thực tế: một junction cho cả thư mục |
| `ui-qa` chạy `variant: low`, dùng `openchamber_web` | `agents/ui-qa.md` cấm `openchamber_web` để gõ; chạy `medium`, Forge QA browser |
| `cross-review` effort mặc định | Frontmatter là `variant: medium` |
| `claude-mem.js`, `am-capture` trong danh sách plugin | Đã tắt 2026-10-23, không có trong `plugins/` |
| `tools/verify_cross_review_profile.py` | File không tồn tại |
| Repo "chưa có remote" | Remote `origin` đã có |
| Đổi model `cx/gpt-5.6-*`, cập nhật 9router (2026-08-08) | Model và 9router đã gỡ 2026-10-20; mốc lịch sử tương ứng vẫn còn ở mục 11 |
| Cổng 3111, 3113, 20128 trong lệnh kiểm tra dịch vụ của `OPENCODE-SETUP.md` | Thuộc 9router và dịch vụ cũ; Hindsight là 9177 |
