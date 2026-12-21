# Đồ án 1 – AI Agent trợ lý mua sắm thời trang (MSA) · bản giao nộp đã kiểm định

**Đề tài.** Trợ lý mua sắm thời trang 4 nhóm (giày dép, quần áo, mũ, phụ kiện) gồm 5 luồng: (1) tìm sản phẩm bằng ảnh (embedding ảnh + FAISS), (2) hỏi đáp về sản phẩm bằng tiếng Việt (RAG + LLM, có trích nguồn và từ chối khi thiếu thông tin), (3) tìm kiếm bằng văn bản có bộ lọc, (4) so sánh 2–3 sản phẩm, (5) trò chuyện/câu ngoài phạm vi chuyển sang Gemini API (có cache, có nhãn nguồn trả lời).
**Nhóm:** Trung (nhóm trưởng), Tuấn Đạt, Chiến, Khoa (ML), Hoàng (Python). **Kế hoạch:** 05/11 – 25/11/2026 (21 ngày, 51 user story, 199 point).
**Trạng thái bản này (05/11/2026):** phần nghiên cứu của Tuần 1–2 và một phần Tuần 3 đã làm trước bằng dữ liệu thật; các bước cần người thật (duyệt nhãn, chụp ảnh ngoài đời, họp chốt) **chưa làm**. Phần việc của từng thành viên do tác nhân AI đóng vai thực hiện, sau đó qua 2 vòng rà soát (Tác nhân 2) và kiểm định (Tác nhân 3).

> Đọc theo thứ tự: **`BAO_CAO_TONG_HOP.md`** (báo cáo chi tiết từng thành viên, bản Word: `BAO_CAO_TONG_HOP.docx`) → `00_Chung/QUYET_DINH_CAN_CHOT.md` (việc nhóm phải chốt) → `KIEM_DINH_TAC_NHAN_3.md` (nhật ký kiểm định).

## 1. Cấu trúc folder

```
MSA_DoAn1_HoanChinh/
├── README.md                    # file này
├── BAO_CAO_TONG_HOP.md / .docx  # báo cáo tổng hợp – những gì từng thành viên đã làm
├── KIEM_DINH_TAC_NHAN_3.md      # nhật ký kiểm định cuối (lỗi phát hiện, sửa, kết quả test)
├── TONG_HOP_TAC_NHAN_1.md       # ảnh chụp lúc Tác nhân 1 gom kết quả (lịch sử)
├── CHANGELOG_TAC_NHAN_2.md      # các chỉnh sửa của Tác nhân 2 (lịch sử)
├── src/msa/                     # package chung chạy hệ thống (ghép code 5 thành viên theo dòng "# repo:")
├── tests/integration/           # test tích hợp 5 luồng (Gemini mock) – chạy: python -m pytest -q ở thư mục này
├── 00_Chung/                    # dùng chung
│   ├── 00_THIET_KE_CHUNG.md     # schema, định dạng response, quy tắc Gemini, quy tắc số liệu
│   ├── QUYET_DINH_CAN_CHOT.md   # 6 quyết định A–F + mâu thuẫn G1–G7 chờ nhóm ký
│   ├── THUAT_NGU.md             # định nghĩa độ đo + nhãn loại số liệu, có ví dụ bằng số của đồ án
│   ├── kiem_dinh/               # check_numbers.py + doi_chieu_so_lieu.md (đối chiếu số tự động)
│   ├── giao_viec/, trich_ke_hoach/   # phần việc từng người trích từ kế hoạch
│   ├── prep_shared_data.py, stats.json   # chuẩn bị dữ liệu dùng chung (shared_data v1)
├── 01_Trung/    # nhóm trưởng: charter, schema, taxonomy, độ đo & ngưỡng, Bảng F, kiến trúc, router + nhánh Gemini
├── 02_TuanDat/  # phương pháp thu thập, làm sạch, bảng nguồn, benchmark LLM, UI Gradio, test plan
├── 03_Chien/    # dữ liệu tiếng Việt, eval_qa/eval_router, độ đo QA/Agent, RAG, prompt Gemini fallback
├── 04_Khoa/     # EDA, eval_visual, benchmark 5 model ảnh, index FAISS, baseline e2e, cải tiến visual
└── 05_Hoang/    # repo skeleton, tải dữ liệu public, metrics.py, API FastAPI, LLM gateway
```
Từ 12/11/2026 code chạy hệ thống nằm ở `src/msa/` (một bản duy nhất; Gemini chỉ qua `msa.llm_gateway.LLMGateway`). Tài nguyên (prompt, schema, eval, index, kết quả) vẫn ở folder thành viên, đường dẫn tập trung trong `src/msa/paths.py`. Client Gemini cũ của Trung/Đạt/Chiến (`msa_trung`, `msa_td`, `msa_chien` trong `src/` của từng người) chỉ còn dùng cho các script đo đã sinh số liệu báo cáo.
Mỗi folder thành viên có `README.md` (mục 0: bảng đối chiếu US → đầu ra → kết quả), `docs/` (tài liệu theo US), `src/` hoặc `scripts/`, `tests/`, `results/` (số đo thật dạng JSON/CSV/MD).

