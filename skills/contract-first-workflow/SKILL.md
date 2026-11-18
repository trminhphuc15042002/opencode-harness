---
name: contract-first-workflow
description: Use when a feature touches two or more sides (BE, FE, Infra) through a real seam, or a ticket has label contract, side or integrate.
version: 1.1.0
author: Forge Harness
license: MIT
metadata:
  tags: [contract, parallel-work, integration]
  related_skills: [forge-fullstack, system-design-review]
---

# Contract-first workflow (generic method)

Applies to any repo. Project-specific rules (who approves, which tracker, labels, ticket templates, who posts comments) are NOT here: they live in an untracked project file `<main checkout>/.local/contract-first-*.md` (main checkout = parent of `git rev-parse --git-common-dir`; `.local/` is git-excluded, so it is never committed or pushed and is absent from ticket worktrees). Never add it to a commit or MR. Rules in that file win over the defaults below.

## Defaults when no project file matches

- Approver: the human talking to Forge (not a named PO). Forge asks before the split is final.
- Tickets: Forge does not create tracker tickets from the split; it lists them in the plan for the human to create.
- Agent comments on tickets or MRs: none posted for the human; external text follows the global hard rules (no agent or tool names, results and evidence only).
- Sections 5 and 9 of the original team document (tracker layout, working with agents) are project-specific; keep their numbers free so references like "sections 1, 4, 6, 7" stay valid.

## How the harness uses it

Activates when the ticket has label `contract`, `side` or `integrate`, or when a feature crosses two or more sides through an API, event, shared table or config. Otherwise ignore it. Sequential work is a valid outcome (section 2): state the choice and the reason.

| Role | Does |
|---|---|
| Forge | Decides parallel, thin slice or sequential (sections 2 and 3), records why in the brief, reads the project file if the repo has one, and stops for the approver before any ticket is created. Copies `path@SHA` and the dependency line into each side brief. |
| brainstorm | Cuts vertical slices and finds seams (sections 1 to 3). Gives each hidden seam (shared table, migration, config, shared component) exactly one owner. |
| plan-review | Checks Phase 0 has all 5 conditions (section 3) and that no step edits a contract in place. |
| doc-writer | Drafts `contracts/<name>/README.md` and examples (section 4). |
| worker-* | Section 6: code on the contract at the SHA in the brief and on the stand-in, never edit the contract, never add a field outside it. Wrong or missing contract is a blocker for Forge. Done means verify is green on the contract examples, with output pasted; the feature is not done. |
| arbiter | Checks verify runs on both sides against the same examples, the SHA matches the brief, no field outside the contract was added. Breaking changes need all sides to re-sign (section 8). |

Brief fields for a contract slice: `Contract: <path>@<SHA>`, the dependency line, stand-in run command. Not covered: design to FE seams, review those as usual.

---

# Làm song song BE, FE, Infra quanh contract

Khi một feature cần nhiều phía (BE, FE, Infra, người hoặc agent) làm cùng lúc, chia việc theo cách dưới đây. Nhận ticket `side` thì đọc mục 1, 4, 6, 7. Nhận ticket `contract` hoặc `integrate` thì đọc thêm mục 8.

Cách này đang chạy thử. Các ngưỡng (khoảng 1 ngày công cho mỗi phía, bước chốt contract tối đa 20 đến 25% công feature) là con số khởi đầu, sẽ chỉnh sau vài feature đầu.

## 1. Ý chính

Mình chốt chỗ nối giữa các phía thành một file trước, kèm ví dụ. Mỗi người làm phần mình trên một bản giả (stand-in) phát lại đúng các ví dụ đó. Muốn đổi chỗ nối thì mở PR trên file contract, không sửa ngầm ở một phía. Chỗ nối nào xong trước thì ráp chỗ đó trước.

Lý do: hai bên làm cùng lúc thì giả định nào chưa ghi ra cũng có thể lệch. Backend "sửa nhỏ" trả `null` cho email, hay endpoint đổi sang trả mảng rỗng, là loại lỗi thường chỉ lộ ra lúc ráp. Khi giả định nằm trong contract, cả hai phía đọc cùng một file và máy kiểm được ai đang lệch.

