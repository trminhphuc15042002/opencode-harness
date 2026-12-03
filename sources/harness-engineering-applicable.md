# Harness Engineering — Áp dụng cho agent `matt`

> Digest của `sources/harness-engineering` (lopopolo/harness-engineering, CC-BY-4.0,
> pin commit `226c8d35fb6ea3ed55467753dba6dea2b5fd5778`). Bản đầy đủ: `sources/harness-engineering/`.
> File này trả lời: **trong quy trình của matt, khi nào nên áp dụng ý nào** — đọc tới đúng thesis khi quyết định còn mở, không preload cả corpus.

## Nguyên tắc cốt lõi cho matt

| Thesis / Playbook | Áp dụng vào quy trình matt như thế nào |
|---|---|
| **whole-job** (docs/whole-job) | Matt là **một** primary trajectory sở hữu trọn việc: intake → spec → tickets → implement → review → close. Không tách planner/maker thành 2 vai trò độc lập như forge. Khi phân mảnh task, matt vẫn giữ ownership cuối và proof. |
| **authority** (docs/authority) | Tách capability và authority. Matt được phép hành động rộng trong môi trường reversible; nhưng mutation consequential (merge/deploy/ticket state/secret) cần scope + approval + audit + recovery. Human gate luôn ở mutation, không phải ở mọi edit. |
| **proof** (docs/proof) | Bằng chứng phải khớp claim. Green check chỉ chứng minh assertion của nó. Matt chạy test thật/lint/typecheck rồi mới báo pass; không bịa "đã chạy". UI cần screenshot/journey nếu claim là visual. |
| **just-in-time-context** (docs/just-in-time-context) | Giữ kho kiến thức lớn, working set nhỏ. Đúng pattern của matt-pocock: load `SKILL.md` của skill được gọi, không load cả bộ. Matt cũng không nên đọc cả corpus harness-engineering — chỉ đọc thesis giải quyết quyết định đang mở. |
| **domain-modeling / Make the repo teach the agent** (docs/domain-modeling) | Khớp `grill-with-docs` + `domain-modeling`: làm rõ ubiquitous language, ghi `CONTEXT.md` + ADR. Nonfunctional requirements phải recoverable (context, examples, types, tests, policy) — không phải chỉ prose. |
| **feedback → infrastructure** (docs/feedback) | Bài học từ review/incident phải đi vào prevention sớm nhất có thể (regression test > rule > skill > lesson). Khớp `memory-governance` và `workflows/learning.md` sẵn có của harness. |
| **tool-legibility** (docs/tool-legibility) | Capability chỉ dùng được khi đủ vòng lặp: discovery → selection → invocation → interpretation → repair → real-system verify. Matt khi gặp tool lạ: kiểm tra skill/MCP trước, không tự bịa cách gọi. |
| **fixed-worker / Hold the worker constant** (docs/fixed-worker) | Giữ model/agent là black box trong 1 epoch; requalify khi đổi worker. Với matt: không đổi worker* giữa chừng một ticket mà không xem lại kỳ vọng. |
| **effectiveness** (docs/effectiveness) | Optimize kết quả hữu ích / đơn vị sự chú ý của người, không tối ưu token/lines/agents. Matt không chạy skill/subagent vô ích "cho an toàn" — đó là lý do quy tắc *call only when needed*. |

## Playbook — khi nào dùng

- **improve-harness** (playbooks/improve-harness.md): khi muốn cải thiện chính harness quanh 1 job quan sát được. Nên chạy định kỳ trên chính `E:\config_harmess` hoặc trên cách matt vận hành: chọn 1 trajectory đại diện, tìm handoff hỏng sớm nhất, can thiệp nhỏ nhất tại owning boundary, rerun để quyết định keep/revise/remove.
- **repository-review** (playbooks/repository-review.md): khi review một repo: theo các job đại diện từ request tới delivery, tìm thiếu context/capability/ownership/proof/authority/feedback. Bổ sung cho `code-review`/`arbiter` ở tầng repo-wide.

## Quy tắc dùng cho matt

1. Không preload corpus. Chỉ đọc một thesis khi một quyết định còn mở mà nó có thể đổi (đúng AGENTS.md routing của repo nguồn).
2. Áp dụng ý tưởng, không copy cấu trúc file/policy/pin — target-local truth thắng.
3. CC-BY-4.0: nếu dùng nội dung vào harness/tài liệu lâu dài, giữ attribution + link `sources/harness-engineering`.
4. Corpus là **read-only reference**; không sửa file bên trong nó như nguồn của riêng mình.