## 2. Cài đặt và chạy

Môi trường đã dùng: Python 3.13, 2 CPU, 7 GB RAM, không GPU. Danh sách thư viện có ghim phiên bản: `05_Hoang/repo_skeleton/requirements.txt` (kiểm môi trường: `python 05_Hoang/repo_skeleton/scripts/check_env.py`).

**Kiểm thử (không cần mạng, không gọi Gemini):**
```bash
for d in 01_Trung 02_TuanDat 03_Chien 04_Khoa 05_Hoang; do (cd $d && python -m pytest -q); done
python -m pytest -q                             # test tích hợp 5 luồng của src/msa (tests/integration)
python 00_Chung/kiem_dinh/check_numbers.py      # đối chiếu số trong tài liệu với file kết quả
```
Kết quả lần kiểm định cuối (05/11/2026): Trung **53 passed, 1 skipped**; Tuấn Đạt **21 passed, 3 skipped**; Chiến **51 passed**; Khoa **30 passed**; Hoàng **78 passed** (test gọi Gemini thật gắn nhãn `live`, bỏ qua mặc định; các test *skipped* cần file nặng không đóng gói – xem mục 3).

**Demo giao diện (chế độ API giả lập):** `cd 02_TuanDat && MSA_UI_MOCK=1 python app/app.py` → http://localhost:7860.
**API thật:** `uvicorn msa.api.main:app --app-dir src --port 8000` (chạy ở thư mục này; cần dữ liệu và index sinh ở mục 3). /search/image dùng VisualSearcher của Khoa trên index DINOv2-S (`04_Khoa/indexes/dinov2_s`, đề xuất mục E), τ_v đọc từ `04_Khoa/results/tau_v_analysis.json` (mục C); /qa dùng RAGPipeline của Chiến; /chat dùng Router + Agent của Trung; mọi lời gọi Gemini qua LLMGateway của Hoàng. Trạng thái các backend: `GET /health`.
**Gemini:** key **không** có trong folder (`grep -rn "AQ\.Ab8" .` rỗng). Đặt `GEMINI_API_KEY` hoặc trỏ `MSA_ENV_FILE` / `MSA_GEMINI_KEY_FILE` tới file `.env` riêng ngoài repo (mẫu: `05_Hoang/repo_skeleton/.env.example`). Free tier đo được: 5 request/phút, 20 request/ngày/model.

**Biến môi trường đường dẫn** (thay cho đường dẫn tuyệt đối trong code; mặc định là đường dẫn của máy đã chạy):

| Biến | Ý nghĩa | Mặc định |
|---|---|---|
| `MSA_SHARED_DATA` | thư mục dữ liệu dùng chung (`catalog_fpi.parquet`, `fpi_images/`, `vimrhp_fashion_products.jsonl`) | `runtime/shared_data` (trong thư mục dự án) |
| `MSA_RAW_DIR` | dữ liệu thô tải về (`fpi/data/*.parquet`, `vimrhp/Annotation/Fashion-*.json`) | `/home/claude/realdata` |
| `MSA_CHIEN_EVAL_ROUTER` | eval_router dùng cho `01_Trung/scripts/eval_router.py` | `../03_Chien/eval/eval_router.jsonl` |
| `MSA_IMAGE_ROOT` | gốc ảnh cho UI của Đạt | như `MSA_SHARED_DATA` |
| `MSA_VISUAL_INDEX` | index ảnh cho /search/image (`MSA_VISUAL_BACKEND=clip` để dùng CLIP B/32 cũ) | `04_Khoa/indexes/dinov2_s` |
| `MSA_QA_BACKEND`, `MSA_RAG_DENSE` | `rag` (RAG của Chiến) hoặc `stub`; `0` = chỉ BM25, không tải e5 | `rag`, `1` |
| `MSA_CATALOG`, `MSA_IMAGES_ROOT` | catalog + gốc ảnh cho API | Data v1 của Hoàng nếu đã build, không thì `shared_data` |
| `MSA_RUNTIME_DIR` | log request + cache LLM khi chạy API (không commit) | `runtime/` |
| `GEMINI_API_KEY`, `MSA_ENV_FILE`, `MSA_GEMINI_KEY_FILE` | key Gemini (không commit) | – |