## 2. Khi nào dùng

Dùng khi feature chạm từ hai phía trở lên qua một chỗ nối có thật (API, event, bảng dữ liệu dùng chung, config), và phần của mỗi phía từ khoảng 1 ngày công trở lên. Các trường hợp sau thì làm cách khác:

| Tình huống | Làm gì |
|---|---|
| Chưa rõ chỗ nối trông thế nào (feature lạ, API bên thứ ba chưa đọc docs) | Làm một lát mỏng (thin slice) chạy thật xuyên các phía trước, hard-code phần đã rõ, rồi mới viết contract cho phần còn lại |
| Muốn tả "xong" của một bên mà phải nói về nội bộ bên kia | Gộp về một người làm |
| Phần mỗi bên dưới khoảng 1 ngày công | Một người làm tuần tự, vì công chốt contract lúc này lớn hơn phần lợi |
| API công khai cho bên ngoài, prototype đổi hằng ngày, API chỉ chuyển tiếp | Không dùng contract kiểu này |

Làm tuần tự là kết quả hợp lệ. Người chia việc ghi rõ chọn cách nào và vì sao.

## 3. Sáu bước

| Bước | Làm gì | Qua bước khi |
|---|---|---|
| 1. Cắt dọc | Chia feature thành các lát, mỗi lát là một câu "người dùng làm được X và thấy Y" | Nói gọn trong một câu, ước lượng không quá 1 tuần |
| 2. Tìm chỗ nối | Với mỗi phần việc ghi: cần gì, làm ra gì, đụng tài nguyên chung nào | Chỗ nối ẩn (hai người cùng sửa một bảng, migration, file config, component chung) có đúng một chủ |
| 3. Chọn cách làm | Song song, lát mỏng trước, hay tuần tự (mục 2) | Đã ghi lý do |
| 4. Phase 0: chốt contract | Viết contract, ví dụ, stand-in, verify | Đủ 5 điều kiện bên dưới |
| 5. Làm song song | Mỗi bên code trên contract và stand-in | Không ai sửa contract tại chỗ |
| 6. Ráp từng chỗ nối | Thay stand-in bằng phần thật | Đủ điều kiện ở mục 8 |

Một lát phải chạy được đầu-cuối. "Tạo bảng" hay "viết API" chỉ là task con bên trong một lát.

Phase 0 xong khi đủ 5 điều:

1. Contract đã merge vào nhánh chính, ticket ghi đường dẫn kèm commit (`path@SHA`).
2. Có ít nhất 1 ví dụ thành công, 1 ví dụ lỗi, 1 ví dụ biên (danh sách rỗng, `null` khác với thiếu trường, trang cuối, giá trị lạ).
3. Stand-in phát lại các ví dụ đó, đã chạy trong môi trường dev của bên dùng, gọi thử một lần đi về được.
4. Bên làm ra (producer) có verify chạy trên cùng bộ ví dụ và fail khi lệch.
5. Bên dùng (consumer) đã ký (mục 7).

Phase 0 ngốn quá 20 đến 25% công cả feature thường có nghĩa là hình dạng chỗ nối chưa rõ. Lúc đó quay lại bước 3 và chuyển sang làm lát mỏng trước.

## 4. Contract gồm gì

Contract nằm trong repo của project, ở chỗ tự nhiên của stack: file OpenAPI, JSON Schema, proto, migration... Chưa có chỗ nào sẵn thì để ở `contracts/<tên-chỗ-nối>/`:

```
contracts/<tên-chỗ-nối>/
  README.md     chủ, bên dùng, người ký và hạn ký, chính sách trường lạ, thế nào là phá vỡ, lịch sử đổi
  <schema>      OpenAPI / JSON Schema / proto / DDL / file mẫu biến môi trường ...
  examples/     ok-*.json, error-*.json, edge-*.json
```

