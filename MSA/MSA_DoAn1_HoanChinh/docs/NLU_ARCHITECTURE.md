# Kiến trúc lớp hiểu ngôn ngữ (NLU) của chatbot MSA — v7

Tài liệu này mô tả lớp hiểu ngôn ngữ đứng trước 4 công cụ của hệ thống
(tìm bằng ảnh, tìm bằng chữ, hỏi đáp đánh giá, so sánh đánh giá), để đưa
vào báo cáo đồ án. Mã nguồn: `src/msa/nlu.py` (phân tích),
`src/msa/chatbot.py` (điều phối), `src/msa/api/text_search.py` (làm sạch
truy vấn + thang nới lỏng + điểm giống catalog).

## 1. Vấn đề

Khách thật không gõ từ khoá gọn như "áo thun trắng nữ". Họ gõ vòng vo,
lịch sự, thiếu chủ ngữ, không dấu, sai chính tả nhẹ, tiếp nối ngữ cảnh:

- "tôi muốn chọn mẫu áo trắng có cổ" (ca lỗi thật phát hiện 16/12/2026)
- "có mẫu váy hoa nào không", "shop ơi còn màu đen không ạ"
- "cái thứ 2 có bền không?", "lấy cái rẻ hơn đi"

Bản trước xử lý câu đầu tiên bằng cách đưa nguyên câu vào tìm kiếm TF-IDF:
từ ý định ("tôi/muốn/chọn/mẫu") và thuộc tính kiểu dáng ("có cổ") bị tính
như từ khoá sản phẩm hiếm/lạ trong độ phủ IDF, kéo điểm phủ tối đa xuống
0,39 dưới ngưỡng liên quan 0,45 nên hệ thống báo "chưa tìm thấy" dù catalog
có nhiều áo trắng và 227 sản phẩm đạt điểm tương tự. Vá từng câu bằng luật
rời rạc không bền: cần một lớp hiểu ngôn ngữ có cấu trúc.

## 2. Sơ đồ luồng

```
Câu khách gõ (+ ảnh đính kèm, + ngữ cảnh phiên)
        │
        ▼
[1] Chuẩn hoá tiếng Việt: bỏ dấu, teencode (ko→không, mik→mình, sp→sản phẩm)
        │
        ▼
[2] Sửa chính tả nhẹ theo từ điển neo thời trang
    (giayy→giày, aoo→áo, sneker→sneaker; chỉ sửa khi rất chắc chắn)
        │
        ▼
[3] Trích xuất khe thông tin (slots)
    loại SP · kiểu con/chất liệu · thuộc tính quan trọng (độ dài tay/
    kiểu cổ/mũ/độ dài) · màu · giới tính · kiểu dáng · nhu cầu · giá · ngữ cảnh
        │
        ▼
[4] Chấm điểm ý định nhiều tín hiệu (search/visual/qa/compare/
    chitchat/ood/clarify):
      · mẫu câu (hỏi đánh giá / so sánh nhất / tìm-mua / ngoài phạm vi…)
      · khe thông tin hiện diện (có loại+màu → nghiêng tìm kiếm…)
      · ngữ cảnh hội thoại (chỉ định "cái thứ 2" + đã có kết quả → hỏi đáp)
      · độ giống ngữ nghĩa truy vấn–catalog (TF-IDF, TextSearcher.relevance)
      · điểm của Router luật cũ (một tín hiệu, không quyết định một mình)
        │
        ▼
[5] Quyết định:
      · ý định điểm cao nhất thắng nếu đủ căn cứ
      · thiếu thông tin → suy mặc định hợp lý + NÓI RÕ "Mình hiểu bạn muốn…"
      · chỉ hỏi lại (clarify) khi thật sự không đủ căn cứ
      · ngoài phạm vi rõ ràng → từ chối lịch sự, kể cả đang xem sản phẩm
        │
        ▼
[6] Công cụ tương ứng chạy trên truy vấn lõi đã làm sạch
    (tách ý định/lịch sự khỏi truy vấn lõi; kiểu con và thuộc tính quan
     trọng chấm điểm mạnh/phạt rõ theo bằng chứng explicit/inferred của
     sản phẩm, không rơi khi nới lỏng dần điều kiện phụ)
```

## 3. Các thành phần

### 3.1 Chuẩn hoá và sửa chính tả nhẹ

`msa.textnorm.normalize`: chữ thường, bỏ dấu, mở rộng teencode/viết tắt.
Nhờ vậy "áo thun trắng nữ" và "ao thun trang nu" là một. Sửa chính tả chỉ
áp cho token lạ rất giống một từ neo thời trang (độ giống difflib ≥ 0,82,
cùng chữ đầu, từ ≥ 4 chữ) hoặc gõ lặp chữ (aoo→áo). Từ ngắn không sửa vì
rất dễ sai (thu→thun, nau→nam, giam→gia đều từng là lỗi thật khi thử).

### 3.2 Khe thông tin (slots)