## 3. Dữ liệu đã dùng – nguồn, license, cách tái tạo file nặng

| Nguồn | Dùng cho | Quy mô thực tế | License / ràng buộc |
|---|---|---|---|
| Fashion Product Images (small) – mirror HF `ashraq/fashion-product-images-small` (gốc Kaggle `paramaggarwal/fashion-product-images-dataset`, dữ liệu Myntra) | catalog + ảnh cho visual search, tìm, so sánh | 44.072 dòng gốc → chọn 4.593 SP 4 nhóm → **4.385 SP sau làm sạch** (giày 1.400, quần áo 2.000, phụ kiện 700, **mũ 285**); ảnh 60×80 px; không có giá/size/mô tả | `[cần xác minh]` – chưa đọc được Data Card gốc; chỉ dùng học thuật, không phát hành lại ảnh |
| ViMRHP (HF `trucmtnguyen/ViMRHP`), mục Fashion | review tiếng Việt cho RAG, eval_qa | 509 SP / 11.009 review; bỏ 81 đồng hồ → 428 SP / 9.403 review → 9.317 review sau khử trùng; 361 SP thuộc 4 nhóm | **CC BY-NC-ND 4.0** – phi thương mại, không phát hành bản chỉnh sửa |
| Bộ đánh giá tự tạo | eval_visual (600 truy vấn + 60 OOD), eval_qa (280 câu), eval_router (78 + 45 + 49 câu), 60 kịch bản e2e | xem `BAO_CAO_TONG_HOP.md` §2 | sinh tự động bằng biến đổi ảnh / Gemini / tác nhân viết; **chưa có người duyệt** |
| Dự phòng chưa dùng | Amazon Reviews 2023, ABO (CC BY-NC 4.0), Clothing Dataset (CC0), DeepFashion | – | xem `02_TuanDat/docs/US_10_bang_nguon_va_tinh_chinh_thong.md` |

**File nặng không đóng gói** (tái tạo được, ~150 MB): ảnh, `.parquet`, cache embedding `.npy`, FAISS index, cache SQLite.
```bash
python 00_Chung/prep_shared_data.py                                   # shared_data v1 (cần MSA_RAW_DIR)
cd 01_Trung && PYTHONPATH=src python scripts/build_category_map.py     # data/catalog_fpi_taxonomy_v1.parquet
cd 02_TuanDat && python src/scripts/03_clean.py                         # results/catalog_clean.parquet (4.385 SP)
cd 03_Chien && HF_HUB_OFFLINE=1 PYTHONPATH=src python src/scripts/eval_rag.py retrieval   # cache e5 + số retrieval
cd 04_Khoa && python src/scripts/bench_image_embed.py --model dinov2_s  # cache embedding (≈ 13 phút/model trên 2 CPU)
cd 04_Khoa && python src/scripts/build_index.py --model fashionclip --out indexes/fashionclip --reuse-cache --tau-v 0.7039 --gate-tau 0.9
cd 05_Hoang && python src/scripts/01_download_public.py && python src/scripts/01b_download_clothing_hats.py && python src/scripts/02_merge_data_v1.py
```

## 4. Ba yêu cầu của thầy → file trả lời

