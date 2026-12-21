# Hiệu năng đồng thời MSA (v12) — tài liệu cho báo cáo đồ án

## Câu hỏi và số đo trước tối ưu (16/12/2026)

Hệ thống chạy một tiến trình Streamlit trên VM 4 CPU. Đo tải thật (mỗi
người làm đủ tìm chữ + hỏi đáp + so sánh + viết đánh giá trên kho tạm):
5 người mượt (chậm nhất ~0,56 giây), 10 người dùng tốt, 20 người bắt đầu
chậm rõ (trung vị 0,61–1,57 giây), 40 người chờ 3–5,5 giây, 80 người
chờ 5–11,7 giây, không lỗi. Tìm bằng ảnh nặng nhất. Nút thắt: CPU của
một tiến trình duy nhất, các phiên xếp hàng xử lý.

## Đã tối ưu gì (0 đồng, không đổi kiến trúc)

1. **Cache kết quả dùng chung giữa các phiên** (`src/msa/perf_cache.py`):
   tìm chữ, hỏi đáp, so sánh, tìm ảnh (theo băm ảnh + mô tả kèm) và độ
   giống ngữ nghĩa dùng chung một cache TTL 10 phút + LRU 512 mục.
   Khóa chuẩn hoá bỏ dấu nên gõ có dấu/không dấu dùng chung mục.
   **Single-flight**: nhiều người hỏi cùng câu cùng giây chỉ một luồng
   tính, còn lại chờ dùng chung kết quả (chống stampede).
   Khóa hỏi đáp/so sánh kèm **phiên bản kho đánh giá**: có đánh giá mới
   viết hoặc bị ẩn là phiên bản tăng, mục cache cũ tự hết hiệu lực —
   không bao giờ trả điểm cũ sau khi có đánh giá mới.
2. **Cắt việc lặp trong chấm điểm so sánh** (`review_compare.py`): mẫu
   regex biên dịch một lần, chuẩn hoá/cảm xúc cache theo nội dung đánh
   giá. Trước đây regex biên dịch lại mỗi từ khoá × mỗi đánh giá × mỗi
   lượt so sánh của mọi phiên.
3. **Giới hạn tìm ảnh đồng thời**: tối đa 2 lượt suy luận DINOv2 cùng
   lúc, lượt khác xếp hàng; chờ quá 25 giây báo đông rõ ràng thay vì
   treo trang. Làm nóng nền giữ nguyên. Đo: 20 người gửi ảnh cùng lúc,
   trung vị chờ giảm 6,3 → 3,8 giây, tổng thời gian tương đương, và các
   chức năng chữ không bị ảnh dồn CPU làm chậm theo.
4. **SQLite đánh giá ghi đồng thời** (`user_reviews.py`): WAL +
   synchronous=NORMAL + busy_timeout, giao dịch ghi nguyên tử ngắn
   (kiểm tra trùng/giới hạn + chèn + tăng phiên bản trong một giao dịch),
   trả thẳng bản ghi không đọc lại. Đo trước khi sửa giao dịch: 80 người
   viết cùng lúc có 5 lỗi "database is locked"; sau sửa 0 lỗi, 310 đánh
   giá tạm ghi thành công trong bài đo.
5. **Giảm tải vẽ lại**: dữ liệu dẫn xuất tính một lần dùng chung; thẻ
   sản phẩm dùng ảnh thu nhỏ 300 px sinh một lần, bản lớn 480 px chỉ tải
   khi bấm (trước đây cả hai bản cùng gửi xuống trình duyệt mỗi lượt vẽ
   lại lịch sử chat); nén websocket; giới hạn ảnh tải lên 5 MB.

## Số đo sau tối ưu (cùng phương pháp, kho tạm)

Mỗi người: tìm chữ + hỏi đáp + so sánh + viết đánh giá, bấm cùng giây.
Hai kịch bản: **cùng câu** (mọi người hỏi câu mẫu giống nhau — tình
huống lớp học/demo) và **khác câu** (20 câu luân phiên — cache ít trúng).

