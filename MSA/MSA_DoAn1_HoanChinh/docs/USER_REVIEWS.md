# Đánh giá do người dùng viết (v9) — kiến trúc và giới hạn

Từ v9, người dùng gửi link public cho nhóm vào viết đánh giá thì hệ thống lưu
bền và cập nhật ngay, thay vì đánh giá chỉ là dữ liệu tĩnh nạp sẵn từ nguồn
công khai như trước.

## Luồng dữ liệu

```
Thẻ sản phẩm / panel xem đánh giá
  -> nút "Viết đánh giá" (sao 1-5, nội dung, tên hiển thị tùy chọn)
  -> msa.user_reviews.UserReviewStore.add_review()  (kiểm tra + chống spam)
  -> SQLite runtime/user_reviews.sqlite3 (bảng user_reviews, trạng thái visible/hidden)
  -> mọi lượt đọc sau đó gộp đánh giá người dùng (mới nhất trước) với đánh giá
     catalog: danh sách xem đánh giá, so sánh 5 tiêu chí, hỏi đáp tổng hợp +
     trích dẫn, API /compare/reviews và /qa — không cache danh sách đánh giá,
     không cần khởi động lại, phiên khác thấy ngay.
```

Hỏi đáp: sản phẩm có đánh giá thật nguồn công khai dùng ChromaDB như cũ, cộng
thêm đánh giá người dùng đọc tươi từ SQLite mỗi câu hỏi
(`extra_reviews_provider`). Sản phẩm chưa có đánh giá thật nguồn công khai trả
lời trực tiếp trên đánh giá người dùng viết + đánh giá tham chiếu cùng loại
(`answer_from_reviews`), luôn nói rõ thành phần bằng chứng.

## Ba loại bằng chứng và nhãn trung thực

| Loại | `kind` | Nhãn hiển thị | Trọng số bằng chứng |
|---|---|---|---|
| Đánh giá thật nguồn công khai của chính sản phẩm | `own` | Đánh giá thật của chính sản phẩm | 1,0 |
| Đánh giá do người dùng hệ thống viết | `user` | Đánh giá do người dùng hệ thống viết (+ tên, thời gian) | 1,0 |
| Đánh giá tham chiếu cùng loại từ nguồn công khai | `reference_same_category` | Đánh giá tham chiếu cùng loại (không phải của chính sản phẩm) + nguồn/license | 0,35 |

Trọng số áp trong mọi trung bình điểm tiêu chí, tỷ lệ tích cực, trung bình sao
và co rút Bayesian (`msa.review_compare`): một đánh giá tham chiếu chỉ đáng
0,35 bằng chứng so với một đánh giá của chính sản phẩm.

## Độ tin cậy khi trộn bằng chứng

```
tin_cậy_riêng      = n_riêng / (n_riêng + 10)        # n_riêng = thật nguồn công khai + người dùng viết
tin_cậy_tham_chiếu = min(n_tham_chiếu / (n_tham_chiếu + 10), 0,35)
tin_cậy            = 1 - (1 - tin_cậy_riêng) * (1 - tin_cậy_tham_chiếu)
```

- Chỉ có tham chiếu: trần 0,35 như trước v9.
- Chỉ có bằng chứng riêng: `n/(n+10)` như trước v9.
- Sản phẩm tham chiếu có thêm 1 đánh giá người dùng thật viết: 0,35 → 0,409;
  thêm 5 đánh giá: → 0,567. Tin cậy tăng dần theo lượng bằng chứng riêng,
  không còn bị trần tham chiếu một cách máy móc, nhưng một đánh giá đơn lẻ
  cũng không làm sản phẩm ngang sản phẩm có nhiều đánh giá thật.

## Chống spam cho link public và quản trị

- Sao nguyên 1–5; nội dung 10–1000 ký tự; lọc rỗng, lặp ký tự bất thường,
  quá 1 đường link; trùng nguyên văn trên cùng sản phẩm bị chặn.
- Giới hạn tần suất theo phiên: tối đa 5 đánh giá trong 10 phút.
- Thẻ HTML bị gỡ khi lưu; giao diện thoát ký tự markdown khi hiển thị, nên
  không chèn được mã hiển thị qua đánh giá.
- Ẩn đánh giá xấu: đặt biến môi trường `MSA_REVIEW_ADMIN_CODE` thì sidebar có
  mục "Quản trị đánh giá người dùng" (nhập mã mới thấy danh sách và nút ẩn/hiện);
  hoặc dòng lệnh `python scripts/moderate_user_reviews.py list|hide|show`.
  Ẩn là ẩn khỏi danh sách, so sánh và hỏi đáp ngay, không xóa cứng để còn
  đối chiếu. Đây là quản trị đơn giản cho demo/đồ án, chưa phải hệ thống tài
  khoản và kiểm duyệt đầy đủ.

## Giới hạn lưu trữ — phải nói rõ

- Chạy demo trên máy/VM (link tạm hay localhost): đánh giá nằm trong
  `runtime/user_reviews.sqlite3` trên máy chạy demo (đổi bằng
  `MSA_USER_REVIEWS_DB`), khởi động lại hệ thống không mất. File này đã được
  loại khỏi gói đẩy code (`.gitignore`) vì là dữ liệu người dùng viết, không
  phải code.
- Đưa lên Streamlit Community Cloud: ổ đĩa của app là tạm thời, app khởi động
  lại hoặc triển khai lại có thể mất đánh giá đã viết. Muốn bền lâu dài trên
  cloud cần kho ngoài (ví dụ một cơ sở dữ liệu hosted có gói miễn phí, hoặc
  ghi định kỳ ra kho lưu trữ của nhóm) và thay lớp `UserReviewStore` bằng
  adapter tương ứng — giao diện và core không phải đổi. Hệ thống không tự đăng
  ký dịch vụ ngoài; việc chọn kho và tạo tài khoản là quyết định của nhóm.
- Link public hiện tại vẫn là link tạm nếu dùng tunnel; muốn nhóm dùng lâu dài
  thì triển khai link cố định theo `DEPLOY.md` và tính trước giới hạn ổ đĩa
  tạm ở trên.