| Yêu cầu | Nội dung | Trả lời tổng hợp | Chi tiết theo thành viên |
|---|---|---|---|
| **1. Thu thập dữ liệu** | Phương pháp nào, vì sao chọn/không chọn, kết quả (nguồn, tính chính thống, phân loại, đặc điểm) | `BAO_CAO_TONG_HOP.md` §8.1; `01_Trung/docs/US_27_bao_cao_tuan2_khung.md` (Yêu cầu 1) | `02_TuanDat/docs/US_04_phuong_phap_thu_thap.md`, `US_08_quy_trinh_lam_sach.md`, `US_10_bang_nguon_va_tinh_chinh_thong.md`; `04_Khoa/docs/US_09_eda/eda_report.md`; `05_Hoang/docs/US_06_US_48_du_lieu_public.md`; `03_Chien/docs/US_07_kiem_tra_robots_tos.md`; `01_Trung/docs/US_49_taxonomy.md` |
| **2. Độ đo** | Có những độ đo nào; chọn độ đo nào, vì sao | `BAO_CAO_TONG_HOP.md` §8.2; `00_Chung/THUAT_NGU.md` | `04_Khoa/docs/US_12_do_do_visual_search.md`; `03_Chien/docs/US_13_do_do_qa_rag.md`, `US_14_do_do_search_compare_agent.md`; `01_Trung/docs/US_18_chot_do_do_va_nguong.md`; `05_Hoang/docs/US_17_metrics.md` |
| **3. Khảo sát phiên bản** | So sánh các phiên bản/mô hình tương tự bằng số liệu | `BAO_CAO_TONG_HOP.md` §8.3 | `04_Khoa/docs/US_19_khao_sat_embedding_anh.md`, `US_22_benchmark_embedding.md`, `US_21_he_thong_va_bai_bao_tuong_tu.md`; `01_Trung/docs/US_25_bang_cham_diem_co_trong_so.md`; `03_Chien/docs/US_20_khao_sat_text_embedding_llm.md`; `05_Hoang/docs/US_23_benchmark_text_embedding.md`; `02_TuanDat/docs/US_24_benchmark_llm.md` |

## 5. Quy ước số liệu
Mỗi bảng ghi loại số liệu theo `00_Chung/THUAT_NGU.md`: **[Thật–thật]**, **[Thật–tổng hợp]** (truy vấn/câu hỏi do máy tạo), **[LLM chấm]** (không phải người chấm), **[Tác nhân kiểm]**, **[Chưa người duyệt]**, **CHƯA ĐO**. Dấu phẩy thập phân trong văn bản (0,846) = dấu chấm trong JSON/CSV (0.846). Mọi số trong `BAO_CAO_TONG_HOP.md` và các README đã được đối chiếu tự động với file kết quả (`00_Chung/kiem_dinh/doi_chieu_so_lieu.md`).

## 6. Hệ thống theo slide MSA + so sánh đánh giá (bổ sung 16/12/2026, bản clone)

Lớp theo slide Canva MSA trên nền `src/msa` hiện có (không viết lại phần đang chạy tốt):

- **Giao diện Streamlit** `app_streamlit.py`: một màn hình 4 tab — tìm bằng ảnh, tìm bằng chữ,
  hỏi đáp có căn cứ dẫn nguồn, so sánh đánh giá.
- **ChromaDB lưu vector đánh giá** `src/msa/rag/chroma_store.py`: mỗi đánh giá một document,
  embedding băm tất định cục bộ (offline, không tải model, không gửi dữ liệu ra ngoài);
  bật bằng `MSA_QA_BACKEND=chroma`. Thiếu chromadb/dữ liệu → báo rõ thiếu dữ liệu, không lỗi 500.
- **Module so sánh đánh giá** `src/msa/review_compare.py` + endpoint `POST /compare/reviews`:
  chấm 5 tiêu chí từ đánh giá thật (chất lượng, độ bền, thoải mái, đúng mô tả, đáng tiền),
  kèm số đánh giá, tỷ lệ tích cực, độ tin cậy theo lượng đánh giá và điểm co rút Bayesian
  (ít đánh giá không thắng ảo); xếp hạng **phù hợp nhất** theo nhu cầu văn bản và
  **tốt nhất tổng thể**; mọi điểm kèm trích dẫn đánh giá; chưa có đánh giá → nói rõ chưa đủ căn cứ.
- **Dữ liệu thật đã tái tạo trong VM** (16/12/2026): tải Fashion Product Images
  (HF `ashraq/fashion-product-images-small`, 271 MB) + ViMRHP Fashion annotations (~45 MB,
  không tải zip ảnh 7,2 GB), chạy `00_Chung/prep_shared_data.py` →
  `runtime/shared_data/`: catalog 4.593 SP + 4.593 ảnh, ViMRHP 509 SP/11.009 review.
  Catalog chạy hệ thống gộp FPI + ViMRHP (`src/msa/real_data.py`): **5.021 SP, 428 SP có
  9.317 đánh giá thật** (đã bỏ 81 đồng hồ, khử trùng). Lưu ý hai nguồn là hai tập SP khác nhau:
  FPI không có đánh giá/giá/size; đánh giá thật nằm ở SP ViMRHP.
  File nặng nằm trong `runtime/` (gitignore), không commit.
- **Demo mock** khi chưa có dữ liệu thật: `MSA_DEMO_MOCK=1` dùng catalog 8 SP tự soạn
  (`src/msa/demo_data.py`, nhãn `demo_mock` rõ ràng).