| Người | Trước (trung vị–chậm nhất) | Sau, cùng câu | Sau, khác câu |
|---|---|---|---|
| 5 | mượt, chậm nhất 0,56s | tìm 56ms, so sánh 97ms, viết 22ms (hỏi đáp lần đầu lạnh 2,9s) | tìm 525ms, hỏi 141ms, so sánh 79ms |
| 10 | 0,26–1,6s | tìm ~0ms, hỏi 222ms, so sánh 198ms | tìm 238ms, hỏi 392ms, so sánh 274ms |
| 20 | 0,61–2,3s | tìm ~0ms, hỏi 481ms, so sánh 401ms, viết 150ms | tìm 304ms, hỏi 886ms, so sánh 465ms |
| 40 | 3–5,5s | hỏi 999ms, so sánh 912ms, viết 470ms | hỏi 894ms, so sánh 803ms |
| 80 | 5–11,7s | hỏi 1,3s, so sánh 1,2s, viết 366ms, 0 lỗi | hỏi 1,3s, so sánh 968ms, 0 lỗi |

Tổng thời gian cả đợt 80 người: 3,0 giây (cùng câu) / 3,1 giây (khác
câu). Tỉ lệ trúng cache trong bài đo 43,9% (bài đo cố tình viết đánh giá
mỗi lượt làm phiên bản đổi liên tục; dùng thật viết ít hơn nhiều nên
trúng cao hơn). Tái lập: `scripts/load_test_concurrency.py`.

Kết luận thực tế: nhóm 5 người thoải mái; lớp 20–30 người thao tác lệch
nhau vài giây vẫn mượt; 80 người bấm cùng một giây chờ khoảng 1–3 giây
thay vì 5–12 giây. Trước khi gửi link, mở trang một lần chờ làm nóng
xong để người đầu tiên không chờ nạp model.

## Xếp hạng lại tìm ảnh theo thuộc tính (cùng đợt v12)

Lỗi thật: ảnh áo henley dài tay xanh rêu trả polo ngắn tay. DINOv2-S so
embedding toàn cục giống dáng người/nền/màu hơn thuộc tính; catalog có
0 áo henley, 0 tiêu đề "long sleeve". Nay lấy pool 60 ứng viên rồi xếp
hạng lại (`src/msa/visual_rerank.py`) bằng tín hiệu kiểm chứng được:
chữ kèm ảnh, độ dài tay suy từ tỉ lệ da vùng tay (đo trên 240 ảnh
catalog: dài tay trung vị 0,038, ngắn tay 0,160; ngưỡng bảo thủ, vùng
giữa không kết luận), màu chủ đạo vùng thân, bằng chứng thuộc tính ứng
viên explicit/inferred. Kiểm chứng mô phỏng ca henley bằng áo len xanh
lá dài tay: trước xếp hạng, vị trí 2–5 là polo/thun ngắn tay; sau xếp
hạng, vị trí 2–5 là áo len dài tay, kèm ghi chú catalog không có henley.
Giới hạn: chưa có model nhận diện thuộc tính (cổ henley, chất liệu) nên
không khẳng định nhận ra henley; muốn chắc cần gán nhãn thuộc tính cho
catalog hoặc model thuộc tính riêng.

## Phương án nhiều tiến trình — vì sao chưa triển khai

Chạy nhiều tiến trình Streamlit song song cần: (1) bộ cân bằng tải chia
phiên dính (sticky session) vì lịch sử chat nằm trong phiên; (2) kho
đánh giá chung — SQLite WAL chịu được nhiều tiến trình đọc/ghi ngắn
nhưng khóa ghi vẫn tuần tự; (3) cache mỗi tiến trình một bản, phiên bản
đánh giá vẫn vô hiệu đúng nhờ khóa kèm phiên bản đọc từ SQLite;
(4) mỗi tiến trình nạp riêng catalog/model (~850 MB RAM) — VM hiện tại
không đủ RAM cho nhiều bản sao đầy đủ; (5) tunnel demo trỏ một cổng.
Rủi ro hồi quy trước bảo vệ lớn hơn lợi ích ở quy mô nhóm/lớp, nên chưa
làm. Hướng đi khi cần thật: tách core thành API không trạng thái (đã có
sẵn đường API), chạy nhiều worker sau reverse proxy, kho đánh giá
PostgreSQL, cache dùng chung Redis — ghi nhận là hướng phát triển.
