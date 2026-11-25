# Kế hoạch nâng cấp Forge, subagent và skill (3 đợt)

> **Trạng thái (26/11/2026):** đợt 1 (PR #82) và đợt 2 (PR #83) đã gộp vào main. Đợt 3: P3.2, P3.3b, P3.3c đã làm; P3.3d có danh sách chờ anh duyệt; P3.3a (`VACUUM`) chờ anh đóng OpenCode; P3.1 chưa làm, xét lại sau 5 ticket thật. Anh Phúc giao quyền gộp (26/11).
> **Mốc:** `c11c0d6`, bộ test 404 ca, OK (bỏ qua 7), chạy 224 giây.
> **Nguồn số liệu:** `opencode.db` (chỉ đọc). "21 ngày" là 04/11–25/11/2026, "5 ngày" là từ 21/11. Số liệu chưa có phiên chạy trên Claude Code/T3.

## 1. Mục tiêu

1. Luật quan trọng do script ép, không dựa vào việc agent nhớ.
2. Bài học cũ đến được tay người làm, với ít token hơn.
3. Lỗi được bắt sớm hơn, ít vòng trả lại hơn.
4. Mỗi thay đổi có số đo trước và sau.

**Không làm:** thêm agent mới, tự merge, tự chạy hàng đợi issue, hạ arbiter xuống model nhỏ, thêm proxy nén token, sửa repo công ty ngoài ticket.

## 2. Hiện trạng đã đo

| # | Phát hiện | Bằng chứng |
|---|---|---|
| E1 | Recall là phần lớn nhất trong chữ Forge đọc | 5 ngày: Hindsight 586k/1.395k ký tự (42%), shell 21%, read 14%, báo cáo subagent 5% |
| E2 | Recall trả quá dài | 5 ngày, mọi vai: 159 lần, 2,33 triệu ký tự, trung vị 7.193, lớn nhất 49.393; 110 lần không đặt `max_tokens` và `budget` |
| E3 | Tag dự án bị tách | `nexora-erp` 6328 (plugin tự ghi theo tên thư mục, viết thường), `Nexora-ERP` 456, `nexora-accounting` 243, `Nexora-Management-System` 18. Lệnh recall gắn tag Nexora chỉ dùng `nexora-accounting` (58) và `Nexora-ERP` (20), không lần nào dùng `nexora-erp` |
| E4 | **Lỗi cổng push:** miễn một phần bị hiểu là miễn toàn bộ | NACC-73: anh chỉ miễn 2 mục và ghi rõ KHÔNG miễn placeholder. `forge_gate.py:118` thấy có dòng `UI gate waived` là tắt hẳn cổng UI. ui-qa pass ở `2bf307a`, HEAD đã là `9b2433b`, gate vẫn PASS (em chạy lại hôm nay). Phần lệch lần này chỉ là comment nên chưa gây hại |
| E5 | Cổng push không kiểm arbiter | Cùng ca NACC-73: commit thêm sau khi arbiter duyệt rồi push, không có gì chặn |
| E6 | Brief đóng băng không đều | `.forge/task.md` của 7 worktree: từ 156 đến 18.142 byte; mục `Prior lessons` có ở 3 file, mục verify ở 4 file |
| E7 | Worker không dùng tool `skill` | 5 ngày: 0/28 phiên. Forge nạp `forge-fullstack` bằng tool `skill` 1 lần/46 phiên (21 ngày) |
| E8 | Repo Nexora không có `scripts/check.sh` | Mỗi brief tự chép lệnh verify, kèm mẹo cho pnpm shim hỏng |
| E9 | Arbiter bắt được lỗi thật, nhưng muộn | 21 ngày: 54 approve, 19 request changes, 8 không phân loại được. NACC-83 cần 3 lượt; lỗi ghi sổ sai lọt qua cả test xanh lẫn ui-qa |
| E10 | Test chạy lại nhiều nơi | 21 ngày: lệnh test tốn 512 phút ở worker, 189 phút ở arbiter |
| E11 | ui-qa đọc nhiều ảnh | 21 ngày: kết quả `read` 22,9 MB (gồm ảnh mã hóa) |
| E12 | Phiên Forge dài | Context đỉnh trung vị 124k, lớn nhất 452k token. Có phiên xử lý ba ticket (73, 77, 83) |
| E13 | Trình quét shell từ chối lệnh của Forge | 21 ngày: 38/890 lệnh, gần hết là `invalid-structure` |
| E14 | DB OpenCode phình | 9,6 GB, 58% trang trống, thu hồi được khoảng 5,5 GB |

**Đính chính so với tin nhắn trước:**
- Em nói bài học không được đưa vào brief. Đúng ra prompt gọi worker thường chỉ là con trỏ; bài học nằm trong `.forge/task.md`, nhưng chỉ 3/7 file có.
- Em nói nên giảm báo cáo subagent để Forge nhẹ hơn. Bỏ ảnh ra thì báo cáo chỉ chiếm 5%, thủ phạm chính là recall. Mục đó đã đổi thành P1.2 và P2.4.
- Em đề xuất gắn lại tag cũ và thêm `check.sh` vào Nexora. Hai việc này đổi thành cách ít rủi ro hơn ở P1.2 và P1.4, không phải sửa dữ liệu cũ hay repo công ty.

## 3. Thứ tự và phụ thuộc

```text
ĐỢT 1  P1.1 đo mốc ─┬─ P1.2 recall gọn
                    ├─ P1.3 vá cổng push
                    └─ P1.4 check do harness giữ ── P1.5 brief bằng script
ĐỢT 2  P2.1 kiểm máy trước review (cần P1.4)
       P2.2 worker thử phá code ── P2.3 thẻ form ghi dữ liệu (cần P1.5)
       P2.4 trạng thái ticket một lệnh      P2.5 ui-qa đo số theo lô
ĐỢT 3  P3.1 máy trạng thái (chỉ khi đạt điều kiện)
       P3.2 DB riêng từng slice    P3.3 dọn dẹp
```

Mỗi đợt là một worktree và một PR; mỗi mục là một hoặc vài commit riêng để hoàn lại được từng mục. Các mục cùng sửa `agents/forge.md` (P1.2, P1.3, P1.5, P2.1, P2.4) chạy tuần tự.

## 4. Đợt 1: đo mốc và vá chỗ hở

### P1.1 Công cụ đo `tools/forge_metrics.py` (cỡ M)
- **Làm:** đọc DB chỉ đọc, xuất JSON và bảng Markdown theo khoảng ngày: số phiên theo vai, token, context đỉnh, kích thước recall, kết luận arbiter/ui-qa, lỗi tool, số vòng theo ticket, push có SHA lệch kết luận.
- **File:** `tools/forge_metrics.py`, `tests/test_forge_metrics.py`, `plans/metrics/2026-11-25-baseline.json`.
- **Tiêu chí:**
  - AC1: mở DB bằng `mode=ro`; test chứng minh DB mẫu không đổi.
  - AC2: kết quả không chứa nội dung chat, lệnh hay secret; chỉ số và mã phiên.
  - AC3: chạy lại khoảng 04/11–25/11 hai lần ra cùng kết quả; phiên không phân loại được ghi `unknown`, không đoán.
  - AC4: chi phí quy ra tiền chỉ hiện khi có file giá kèm ngày đối chiếu; mặc định chỉ hiện token.
- **Rủi ro:** schema OpenCode đổi → script báo thiếu cột và dừng, không in số sai.

### P1.2 Recall gọn, đúng tag (cỡ M)
- **Sửa:** E1, E2, E3.
- **Làm:**
  - `rules/project-tags.json`: mỗi repo một tag chuẩn viết thường và danh sách tên cũ.
  - `tools/recall.py --repo <path> "<câu hỏi>"`: gọi API Hindsight với **mọi** tên của repo, in câu chữ và ngày, bỏ điểm số và id, tối đa 2.500 ký tự. Daemon tắt thì thoát mã 3 và nói rõ, không giả vờ rỗng.
  - Dữ liệu cũ giữ nguyên, không gắn lại tag. `plugins/hindsight-memory.js` ghi mới bằng tag chuẩn.
  - Vai có shell dùng `recall.py`; vai không có shell (`brainstorm*`, `plan-review`, `context-explorer`) vẫn gọi MCP nhưng luôn đặt `max_tokens: 1200`, `budget: low`.
  - Sửa câu chữ quy tắc cứng số 3 và cho phép lệnh này trong quyền shell của Forge.
- **File:** hai file mới trên, `plugins/hindsight-memory.js`, `rules/global-AGENTS.md`, `agents/forge.md`, `templates/worker-preamble.md`, `commands/recall.md`, test.
- **Tiêu chí:**
  - AC1: với repo Nexora, yêu cầu gửi đi có đủ ba tên `nexora-accounting`, `Nexora-ERP`, `nexora-erp`.
  - AC2: đầu ra không vượt 2.500 ký tự; cắt ở ranh giới mục và ghi số mục bị bỏ.
  - AC3: daemon tắt → mã 3, test có ca này.
  - AC4: bộ 10 câu hỏi thử (soạn từ bài học thật NACC-37/46/49/50/83): `recall.py` tìm được ít nhất bằng số bài học mà MCP tìm được.
- **Không đổi:** cấu hình MCP. Cả sáu server (hindsight, figwright, codegraph, miro, skillspector, codebase-memory) giữ nguyên; `recall.py` gọi cùng daemon cổng 9177. `retain`, `reflect` và các tool Hindsight khác vẫn qua MCP; recall qua MCP vẫn dùng được làm dự phòng. AC5: test xác nhận ticket này không sửa `opencode.json` hay `.claude.json`.
- **Đã thử API (25/11):** một yêu cầu chứa ba tag Nexora với `any_strict`, `budget: low`, `max_tokens: 600` trả 7 mục, 2.555 ký tự, có đủ cả ba tag, mất 11,5 giây. Mặc định của tool MCP là `budget: high`, `max_tokens: 4096`, đây là nguyên nhân của E2.
- **Rủi ro:** `nexora-erp` gồm hội thoại tự ghi nên nhiễu → xếp mục có tag `lesson` và `rule` trước, phần còn lại chỉ lấp chỗ trống.

### P1.3 Vá cổng push (cỡ M, cần `sentinel`)
- **Sửa:** E4, E5.
- **Làm:**
  - Miễn UI toàn phần chỉ khi ghi `UI gate waived: all — <ai> <ngày> <lý do>`. Miễn một phần ghi ở dòng mới `UI items waived: ...`; dòng này **không** tắt cổng, chỉ để ui-qa biết hàng nào được bỏ qua.
  - Dòng `UI gate waived` kiểu cũ báo lỗi `waiver-format` kèm cách sửa.
  - Thêm `.forge/arbiter.md` (`Verdict:`, `SHA:`) do arbiter ghi bằng một lệnh shell, như ui-qa đang làm.
  - HEAD khác SHA đã duyệt thì chỉ chấp nhận khi: phần lệch toàn tài liệu trong `docs/` hoặc README/CHANGELOG gốc, vì `*.md` ở nơi khác có thể là prompt (ui-qa chấp nhận thêm file test), hoặc anh ghi `Delta accepted: <ai> <ngày> <SHA> <lý do>`.
  - Trivial được miễn arbiter khi brief ghi `Difficulty: trivial`, diff đúng một file và không chạm đường dẫn nhạy cảm.
  - Chặn Forge và worker ghi `.forge/arbiter.md`, `.forge/ui-qa.md` ở cả quyền OpenCode lẫn hook Claude. Đây chặn nhầm lẫn qua tool sửa file, không chặn được việc cố ý ghi qua shell.
  - Đọc file có BOM (từng phải sửa tay ở AgentPet).
- **File:** `tools/forge_gate.py`, `tests/test_forge_gate.py`, `agents/{forge,arbiter,ui-qa}.md`, `templates/task-brief.md`, `tools/claude_agent_guard.py`, `tools/sync_claude_code.py` và test của chúng.
- **Tiêu chí:**
  - AC1: dựng lại ca NACC-73 (miễn một phần, ui-qa cũ, HEAD mới) → gate thoát 1. Test này phải đỏ trên `c11c0d6`.
  - AC2: thiếu, không phải approve, hoặc SHA cũ của arbiter → thoát 1, mỗi loại một test.
  - AC3: lệch chỉ tài liệu trong `docs/` → PASS; lệch một dòng `.ts` → thoát 1 nếu không có `Delta accepted` đúng SHA.
  - AC4: trivial hai file → thoát 1.
  - AC5: cùng một brief, OpenCode và Claude Code cho kết quả gate giống nhau.
- **Chuyển tiếp:** luật arbiter chỉ áp cho brief có dòng `Gate: v2` do mẫu mới tạo, nên ticket dở không bị chặn giữa chừng. Phần vá miễn UI áp ngay. Sau 2 tuần bỏ ngoại lệ.

### P1.4 Bộ check do harness giữ (cỡ S)
- **Sửa:** E8. Không đụng repo công ty; nhánh cũng không tự sửa được bài kiểm tra của mình.
- **Làm:** `checks/<repo>.sh <baseline>` và `tools/verify.py --repo <worktree> <baseline>`. Cho Nexora: cùng lệnh với CI (`pnpm lint`, `typecheck`, `test`, `build`), chạy tuần tự, tự tìm pnpm thật khi shim hỏng. Kết quả ghi `.forge/checks.md` (SHA, PASS/FAIL, thời gian, 80 dòng cuối) và log đầy đủ.
- **File:** `checks/nexora-accounting.sh`, `tools/verify.py`, test. Harness dùng `scripts/check.sh` sẵn có.
- **Tiêu chí:**
  - AC1: repo có file check thì chạy file đó, không thì chạy `scripts/check.sh` lấy từ **baseline**; không có cả hai → FAIL.
  - AC2: worktree bẩn hoặc HEAD đổi trong lúc chạy → FAIL.
  - AC3: quá giờ → FAIL và dừng cả tiến trình con; không để dev server sót.
  - AC4: chạy trên `main` của Nexora ra PASS; cố ý làm đỏ một test ra FAIL.
- **Ngoài phạm vi:** e2e Playwright vẫn để CI chạy.

### P1.5 Brief sinh bằng script (cỡ M)
- **Sửa:** E6, E7.
- **Làm:**
  - `tools/brief.py lint <task.md>`: báo mục thiếu hoặc rỗng, placeholder `<...>` còn sót, chữ hỏng, AC không có ca kiểm, thiếu `Prior lessons` (được ghi `none — recalled <ngày>`).
  - `tools/brief.py build --role worker-medium --slice S1`: ghép preamble, baseline SHA, AC, phạm vi, verify, bài học và **thẻ** phù hợp thành `.forge/brief-<n>.md`.
  - Thẻ là file ngắn (tối đa 2 KB) trong `skills/worker-dispatch/cards/`: `tdd`, `debug`, `ui-figma`, `contract`. Chọn theo dòng `Cards:` trong brief và theo loại file. Worker nhận sẵn chữ, không phải tự nạp skill.
- **File:** `tools/brief.py`, `skills/worker-dispatch/cards/*`, `templates/task-brief.md`, `agents/forge.md`, `agents/worker-*.md`, test.
- **Tiêu chí:**
  - AC1: lint bắt được lỗi của `task.md` NACC-64 (156 byte) và NACC-77; mẫu chuẩn thì sạch.
  - AC2: brief sinh ra có đủ AC đúng nguyên văn; chạy hai lần ra cùng nội dung.
  - AC3: thẻ vượt 2 KB → test đỏ.
  - AC4: phần chữ viết tay của Forge (bối cảnh, hướng dẫn riêng) vẫn chèn được; không làm nghèo brief kiểu NACC-83.
  - AC5: phần thân `agents/forge.md` không thêm dòng (frontmatter thêm 6 dòng quyền).
- **Dùng thử:** một ticket thật trước khi bắt buộc.

**Cổng đợt 1:** check harness xanh, một ticket Nexora thật đi hết luồng mới, chạy lại P1.1 để có số so sánh.

## 5. Đợt 2: bớt vòng sửa và token

### P2.1 Kiểm máy trước khi gọi reviewer (cỡ S, cần P1.4)
- **Làm:** Forge chỉ gọi arbiter/ui-qa khi `.forge/checks.md` PASS đúng HEAD. FAIL thì trả worker kèm 80 dòng cuối, không tốn lượt reviewer. Arbiter đọc log này thay vì chạy lại toàn bộ; vẫn chạy test đích, thử phá code và tự chạy lại cả bộ khi nghi ngờ.
- **File:** `agents/{forge,arbiter}.md`, `testing/README.md`, `tools/forge_gate.py`, test.
- **Tiêu chí:** AC1: gate thoát 1 khi `checks.md` thiếu, FAIL hoặc lệch SHA. AC2: luật "arbiter chạy verify một lần" được đổi ở **mọi** nơi nhắc tới; test quét không còn câu cũ. AC3: arbiter vẫn phải nêu ít nhất một thứ tự tay thử phá.
- **Rủi ro:** log sinh nhầm môi trường → `checks.md` do script harness tạo, kèm SHA và thời điểm; worker không được ghi.

### P2.2 Worker thử phá code trước khi báo xong (cỡ S, cần P1.5)
- **Sửa:** E9. Lỗi "test xanh nhưng không bắt được gì" đã lặp ở NACC-46 và harness.
- **Làm:** thẻ `mutation`: mỗi AC có logic mới, phá đúng dòng xử lý, chạy test đích, ghi `AC | dòng đã phá | test đỏ | đã khôi phục`. Tối đa 6 lần mỗi lượt. Khôi phục từ bản sao, không dùng `git checkout --` khi chưa commit.
- **Tiêu chí:** AC1: báo cáo thiếu bảng → Forge trả lại trước khi gọi arbiter. AC2: arbiter kiểm lại ngẫu nhiên 2 dòng; dòng sai là `request changes`. AC3: AC chỉ đổi chữ hoặc tài liệu ghi `n/a` kèm lý do.

### P2.3 Thẻ form ghi dữ liệu (cỡ S, cần P1.5)
- **Làm:** thẻ `form-posting`, tự gắn khi brief có form gửi dữ liệu. Nội dung lấy từ lỗi đã gặp:
  - giá trị gửi đi bằng giá trị đang hiện, kể cả khi sửa lúc đang gửi hoặc chờ xác nhận;
  - giá trị sai khác với ô trống (ngày `31/02`);
  - combobox: đổi, xóa, chữ gõ dở, dấu cách cuối, reset sau khi gửi;
  - mọi nhánh "chưa đủ" đều có lỗi gắn đúng ô: `aria-invalid`, `aria-describedby`, viền lỗi;
  - trạng thái ngay sau gửi thành công và sau lỗi mạng; Esc trong dropdown không đóng drawer;
  - test không phụ thuộc thứ tự; cập nhật cột mong đợi trong `docs/test-cases.md`.
- **Tiêu chí:** AC1: mỗi dòng ghi ticket nguồn. AC2: chạy thử arbiter với diff giả có lỗi "sửa lúc đang gửi" → có nêu lỗi. AC3: `plan-review` báo khi brief có form mà thiếu thẻ.

### P2.4 Trạng thái ticket bằng một lệnh (cỡ S)
- **Sửa:** E12, E13.
- **Làm:** `tools/ticket_status.py --repo <worktree>` in tối đa 40 dòng: nhánh, HEAD, baseline, file bẩn, diff stat, checks, arbiter, ui-qa, gate, bước nên làm tiếp. Thay chuỗi lệnh git rời. Forge đề nghị phiên mới khi đổi ticket hoặc context vượt 200k; phiên mới khôi phục từ `.forge/` và lệnh này.
- **Tiêu chí:** AC1: chỉ đọc, chạy không cần hỏi quyền. AC2: phiên mới chỉ có đường dẫn worktree vẫn nói đúng bước kế tiếp trên 3 ticket mẫu. AC3: thiếu file thì ghi `missing`, không đoán.

### P2.5 ui-qa đo số theo lô (cỡ M)
- **Sửa:** E11.
- **Làm:** thêm `cdp_qa.py measure <tab> <spec.json>`: một lần trả bảng giá trị của nhiều phần tử và so với số Figma đã lưu. Ảnh vẫn chụp đủ làm bằng chứng nhưng ui-qa chỉ **đọc** một ảnh mỗi khung hình cho mỗi màn, cộng các hàng lệch.
- **Tiêu chí:** AC1: cùng màn NACC-73, số hàng lệch tìm được không ít hơn lần trước. AC2: selector không thấy → hàng fail, không bỏ qua. AC3: dung lượng `read` mỗi lượt ui-qa giảm ít nhất một nửa trên 3 lượt thử.
- **Rủi ro:** số đúng nhưng nhìn sai (chồng lớp, cắt chữ) → vẫn bắt buộc một ảnh mỗi khung hình.

**Cổng đợt 2:** 5 ticket thật hoặc 2 tuần, rồi chạy lại P1.1 và quyết đợt 3.

## 6. Đợt 3: nền tảng

### P3.1 Máy trạng thái ticket (cỡ L, có điều kiện)
- **Chỉ làm khi** sau đợt 2 vẫn có từ 2 lần bỏ bước hoặc sai thứ tự, hoặc từ 2 lần mất trạng thái khi đổi phiên.
- **Làm:** `tools/ticket.py advance <bước>`: `intake → plan → approved → build → checks → review → ready → pushed`. Script từ chối bước thiếu file chứng minh. Nguồn sự thật vẫn là file trong `.forge/`; `state.json` chỉ ghi bước và số vòng.
- **Tiêu chí:** AC1: mỗi bước sai có test bị từ chối kèm lý do. AC2: xóa phiên giữa chừng rồi chạy tiếp được. AC3: quá 3 vòng thì chỉ còn `blocked`. AC4: không có lệnh nào push hay merge.

### P3.2 Database riêng cho từng worktree (cỡ M, cần `sentinel`)
- **Làm:** `tools/ticket_db.py create|drop --worktree <path>` cho Postgres local: tạo `<db>_t_<worktree>_<hash>` bằng bản chép của DB dev (chạy `pg_dump` trong container), ghi `.env` đã được ignore (Nexora đọc `.env` ở gốc worktree, không đọc `.env.local`), không in chuỗi kết nối. Dùng khi từ hai slice cùng chạm DB, hoặc ui-qa chạy song song.
- **Tiêu chí:** AC1: từ chối mọi host ngoài `127.0.0.1`/`localhost`. AC2: chỉ xóa DB có tiền tố `nacc_t_`, do tool tạo và khớp worktree. AC3: migration ở slice A không thấy ở slice B. AC4: không secret nào vào log hay git. AC5: `.env` đã có thì dừng, không ghi đè.
- **Cần kiểm trước:** Nexora đọc `.env` theo thứ tự nào, cổng DB dev (ui-qa từng dùng 5433), seed có tạo được DB mẫu không.

### P3.3 Dọn dẹp (bốn việc rời)
| Việc | Cách làm | Tiêu chí |
|---|---|---|
| a. Thu nhỏ DB OpenCode | Anh đóng OpenCode/OpenChamber; sao lưu sang E: (còn 426 GB); `integrity_check`; `VACUUM`; `integrity_check` lại | Số phiên trước và sau bằng nhau; mở lại được; giữ bản sao 7 ngày |
| b. Đưa `guard.py` ra khỏi `hermes/` | Chuyển sang `tools/guard/`, để shim ở chỗ cũ một đợt; sửa arbiter, gate, split_check, test. Cần `sentinel` | Cùng diff cho cùng kết quả trước và sau; test guard xanh |
| c. Gom tài liệu | 5 file gốc hơn 105 KB: mỗi chủ đề một nơi, nơi khác trỏ tới | Danh sách câu luật trước và sau không mất câu nào; test liên kết xanh |
| d. Phần Hermes không còn dùng | Lập danh sách, đánh dấu đang dùng (`qa_browser.py`, `cdp_qa.py`, `hindsight/`), **hỏi anh** rồi mới xóa | Không xóa gì trước khi anh duyệt danh sách |

## 7. Chỉ số theo dõi

| Chỉ số | Mốc | Mục tiêu sau đợt 2 |
|---|---|---|
| Phần chữ Forge đọc đến từ recall | 42% (5 ngày) | ≤ 15% |
| Độ dài trung vị một lần recall | 7.193 ký tự | ≤ 2.500 |
| Push có HEAD lệch kết luận mà không được anh chấp nhận | 1 ca đã xác nhận (NACC-73) | 0 |
| Brief đóng băng qua lint | chưa có lint | 100% ticket mới |
| Arbiter request changes / lượt phân loại được | 19/73 (26%) | ≤ 18% |
| Lượt reviewer chạy trên bản build/test đỏ | đo ở P1.1 | 0 |
| Thời gian arbiter chạy test | 189 phút / 21 ngày, 81 phiên | giảm một nửa trên mỗi phiên |
| Lỗi shell `invalid-structure` của Forge | 38 / 21 ngày (gồm 1 lỗi `unterminated-quote`) | ≤ 10 |
| **Chốt an toàn:** lỗi PO hoặc CI bắt được sau khi arbiter duyệt | đo ở P1.1 (thủ công theo ticket) | không tăng |

Các mục tiêu là đề xuất, không phải dự báo. Chốt an toàn tăng thì dừng và hoàn lại thay đổi gần nhất, dù các số khác đẹp hơn.

## 8. Cách thực hiện

- Mỗi ticket: worktree riêng từ `origin/main`, baseline ghi lại, worker tuần tự, `bash scripts/check.sh <baseline>`, arbiter mới. P1.3, P3.2, P3.3b thêm `sentinel`.
- `agents/`, `skills/`, `plugins/` nối thẳng vào OpenCode: **merge vào main là có hiệu lực ngay**. Không sửa trong checkout chính; merge khi không có ticket đang chạy.
- Sau merge chạm `agents/`: chạy `python tools/sync_claude_code.py` rồi `--check`, và thử một lần gọi thật trên OpenCode và Claude Code.
- Đổi một luật thì sửa mọi nơi nhắc tới: `agents/`, `skills/`, `templates/`, `workflows/`, tài liệu.
- Hoàn lại: revert PR của mục đó. P1.2 và P1.4 không chạm dữ liệu cũ nên revert là đủ.
- `hermes/hindsight/daemon.env` đang có sửa đổi chưa commit của anh, không ticket nào đụng tới.

## 9. Quyết định

D1–D6: anh Phúc chọn theo cột "Em khuyên" (25/11/2026).

| # | Câu hỏi | Em khuyên |
|---|---|---|
| D1 | Sửa câu chữ quy tắc cứng số 3 để cho phép `recall.py` thay MCP? | Có |
| D2 | Commit code sau khi arbiter duyệt: bắt duyệt lại, hay anh ghi `Delta accepted`? | Cho cả hai; mặc định duyệt lại |
| D3 | Arbiter được dùng kết quả check do script harness chạy, thay vì tự chạy cả bộ? | Có, giữ quyền tự chạy lại |
| D4 | Giữ bộ check Nexora ở harness thay vì thêm vào repo công ty? | Có |
| D5 | Bắt đầu từ đâu? | Cả đợt 1, theo thứ tự P1.1 → P1.3 → P1.2 → P1.4 → P1.5 |
| D6 | Làm cả ba đợt rồi kiểm một lần, hay từng đợt? | Làm liền mạch, gộp vào main theo từng đợt; anh kiểm một lần mỗi đợt |

D1 chặn P1.2, D2 chặn P1.3, D3 chặn P2.1, D4 chặn P1.4. P1.1 không chờ quyết định nào.