**Đợt tối ưu v5 (16/12/2026, sau rà soát toàn hệ thống):** hỏi đáp từ chối câu ngoài
phạm vi (thời tiết/cổ phiếu) cả đánh giá riêng lẫn tham chiếu; tiếng Việt không dấu
dùng được ở cả 4 tab; catalog chưa có giá/size thì giao diện ghi rõ, nhập điều kiện
giá được bỏ qua kèm ghi chú thay vì báo trống (không bịa giá); tìm ảnh áp ngưỡng
tau_v 0,5923 + chặn ảnh trắng/nhiễu, không bật cổng phân loại nhóm hàng (đo được
làm giảm top-1); mặc định hỏi đáp/so sánh là giày có đánh giá thật khớp nhu cầu mẫu;
so sánh chấm cảm xúc riêng từng tiêu chí + co rút theo số lần nhắc (hiển thị số lần
nhắc cạnh điểm); hỏi đáp tổng hợp nhiều đánh giá bằng luật khi Gemini mock, xếp hạng
TF-IDF từ + n-gram ký tự (A/B hit@5 88,2% so với hash embedding 82,3%); tìm chữ có
ngưỡng liên quan loại câu rác + đồng nghĩa thời trang + ưu tiên SP có đánh giá/ảnh;
cache catalog gộp và ma trận TF-IDF ra đĩa cho khởi động lạnh, `MSA_CLOUD=1` tắt
prewarm tìm ảnh giữ RAM; ô tìm theo tên trước danh sách chọn, ảnh dự phòng local cho
SP mặc định; `requirements.txt` cạnh file app + `.gitignore`/`.dockerignore` cho gói
cloud (xem `DEPLOY.md`); `scripts/eval_visual_robust.py` đo tìm ảnh dưới biến đổi
mạnh (proxy, chưa phải ảnh chụp thật). Test tích hợp: 47 passed.

**Chatbot một ô chat v6 (16/12/2026):** giao diện mặc định chỉ còn một ô chat
(`src/msa/chatbot.py` + `app_streamlit.py`), core tự định tuyến theo ngữ cảnh bằng
Router luật + điểm số của Trung (chạy khi Gemini mock, không cần key thật): đính kèm
ảnh → tìm bằng ảnh (ngưỡng tau_v, chặn ảnh trắng/nhiễu); mô tả sản phẩm → tìm bằng
chữ (không dấu + đồng nghĩa); hỏi chất lượng/đánh giá → hỏi đáp grounded kèm trích
dẫn, nhớ sản phẩm đang nói tới để câu tiếp nối ("nó có bền không?") không cần nhắc
lại tên; hỏi so sánh/tốt nhất → so sánh đánh giá, tự chọn ứng viên từ ngữ cảnh hoặc
tìm theo nhu cầu (ưu tiên sản phẩm có đánh giá thật), nhãn đánh giá tham chiếu và độ
tin cậy trần 0,35 giữ nguyên; câu ngoài phạm vi bị từ chối lịch sự kể cả khi đang
xem sản phẩm; câu mơ hồ được hỏi lại kèm lựa chọn bấm được. Kết quả hiển thị ngay
trong bong bóng chat (thẻ sản phẩm có ảnh, bảng so sánh, trích dẫn). Giao diện 4 tab
cũ giữ nguyên cho nhóm đối chiếu: thêm `?ui=tabs` vào địa chỉ. API cũ không đổi.
Test tích hợp: 55 passed, 2 skipped (thêm 10 test định tuyến chatbot).

**Lớp hiểu ngôn ngữ v7 (16/12/2026):** sửa lỗi thật "tôi muốn chọn mẫu áo trắng
có cổ" bị báo không tìm thấy bằng lớp NLU có cấu trúc (`src/msa/nlu.py`, tài liệu
`docs/NLU_ARCHITECTURE.md`): chuẩn hoá tiếng Việt + sửa chính tả nhẹ, trích khe
thông tin (loại/màu/giới tính/kiểu dáng/nhu cầu/giá/chỉ định ngữ cảnh), chấm điểm
ý định nhiều tín hiệu (mẫu câu + khe + ngữ cảnh + giống ngữ nghĩa catalog + Router
cũ là một tín hiệu), nói rõ "Mình hiểu bạn muốn…" và chỉ hỏi lại khi không đủ căn
cứ. Tìm chữ tách ý định/lịch sự khỏi truy vấn, kiểu dáng thành từ khoá mềm, thang
nới lỏng dần điều kiện phụ (câu rác không từ neo vẫn bị loại). Bộ kiểm thử ý định
`data/nlu_eval_cases.jsonl` 132 câu, đo bằng `scripts/eval_nlu.py`: định tuyến
131/132 = 99,2%, khe 17/17 (bộ tự xây trong phát triển, chưa phải tập độc lập).
Test tích hợp: 62 passed, 2 skipped.