| Khe | Ví dụ | Ghi chú |
|---|---|---|
| Loại sản phẩm | áo, giày, váy, mũ, túi… | từ neo xuất hiện sớm nhất |
| Màu | trắng, đen, navy… | "tìm" động từ không tính là màu tím |
| Giới tính | nam/nữ | |
| Kiểu dáng | có cổ, cổ tròn, tay dài, sơ mi, hoa… | catalog không có trường cấu trúc → từ khoá **mềm**, chỉ cộng điểm xếp hạng, không chặn kết quả |
| Nhu cầu | đi bộ nhiều, êm chân, bền, đám cưới… | dùng cho so sánh theo nhu cầu |
| Điều kiện giá | dưới 500k | catalog chưa có giá → bỏ điều kiện kèm ghi chú, không bịa giá |
| Chỉ định ngữ cảnh | cái đầu tiên, cái thứ 2, nó, 3 cái đầu | nối với kết quả lượt trước |

### 3.3 Chấm điểm ý định

Mỗi ý định nhận điểm cộng dồn từ các tín hiệu độc lập (bảng trọng số trong
`msa/nlu.py`). Ví dụ câu gốc "tôi muốn chọn mẫu áo trắng có cổ":
mẫu tìm/mua +1,8; khe loại áo +1,6; khe màu trắng +0,7; khe kiểu dáng
có cổ +0,5; giống catalog cao +1,2 → search thắng rõ, hệ thống trả áo polo
trắng và nói rõ "Mình hiểu bạn muốn tìm áo trắng có cổ."

Điểm quan trọng về thiết kế: **luật từ khoá chỉ là một tín hiệu**. Một mẫu
câu đơn lẻ không quyết định được kết quả nếu khe/ngữ cảnh/ngữ nghĩa nói
khác; ngược lại câu không khớp mẫu nào vẫn hiểu được nhờ khe + ngữ nghĩa
catalog. Đây là khác biệt với vá từng câu bằng danh sách đen.

### 3.4 Thang nới lỏng khi tìm kiếm chưa đạt ngưỡng

Trong `TextSearcher.search_with_notes`: (1) truy vấn lõi đã tách ý định;
(2) chưa đạt → hạ ngưỡng phủ; (3) vẫn chưa → chỉ giữ từ neo nhận diện được
(loại/màu/chất liệu), bỏ thuộc tính lạ catalog không có dữ liệu, kèm ghi
chú rõ. Thang chỉ chạy khi câu có từ neo sản phẩm: câu rác "xyzabc không
tồn tại" không neo nên vẫn bị loại như trước.

## 4. Kiểm thử

Bộ câu `data/nlu_eval_cases.jsonl`: **132 câu** khách đa dạng — vòng vo,
lịch sự, thiếu chủ ngữ, không dấu, teencode, sai chính tả nhẹ, tiếp nối
ngữ cảnh, mơ hồ, ngoài phạm vi, chào hỏi, nhắc ảnh. Chạy
`python scripts/eval_nlu.py`:

- Định tuyến ý định: **131/132 = 99,2%** (search 44/45, còn lại 100%;
  câu sai duy nhất "trời lạnh mặc gì ấm?" mong search, hệ thống chọn
  compare — cả hai đều hợp lý, ghi nhận thay vì vá).
- Trích xuất khe trên ca có nhãn: **17/17**.
- Test tích hợp toàn hệ thống: xem README (không hồi quy).

**Giới hạn phải nói thẳng khi bảo vệ:** bộ câu do nhóm tự xây trong quá
trình phát triển, chưa có người độc lập gán nhãn và chưa phải câu khách
thật thu thập ngoài đời; 99,2% là số đo hồi quy trên bộ tự xây, không phải
độ chính xác kỳ vọng trên khách chưa từng thấy. Hướng đúng là thu thập câu
hỏi thật (ẩn danh) và gán nhãn độc lập để có tập kiểm thử held-out.

## 5. Giới hạn hiện tại và hướng nâng cấp

- Gemini đang **mock**: toàn bộ hiểu ngôn ngữ chạy bằng điểm số + từ điển,
  không gọi LLM. Câu diễn đạt rất lạ, ẩn dụ, hoặc nhiều ý trong một câu
  ("áo này đẹp nhưng hơi đắt, có mẫu rẻ hơn không") có thể hiểu chưa trọn.
- Khi có LLM thật (Gemini), kiến trúc giữ nguyên: LLM đóng vai một tín hiệu
  chấm điểm/trích khe bổ sung (hoặc viết lại câu thành truy vấn lõi), còn
  khe, ngưỡng từ chối, thang nới lỏng và kiểm chứng bằng dữ liệu thật vẫn
  do core quyết định — LLM không được bịa sản phẩm/giá/đánh giá.
- Nâng cấp khác: embedding ngữ nghĩa thật cho tín hiệu giống catalog
  (hiện TF-IDF), học trọng số tín hiệu từ dữ liệu gán nhãn thay vì đặt tay,
  bộ nhớ ngữ cảnh dài hơn một sản phẩm đang nói tới.