Ví dụ để ở dạng file dữ liệu cho máy đọc, câu mô tả trong ticket không tính. Mặc định bên dùng bỏ qua trường lạ, nên bên làm ra thêm một trường optional sẽ không làm vỡ ai.

Mỗi loại chỗ nối cần ghim thêm vài thứ:

| Loại | Ghim thêm | Stand-in | Verify |
|---|---|---|---|
| Gọi API (BE với FE, service với service) | Request/response, `null` khác thiếu trường, mã và format lỗi, auth (401 khác 403), phân trang, ngày/tiền/timezone, enum, idempotency | Phát lại ví dụ hoặc sinh từ contract | Bên làm ra: response khớp schema trên bộ ví dụ. Bên dùng: đọc đúng bộ ví dụ, payload thừa trường vẫn chạy |
| Event (queue, webhook) | Tên event, payload, khóa chống trùng, thứ tự, retry, bên nào nâng cấp trước | Payload mẫu, publisher giả | Bên làm ra: test schema. Bên dùng: xử lý được mẫu và mẫu gửi trùng |
| Dữ liệu dùng chung (nên tránh) | Một bên ghi, bên kia đọc qua API hoặc view; một người giữ thứ tự migration; seed | DB local có seed | Migration chạy sạch từ DB rỗng |
| Config, môi trường, build và deploy | Tên và format biến (file mẫu không chứa giá trị thật), tên secret, port, health check, lệnh build/start/migrate, domain, CORS | Môi trường local đặt đúng các tên đó | Deploy staging và smoke |
| Thứ tự deploy, feature flag | Bên nào deploy trước, flag che phần đang dở, ai gỡ flag và hạn gỡ | Flag tắt | Bật flag trên staging chạy được |
| Bên thứ ba (thanh toán, ERP...) | Như gọi API, thêm sandbox và hạn mức | Sandbox hoặc phát lại ví dụ | Contract test với sandbox |

Chỗ nối giữa design và FE chưa nằm trong cách này vì chưa có cách cho máy kiểm. Phần đó vẫn review như bình thường.

## 6. Khi cầm ticket side

Bạn code trên contract ở đúng commit ghi trong ticket, chạy với stand-in, và không sửa file contract trong lúc làm. Thấy contract sai hoặc thiếu thì comment ở ticket contract rồi làm phần khác trong lúc chờ. Đừng tự thêm một trường ngoài contract để "chiều" bên kia: phía thứ ba dùng cùng contract sẽ vỡ mà không ai biết.

Ticket side xong khi verify phía mình xanh trên ví dụ của contract và output đã dán vào ticket. Lúc này phần của bạn mới xanh với stand-in, chưa ráp, nên đừng báo cả feature là xong.

## 7. Chủ contract và việc ký

Bên làm ra là chủ contract. Chủ soạn file contract và schema, làm stand-in (hoặc sinh từ contract), viết verify phía mình, rồi mời bên dùng ký và ghi hạn ký trong README của contract.

Bên dùng ký bằng cách góp ít nhất 1 ví dụ sử dụng vào contract và có test phía mình xanh trên stand-in, trước hạn. Bấm "đồng ý" trên ticket không tính là ký. Quá hạn mà chưa ký thì chủ contract báo người duyệt, không tự coi là đã ký.

## 8. Đổi contract và ráp

Contract chỉ đổi qua một cửa là PR trên file contract. Trên nhánh đó, stand-in và verify của bên làm ra phải chạy xanh rồi mới merge. Mọi trao đổi để ở ticket contract, comment gắn label `contract-change`.

| Loại | Ví dụ | Ai duyệt |
|---|---|---|
| Mở rộng | Thêm trường optional vào response, thêm thao tác mới, thêm loại event mới | Chủ contract, ghi vào lịch sử đổi |
| Phá vỡ | Bỏ hoặc đổi tên trường, đổi kiểu, đổi giá trị mặc định, thêm trường bắt buộc vào request, nới giới hạn độ dài, đổi nghĩa enum, đổi hành vi người dùng thấy được | Mọi bên ký lại. Tranh chấp thì người duyệt quyết |