**Xem đánh giá v8 (16/12/2026):** sửa lỗi thật "đánh giá thật thì cũng không thể
ấn hay xem được". Lớp xem đánh giá dùng chung `src/msa/review_view.py`: mọi trích
dẫn hỏi đáp và bằng chứng từng tiêu chí so sánh đều mang nguyên văn đầy đủ + sao +
nhãn "đánh giá thật của chính sản phẩm" / "đánh giá tham chiếu cùng loại" + nguồn,
bấm mở xem ngay trong chat; thẻ sản phẩm (tìm chữ/tìm ảnh/so sánh, cả giao diện
4 tab) có nút "Xem N đánh giá thật/tham chiếu" mở danh sách đánh giá của sản phẩm
đó ngay trong hội thoại, hiện dần 5/lần kèm trung bình sao và phân bố sao. Trạng
thái mở/xem thêm nằm trong session_state nên lịch sử hội thoại không mất khi mở
đánh giá. Test tích hợp: 68 passed, 2 skipped (thêm 6 test xem đánh giá).


**Viết đánh giá v9 (16/12/2026):** gửi link cho nhóm viết đánh giá thì hệ thống
cập nhật luôn. Thẻ sản phẩm và panel xem đánh giá có nút "Viết đánh giá" (sao
1–5, nội dung, tên hiển thị tùy chọn); đánh giá lưu bền SQLite
`runtime/user_reviews.sqlite3` (`src/msa/user_reviews.py`, đổi bằng
`MSA_USER_REVIEWS_DB`), khởi động lại không mất, hiện ngay cho mọi phiên với
nhãn "đánh giá do người dùng hệ thống viết" + tên + thời gian, và tính luôn vào
điểm so sánh 5 tiêu chí/độ tin cậy/hỏi đáp tổng hợp + trích dẫn (cả API
`/compare/reviews`, `/qa`) không cần khởi động lại. Ba loại bằng chứng có trọng
số minh bạch: thật nguồn công khai và người dùng viết = 1,0, tham chiếu cùng
loại = 0,35; độ tin cậy kết hợp hai nguồn độc lập nên sản phẩm tham chiếu có
thêm đánh giá người dùng thật viết thì vượt trần 0,35 dần theo lượng bằng chứng
riêng (1 đánh giá: 0,409). Chống spam cơ bản cho link public (độ dài, trùng
nguyên văn, giới hạn tần suất theo phiên, gỡ HTML/thoát markdown) và ẩn đánh
giá xấu bằng `MSA_REVIEW_ADMIN_CODE` trong sidebar hoặc
`scripts/moderate_user_reviews.py`. Giới hạn: dữ liệu nằm trên máy chạy demo;
lên Streamlit Community Cloud ổ đĩa tạm có thể mất khi app khởi động lại, cần
kho ngoài nếu muốn bền lâu dài. Kiến trúc chi tiết: `docs/USER_REVIEWS.md`.
Test tích hợp: 75 passed, 2 skipped (thêm 7 test viết đánh giá).

**Ảnh nét + kiểu sản phẩm con v10 (16/12/2026):** hai lỗi thật Trung báo.
(1) Ảnh mờ: ảnh FPI gốc chỉ 60×80 px mà thẻ hiển thị 150 px (phóng 2,5 lần);
nay tải bản gốc độ phân giải cao của cùng bộ ảnh Myntra từ HF `Marqo/KAGL`
(khớp item_ID, gốc thường 1080×1440/1800×2400) bằng
`scripts/fetch_hires_images.py`, thu về rộng 480 px lưu
`runtime/shared_data/fpi_images_hires/`, giao diện ưu tiên bản nét và có
"Xem ảnh lớn" 480 px; sản phẩm chưa có bản nét hiển thị 90 px kèm ghi chú
ảnh gốc nhỏ. Ảnh ViMRHP qua CDN Shopee vốn 480×480 nên giữ nguyên. License
ảnh vẫn `[cần xác minh]` như FPI small, chỉ học thuật, không phát hành lại.
(2) "Tôi muốn tìm áo len màu đỏ" bị hiểu thành "tìm áo đỏ" rồi trả áo polo đỏ:
chất liệu/kiểu áo nay là khe `subtype` riêng trong NLU (len/nỉ/hoodie/khoác/
sơ mi/thun/polo/jean/chân váy...), dòng "Mình hiểu bạn muốn tìm áo len đỏ"
phản ánh đủ khe; văn bản index thêm từ khoá tiếng Việt theo `articleType`
(Sweaters = áo len...), sản phẩm đúng kiểu được cộng điểm mạnh và nới lỏng
không làm rơi khe này; catalog không có đúng kiểu thì ghi chú rõ thay vì
lặng lẽ trả loại khác. Bộ kiểm thử ý định thêm 6 ca kiểu con (138 câu).

