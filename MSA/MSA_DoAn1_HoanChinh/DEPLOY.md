# MSA — chạy luôn không cần link tunnel tạm

Hệ thống nay chạy **một tiến trình Streamlit duy nhất** (`app_streamlit.py`):
tìm ảnh DINOv2-S/FAISS, tìm chữ, hỏi đáp ChromaDB và so sánh đánh giá đều trong
cùng tiến trình, nạp lười + prewarm nền. Không cần API riêng, không cần Pinggy.

## Phương án khuyến nghị: Streamlit Community Cloud (0 đồng, link cố định)

Giới hạn đã tra 16/12/2026: miễn phí, RAM khoảng 690 MB–2,7 GB/app, tối đa
2 CPU, storage tới 50 GB, **ngủ sau 12 giờ không có khách** (khách bấm nút là
app thức dậy, lần đầu sau ngủ sẽ chậm hơn), 1 app private, còn lại public.
Cần tài khoản GitHub của chủ dự án để bấm triển khai — bước duy nhất cần người thật.

Các bước:
1. Đưa code + dữ liệu demo lên một repo GitHub (repo của nhóm hoặc repo demo riêng).
   Dữ liệu cần kèm theo (tổng khoảng 90 MB): `runtime/shared_data/catalog_fpi.parquet`,
   `runtime/shared_data/vimrhp_fashion_products.jsonl`,
   `runtime/shared_data/reference_reviews.jsonl`,
   `runtime/shared_data/fpi_images/` (64 MB), `runtime/shared_data/default_images/`,
   `04_Khoa/indexes/dinov2_s/` (14 MB).
   `.gitignore`/`.dockerignore` đã loại `runtime/raw/` (302 MB), `runtime/chroma/`,
   `runtime/cache/`, `runtime/dinov2-small/` khỏi gói đẩy code — đừng gỡ các dòng này.
   Cache catalog/TF-IDF tự dựng lần chạy đầu rồi đọc thẳng các lần sau.
   Model DINOv2-S tự tải từ Hugging Face lần đầu tìm ảnh (không đặt `MSA_DINOV2_PATH`).
   Lưu ý license: ảnh FPI chưa xác minh license, ViMRHP CC BY-NC-ND 4.0,
   Amazon Reviews 2023 chỉ dùng nghiên cứu — repo demo nên để private nếu có thể
   (Community Cloud cho 1 app private) và không dùng thương mại.
2. Vào share.streamlit.io, đăng nhập GitHub, **Create app** → chọn repo,
   main file `MSA/MSA_DoAn1_HoanChinh/app_streamlit.py`. File `requirements.txt`
   nằm cạnh file app nên Community Cloud tự nhận diện (bản sao của
   `requirements-deploy.txt`).
3. Secrets/env: đặt `MSA_CLOUD=1` để không prewarm model tìm ảnh (giữ RAM dưới trần,
   model chỉ nạp khi khách bấm tìm ảnh) và `MSA_LLM_MOCK=1`. Không đặt
   `GEMINI_API_KEY` trên app công khai khi chưa có đăng nhập/giới hạn tần suất —
   ai có link cũng đốt quota được.
4. Deploy. Link dạng `https://<ten-app>.streamlit.app` cố định, gửi nhóm dùng lâu dài.

## So sánh các phương án miễn phí (tra 16/12/2026)

| Phương án | Chi phí | RAM | Ngủ/cold start | Kết luận |
|---|---|---|---|---|
| Streamlit Community Cloud | 0 đồng | tới 2,7 GB | ngủ sau 12 giờ vắng khách | **Khuyến nghị**: đủ RAM cho torch CPU + Chroma, link cố định |
| Hugging Face Spaces (Docker) | PRO 9 USD/tháng mới tạo được Docker Space | 16 GB (CPU Basic) | ngủ sau 48 giờ | Vượt ngân sách dưới 100.000 VND, không chọn |
| Render free | 0 đồng | 512 MB | ngủ sau 15 phút, thức ~1 phút | RAM không đủ cho torch + Chroma, không chọn |
| Máy cá nhân + localhost | 0 đồng | theo máy | không ngủ nếu máy bật | Tốt nhất khi trình bày tại chỗ, xem dưới |

`Dockerfile` kèm theo dùng được cho Render/HF/máy chủ riêng nếu sau này đổi ý.

## Chạy lâu dài trên máy Windows (trình bày tại chỗ, không tunnel)

1. Lần đầu duy nhất: `py -3.12 -m venv .venv` rồi
   `.venv\Scripts\python.exe -m pip install -r requirements-deploy.txt`
2. Sau đó chỉ nháy đúp **`CHAY_DEMO.bat`** — tự mở http://127.0.0.1:8501.
3. Muốn tự khởi động cùng Windows: nhấn Win+R, gõ `shell:startup`, tạo shortcut
   của `CHAY_DEMO.bat` trong thư mục mở ra. Bỏ shortcut là tắt tự khởi động.

## Đánh giá tham chiếu bổ sung (nguồn thật, có nhãn)

Sản phẩm chưa có đánh giá riêng được gắn 10 **đánh giá tham chiếu cùng loại**
từ nguồn công khai, luôn ghi nhãn nguồn trên giao diện, độ tin cậy bị trần 0,35:

- ViMRHP — đánh giá Shopee tiếng Việt, CC BY-NC-ND 4.0 (học thuật, phi thương mại).
- Amazon Reviews 2023 (McAuley Lab, UCSD) — phát hành cho nghiên cứu,
  maintainer không gán license; dùng đồ án/học thuật, ghi nguồn.

Dựng lại pool: `python scripts/build_reference_reviews.py`.
Khi bảo vệ phải nói rõ: đây là đánh giá của sản phẩm cùng nhóm hàng,
không phải của chính sản phẩm được gắn.

## Đánh giá người dùng viết (v9) và giới hạn ổ đĩa cloud

Người dùng viết đánh giá trực tiếp trong chatbot; đánh giá lưu SQLite
`runtime/user_reviews.sqlite3` trên máy chạy demo và cập nhật ngay vào so
sánh/hỏi đáp. Trên Streamlit Community Cloud ổ đĩa là tạm thời: app khởi động
lại/triển khai lại có thể mất đánh giá đã viết. Muốn bền lâu dài trên cloud cần
kho ngoài (cơ sở dữ liệu hosted gói miễn phí hoặc ghi định kỳ ra kho của nhóm)
và thay adapter `UserReviewStore` — xem `docs/USER_REVIEWS.md`. Đặt
`MSA_REVIEW_ADMIN_CODE` trong secrets nếu muốn có mục quản trị ẩn đánh giá xấu
trong sidebar; không đặt thì quản trị bằng
`python scripts/moderate_user_reviews.py list|hide|show` trên máy chạy demo.