Thay đổi phá vỡ đi ba nhịp: thêm cái mới cạnh cái cũ, bên dùng chuyển sang, rồi gỡ cái cũ. Việc gỡ là một ticket có người làm và có hạn, vì để cả cũ lẫn mới chạy song song mãi còn rối hơn lúc đầu. Merge xong, chủ contract comment `path@SHA` mới lên từng ticket side (kể cả ticket của agent), sinh lại stand-in và chạy lại verify hai phía.

Ráp theo từng chỗ nối:

1. Chỗ nối nào bên làm ra đã xanh verify thì ráp chỗ đó, không chờ đủ các bên.
2. Lần ráp đầu và các bước thêm mới: bên làm ra lên trước. Bước gỡ cái cũ: bên dùng ngừng dùng trước.
3. Chạy verify hai phía, một luồng đầu-cuối thành công, một luồng lỗi, smoke trên môi trường.
4. Lỗi nào lộ lúc ráp mà verify không bắt được thì ghi một dòng trên ticket ráp: `[escape] <chỗ nối> <loại> <dòng checklist còn thiếu>`. Các dòng này dùng để bổ sung bảng ở mục 4.

Ticket ráp xong khi các bước trên xanh, verify hai phía đã nằm trong bộ test chạy thường xuyên, change request đã đóng, và flag (nếu có) đã có hạn gỡ. Ticket ráp luôn do người làm.

## 10. Team đo gì

Mỗi feature ghi lại số lần đổi contract (tách mở rộng và phá vỡ), số dòng `[escape]`, công Phase 0 so với tổng, và lát có xong trong 1 tuần không. Các số này dùng để chỉnh cách làm, không dùng để chấm điểm ai.

| Thấy | Nghĩa là | Feature sau đổi gì |
|---|---|---|
| Phase 0 quá 20 đến 25% công feature | Hình dạng chỗ nối chưa rõ | Làm lát mỏng trước |
| Từ 2 lần đổi phá vỡ trong một feature | Contract chốt quá sớm hoặc quá thô | Làm lát mỏng trước |
| Có dòng `[escape]` | Bảng ở mục 4 thiếu một dòng | Thêm dòng đó vào bảng |
| 3 feature liên tiếp không đổi contract lần nào và tối đa 1 `[escape]` | Cách này đang thừa với cỡ feature đó | Nâng ngưỡng "quá nhỏ" ở mục 2 |

## 11. Dấu hiệu đang làm sai

| Thấy | Hậu quả | Sửa |
|---|---|---|
| Contract nằm trong tin nhắn, ảnh, đoạn văn | Không ai biết khi nào nó bị vi phạm | Viết thành file schema và ví dụ |
| Stand-in viết tay | Verify xanh, ráp đỏ | Phát lại ví dụ hoặc sinh từ contract |
| Chỉ bên dùng có verify | Bên làm ra trôi khỏi contract mà không ai biết | Verify bên làm ra trên cùng ví dụ |
| Chia ngang cả dự án (BE sprint 1, FE sprint 2) | Không demo được, cuối cùng ráp một lần tất cả | Cắt dọc trước |
| Hai người cùng sửa một migration hoặc file config | Va nhau lúc merge | Giao một chủ, hoặc biến thành chỗ nối có contract |
| Contract không có chủ | Change request không ai duyệt | Bên làm ra là chủ |
| Feature flag không có hạn gỡ | Nợ kỹ thuật dồn lại | Ghi người gỡ và hạn gỡ trong contract |
| Bỏ verify khỏi bộ test sau khi ráp | Feature sau phá contract cũ mà không ai biết | Giữ verify trong bộ test |

## Đọc thêm

- Martin Fowler, "Contract Test" và "Tolerant Reader"
- Danilo Sato, "Parallel Change" (thêm mới, chuyển, gỡ cũ)
- Google AIP-180, các thay đổi nhìn như mở rộng nhưng thật ra phá vỡ
- Mike Cohn, "Split by Value, Not by Technical Layer"; Humanizing Work, hướng dẫn cắt story