**Thuộc tính quan trọng v11 (16/12/2026):** sửa lỗi thật "tìm áo thun dài tay
có cổ" hiểu đúng nhưng trả toàn polo ngắn tay. Độ dài tay/kiểu cổ/có-không
mũ/độ dài quần-váy nay là khe `attributes` riêng trong NLU và hệ chấm điểm
thuộc tính trong tìm chữ: bằng chứng sản phẩm hai mức explicit (tiêu đề ghi
rõ) và inferred (suy luận theo loại gốc, vd Sweaters/Jackets dài tay,
Tshirts/polo ngắn tay, Shirts/polo có cổ), đúng thuộc tính cộng điểm mạnh,
sai bị phạt rõ và không rơi khi nới lỏng. Catalog không có trường tay áo
(đo thật: chỉ 15/5.021 tiêu đề ghi rõ "tay dài", 0 áo thun dài tay ghi rõ)
nên không có đúng tổ hợp thì ghi chú trung thực kèm gợi ý gần nhất, đúng
thuộc tính nhờ suy luận thì nói rõ mức bằng chứng. Bộ kiểm thử ý định 146
câu: định tuyến 145/146, trích khe 40/40. Test tích hợp: 85 passed,
2 skipped (thêm 5 test thuộc tính v11).

**Tối ưu đồng thời + xếp hạng lại tìm ảnh v12 (16/12/2026):** đo tải thật
cho thấy một tiến trình Streamlit là nút thắt (5 người mượt, 20 người bắt
đầu chậm, 80 người chờ 5–11,7 giây). Nay có cache kết quả dùng chung giữa
các phiên (`src/msa/perf_cache.py`, single-flight, khóa hỏi đáp/so sánh
kèm phiên bản kho đánh giá nên có đánh giá mới là vô hiệu), regex chấm
so sánh biên dịch một lần + cache theo nội dung, giới hạn 2 lượt tìm ảnh
đồng thời kèm báo đông, SQLite WAL + giao dịch ghi nguyên tử, ảnh thu
nhỏ cho danh sách. Đo lại cùng phương pháp: 80 người bấm cùng giây chờ
trung vị khoảng 1–1,3 giây, 0 lỗi (chi tiết và lý do chưa chạy nhiều tiến
trình: `docs/CONCURRENCY_PERFORMANCE.md`, tái lập bằng
`scripts/load_test_concurrency.py`). Cùng đợt sửa lỗi ảnh áo henley dài
tay trả polo ngắn tay: tìm ảnh lấy pool 60 rồi xếp hạng lại theo thuộc
tính kiểm chứng được (`src/msa/visual_rerank.py`: chữ kèm ảnh, độ dài tay
suy từ da vùng tay, màu chủ đạo, bằng chứng thuộc tính ứng viên); catalog
có 0 áo henley nên ghi chú rõ gợi ý gần nhất. Test tích hợp: 93 passed
(thêm 6 test v12).

