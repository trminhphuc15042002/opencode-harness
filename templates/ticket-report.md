# <ID> — <tên ticket>: báo cáo

<!-- Mẫu báo cáo sau khi ticket xong, viết cho anh Phúc đọc và chuyển tiếp được cho PO.
     Tối đa khoảng 1 trang. Không nhắc tên agent hay công cụ AI; chỉ ghi kết quả và bằng chứng.
     Viết xong chạy humanizer-vi rồi grammar-checker-vi; giữ nguyên số liệu, mã, đường dẫn.
     Mục "Thiết kế hệ thống" chỉ viết khi ticket đổi cấu trúc: dịch vụ mới/đổi, hợp đồng API, schema/migration,
     hàng đợi/sự kiện, tích hợp, luồng xác thực, hoặc luồng dữ liệu chéo module. Sơ đồ vẽ bằng diagram-design,
     inline SVG, không dùng Mermaid. Mục kiểm tra không có bằng chứng thì ghi `rủi ro — chưa có bằng chứng` và đưa sang
     "Rủi ro còn lại và cần anh làm gì"; không tự suy ra kết quả. -->

## Tóm tắt
2-3 câu: làm gì, cho ai, trạng thái hiện tại (đã merge / chờ review / còn chặn).

## Đã làm theo từng AC
| AC | Kết quả | Bằng chứng |
|---|---|---|
| AC1: <nguyên văn rút gọn> | Đạt / Chưa đạt / Đổi theo quyết định của PO | `<lệnh>` → `<kết quả>`, ảnh so Figma, SHA |

## Luồng chạy
Sơ đồ ngắn cho luồng người dùng hoặc dữ liệu đã thay đổi: [report-flow.svg](report-flow.svg). Bỏ mục này khi ticket không đổi luồng.

## Thiết kế hệ thống
Ticket có đổi cấu trúc mới điền mục này. Đổi cấu trúc là một trong: dịch vụ mới hoặc đổi, hợp đồng API, schema/migration, hàng đợi/sự kiện, tích hợp, luồng xác thực, luồng dữ liệu chéo module. Ticket không đổi thì tiêu đề `## Thiết kế hệ thống` vẫn giữ và nội dung chỉ là đúng một dòng: `Không đổi thiết kế hệ thống`.

### Sơ đồ sau thay đổi
Một sơ đồ duy nhất: [report-design.svg](report-design.svg). Phần mới, phần đổi và phần giữ nguyên được đánh dấu khác nhau, kèm chú giải.

### Design checks
Mỗi mục một dòng: `ok` / `không áp dụng` / `rủi ro`, kèm bằng chứng hoặc lý do. Mục `rủi ro` nêu luôn đề xuất ticket theo sau. Chỉ có ba trạng thái. Mục chưa có bằng chứng ghi `rủi ro — chưa có bằng chứng` và đưa vào mục "Rủi ro còn lại và cần anh làm gì". Mỗi dòng đúng một trạng thái: một dòng gộp nhiều ý thì lấy trạng thái xấu nhất (`rủi ro` > `ok` > `không áp dụng`) và nêu phần còn thiếu.
<!-- Ánh xạ sang tám câu Design checks của brief: Data = Q2 + Q5 + phần rollback của Q8, Failure = Q6, Scale = Q1 + Q4, Security & permissions = Q7, Compatibility = Q3, Observability = Q8. -->
- **Data:** <ok / không áp dụng / rủi ro> — chủ sở hữu dữ liệu, migration và cách rollback.
- **Failure:** <ok / không áp dụng / rủi ro> — timeout, retry, chuyện gì xảy ra khi phụ thuộc ngoài ngừng chạy.
- **Scale:** <ok / không áp dụng / rủi ro> — tải dự kiến, truy vấn hoặc index quan trọng.
- **Security & permissions:** <ok / không áp dụng / rủi ro> — ai gọi được, dữ liệu nào được kiểm tra.
- **Compatibility:** <ok / không áp dụng / rủi ro> — client và dữ liệu cũ, đánh phiên bản API.
- **Observability:** <ok / không áp dụng / rủi ro> — log hoặc metric nào cho biết chạy đúng.

### Trade-off
Chỉ lấy từ brief đã đóng băng hoặc từ mục `## Trade-offs` của kế hoạch đã được duyệt khi lệnh viết báo cáo kèm kế hoạch đó. Cả hai đều không có thì ghi `Chưa có bằng chứng` ở đây thay cho bảng, và đưa vào mục "Rủi ro còn lại và cần anh làm gì".

Quyết định đã chọn: <1 câu>.

| Lựa chọn | Được | Mất |
|---|---|---|
| <Đã chọn> | <lợi ích> | <cái giá> |
| <Phương án bị loại 1> | <lợi ích> | <vì sao loại> |

Sẽ xem lại khi: <điều kiện cụ thể, ví dụ ngưỡng tải hoặc thay đổi yêu cầu>.

## Thay đổi chính
3-6 dòng: file hoặc khu vực nào đổi, vì sao. Không liệt kê từng dòng code.

## Đề xuất ngoài phạm vi
Mỗi ý một thẻ. Không có thì ghi "Không có".

> **<Đề xuất, 1 câu>**
> - **Vì sao:** căn cứ cụ thể (best practice nào, nguồn, chỗ trong code: `path:line`).
> - **Nếu làm:** lợi ích; ghi số chỉ khi đã đo hoặc tính được, kèm cách tính.
> - **Nếu không làm:** rủi ro và khả năng xảy ra.
> - **Chi phí:** ước tính giờ hoặc độ phức tạp (nhỏ / vừa / lớn).
> - **Độ tin cậy:** cao / vừa / thấp, kèm lý do. Không có số đo thì không ghi %.

## Rủi ro còn lại và cần anh làm gì
- Rủi ro chưa xử lý (nếu có).
- Việc chỉ anh làm được: duyệt, merge, hỏi PO... "Không có" khi không cần gì.
