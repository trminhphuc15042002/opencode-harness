# <ID> — <tên ticket>: báo cáo

<!-- Mẫu báo cáo sau khi ticket xong, viết cho anh Phúc đọc và chuyển tiếp được cho PO.
     Tối đa khoảng 1 trang. Không nhắc tên agent hay công cụ AI; chỉ ghi kết quả và bằng chứng.
     Viết xong chạy humanizer-vi rồi grammar-checker-vi; giữ nguyên số liệu, mã, đường dẫn. -->

## Tóm tắt
2-3 câu: làm gì, cho ai, trạng thái hiện tại (đã merge / chờ review / còn chặn).

## Đã làm theo từng AC
| AC | Kết quả | Bằng chứng |
|---|---|---|
| AC1: <nguyên văn rút gọn> | Đạt / Chưa đạt / Đổi theo quyết định của PO | `<lệnh>` → `<kết quả>`, ảnh so Figma, SHA |

## Luồng chạy
Một sơ đồ ngắn cho luồng người dùng hoặc dữ liệu đã thay đổi (GitLab/GitHub hiển thị được mermaid). Bỏ mục này khi ticket không đổi luồng.

```mermaid
flowchart LR
  A[Người dùng bấm Lưu] --> B[Kiểm dữ liệu] --> C[(Ghi DB)] --> D[Hiện thông báo]
```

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