**Hiểu ý thông tin/giới thiệu/ngoài catalog + lịch sử trò chuyện v14
(16/12/2026):** ba lỗi hiểu ý thật Trung báo: "có kính cận k" và "tôi muốn
mua sản phẩm chăm sóc da" bị hiểu thành tìm sản phẩm (riêng "chăm" còn bị
sửa chính tả thành "cam" rồi hiểu "cam sọc", trả thắt lưng da), "ai là người
làm ra m" không hiểu, "bạn bán những sp gì" trả 1 sản phẩm ngẫu nhiên. NLU
nay có ý định `info` (danh mục thật kèm số lượng nhóm hàng, giá, cách dùng),
`about` (giới thiệu trung thực theo README: Đồ án 1, nhóm 5 sinh viên, Trung
nhóm trưởng) và `out_of_catalog` (kính cận, chăm sóc da/mỹ phẩm…: nói rõ
catalog thời trang chưa có nhóm đó, gợi ý nhóm gần nhất nếu có, không trả
sản phẩm khác loại; "da" chất liệu trong thắt lưng/túi da vẫn tìm bình
thường). Viết tắt/teencode k/m/sp/ko/dc hiểu theo ngữ cảnh, dòng hiểu ý
không còn trống/cụt/sai chữ. Bộ kiểm thử ý định 160 câu: định tuyến
159/160, khe 40/40. Cùng đợt: lịch sử trò chuyện trước đây chỉ nằm trong
session_state nên tải lại trang/tunnel rớt/máy chủ khởi động lại là mất hết
câu cũ (Trung báo hỏi tới khoảng câu thứ 6 thì mất); nay lưu bền SQLite
`runtime/chat_history.sqlite3` (`src/msa/chat_history.py`, đổi bằng
`MSA_CHAT_HISTORY_DB`), thanh bên trái là danh sách cuộc trò chuyện (mở lại
hỏi tiếp đúng ngữ cảnh, cuộc trò chuyện mới, xóa một cuộc), trạng thái hệ
thống thu gọn bên dưới. Khách phân biệt bằng mã ẩn danh trong địa chỉ trang
(tham số `khach`); đổi trình duyệt/thiết bị mà không mang theo địa chỉ này
thì không thấy lịch sử cũ. Ảnh khách gửi chỉ lưu ảnh thu nhỏ, giới hạn
50 cuộc/khách và 200 tin/cuộc; dữ liệu nằm trên máy chạy demo, lên cloud ổ
đĩa tạm có thể mất khi khởi động lại. Test tích hợp: 99 passed (thêm 4 test v14).

Chạy demo dữ liệu thật (Gemini mock, không cần key):

```bash
export MSA_SHARED_DATA=$PWD/runtime/shared_data MSA_LLM_MOCK=1 MSA_QA_BACKEND=chroma
export MSA_DINOV2_PATH=$PWD/runtime/dinov2-small   # model DINOv2-S local, chạy offline
uvicorn msa.api.main:app --app-dir src --port 8000
MSA_API_URL=http://127.0.0.1:8000 streamlit run app_streamlit.py
```

Chạy demo mock: `MSA_DEMO_MOCK=1 MSA_LLM_MOCK=1 streamlit run app_streamlit.py`.
Test: `python -m pytest tests/ -q` (gồm `tests/integration/test_review_compare.py`).

**Tìm bằng ảnh đã chạy thật (build 16/12/2026 trong VM):** index DINOv2-S/FAISS tại
`04_Khoa/indexes/dinov2_s` (đường dẫn mặc định hệ thống chờ, đổi bằng `MSA_VISUAL_INDEX`):
4.593 ảnh catalog FPI, vector 384 chiều, `index.faiss` 7,05 MB (+ `embeddings.npy`,
`meta.parquet`, `config.json`, τ_v = 0,5923 theo `04_Khoa/results/tau_v_analysis.json`).
Model `facebook/dinov2-small` (88 MB) tải từ HuggingFace, lưu local tại `runtime/dinov2-small/`;
đặt `MSA_DINOV2_PATH` trỏ vào đó để chạy offline, không đặt thì tải từ HuggingFace như cũ.
Build lại bằng script sẵn có của Khoa:

```bash
cd 04_Khoa
MSA_SHARED_DATA=$PWD/../runtime/shared_data MSA_DINOV2_PATH=$PWD/../runtime/dinov2-small \
  python src/scripts/build_index.py --model dinov2_s --out indexes/dinov2_s --tau-v 0.5923
```

Số đo thật lần build này (CPU VM, 2 luồng): trích embedding 1.261 giây, tổng build
1.277 giây (~21 phút), truy vấn end-to-end median 230 ms (riêng FAISS ~2,2 ms).
Kiểm chứng qua API `POST /search/image` với 10 ảnh eval biến đổi của Khoa
(`04_Khoa/eval/eval_visual.csv`): sản phẩm gốc đứng top-1 ở 8/10 ảnh, top-5 ở 9/10,
thời gian truy vấn median 245 ms khi model đã nạp (lần đầu ~23 giây gồm nạp model).
Giới hạn: index chỉ gồm ảnh FPI (sản phẩm ViMRHP chưa có ảnh nên không tìm bằng ảnh được);
Gemini vẫn mock khi chưa có key thật.
