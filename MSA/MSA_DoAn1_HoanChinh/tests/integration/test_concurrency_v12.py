"""Test v12 (16/12/2026): tối ưu đồng thời + xếp hạng lại tìm ảnh.

Bối cảnh đo tải: một tiến trình Streamlit là nút thắt CPU (5 người mượt,
20 người bắt đầu chậm, 80 người chờ 5–11,7 giây). Sửa: cache kết quả dùng
chung single-flight, khóa hỏi đáp/so sánh kèm version kho đánh giá (có
đánh giá mới là vô hiệu), SQLite WAL + giao dịch ghi nguyên tử.

Lỗi ảnh henley dài tay trả polo ngắn tay: DINOv2 toàn cục giống dáng/nền/
màu hơn thuộc tính; catalog có 0 henley. Xếp hạng lại bằng tín hiệu kiểm
chứng được (chữ kèm ảnh, da vùng tay, màu chủ đạo, bằng chứng thuộc tính
ứng viên) + ghi chú trung thực khi không có đúng loại.
"""
from __future__ import annotations

import threading
import time

from PIL import Image, ImageDraw

from msa.perf_cache import SharedCache, norm_key
from msa.user_reviews import UserReviewStore
from msa.visual_rerank import infer_sleeve_from_image, rerank_visual


def test_cache_single_flight_and_normalized_key():
    cache = SharedCache()
    calls = []

    def compute():
        calls.append(1)
        time.sleep(0.05)
        return {"items": [1, 2]}

    results = []
    threads = [threading.Thread(
        target=lambda: results.append(cache.get_or_compute(
            norm_key("search", "Áo thun trắng"), compute)))
        for _ in range(20)]
    # Khóa chuẩn hoá: có dấu/không dấu cùng một mục.
    assert norm_key("search", "Áo thun trắng") == norm_key("search", "ao thun trang")
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(calls) == 1  # 20 người cùng câu: chỉ một luồng tính
    assert all(r == {"items": [1, 2]} for r in results)
    # Bản sao sâu: sửa kết quả không bẩn cache.
    results[0]["items"].append(99)
    assert cache.get_or_compute(norm_key("search", "ao thun trang"),
                                 compute) == {"items": [1, 2]}


def test_cache_ttl_and_invalidate():
    cache = SharedCache(ttl_seconds=0.05)
    assert cache.get_or_compute(("a", 1), lambda: 1) == 1
    time.sleep(0.06)
    assert cache.get_or_compute(("a", 1), lambda: 2) == 2
    assert cache.invalidate(("a",)) == 1


def test_review_version_invalidates_qa_compare_cache(tmp_path):
    store = UserReviewStore(tmp_path / "u.sqlite3")
    cache = SharedCache()
    v0 = store.version()
    key = norm_key("compare", ("p1", "p2"), "êm chân", v0)
    assert cache.get_or_compute(key, lambda: "điểm cũ") == "điểm cũ"
    store.add_review("p1", 5, "Giày đi bộ êm chân, chất lượng tốt, rất bền.",
                     session_key="s1")
    assert store.version() == v0 + 1
    key2 = norm_key("compare", ("p1", "p2"), "êm chân", store.version())
    assert key2 != key
    assert cache.get_or_compute(key2, lambda: "điểm mới") == "điểm mới"
    # Ẩn đánh giá cũng tăng version.
    rid = store.list_reviews("p1")[0]["review_id"]
    store.hide_review(rid)
    assert store.version() == v0 + 2


def test_concurrent_review_writes_no_loss(tmp_path):
    store = UserReviewStore(tmp_path / "u.sqlite3")
    errors = []

    def write(i):
        try:
            store.add_review(f"p{i % 5}", 5,
                             f"Đánh giá số {i} chất lượng tốt, đi êm chân, bền đẹp.",
                             session_key=f"s{i}")
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=write, args=(i,)) for i in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    assert store.total_visible() == 40


def _person_image(sleeve: str) -> Image.Image:
    """Ảnh người giả lập: thân áo xanh rêu; dài tay = tay áo che vùng tay,
    ngắn tay = da tay lộ rõ hai bên."""
    img = Image.new("RGB", (320, 426), (255, 255, 255))
    d = ImageDraw.Draw(img)
    skin = (210, 160, 120)
    shirt = (90, 105, 70)  # xanh rêu
    d.ellipse([135, 20, 185, 80], fill=skin)          # đầu
    d.rectangle([110, 85, 210, 300], fill=shirt)      # thân áo
    if sleeve == "long":
        d.rectangle([70, 95, 110, 300], fill=shirt)   # tay áo dài
        d.rectangle([210, 95, 250, 300], fill=shirt)
        d.rectangle([70, 300, 110, 330], fill=skin)   # bàn tay
        d.rectangle([210, 300, 250, 330], fill=skin)
    else:
        d.rectangle([70, 95, 110, 150], fill=shirt)   # tay áo ngắn
        d.rectangle([210, 95, 250, 150], fill=shirt)
        d.rectangle([70, 150, 110, 330], fill=skin)   # cánh tay lộ da
        d.rectangle([210, 150, 250, 330], fill=skin)
    d.rectangle([120, 300, 200, 426], fill=(60, 60, 90))
    return img


def test_infer_sleeve_from_image_signal():
    assert infer_sleeve_from_image(_person_image("long"))[0] == "long"
    assert infer_sleeve_from_image(_person_image("short"))[0] == "short"
    assert infer_sleeve_from_image(Image.new("RGB", (100, 100), (255, 255, 255)))[0] is None


def test_visual_rerank_prefers_long_sleeve_and_notes_henley():
    items = [
        {"product_id": "polo", "score": 0.80, "title": "Puma Men Green Polo T-shirt"},
        {"product_id": "thun", "score": 0.79, "title": "Áo thun nam xanh rêu"},
        {"product_id": "sweater", "score": 0.76, "title": "Puma Men Green Sweater"},
        {"product_id": "shirt", "score": 0.75, "title": "Áo sơ mi nam dài tay xanh"},
    ]
    info = {
        "polo": {"title": items[0]["title"], "article_type": "Tshirts", "colors": ["Green"]},
        "thun": {"title": items[1]["title"], "article_type": "Tshirts", "colors": ["Green"]},
        "sweater": {"title": items[2]["title"], "article_type": "Sweaters", "colors": ["Green"]},
        "shirt": {"title": items[3]["title"], "article_type": "Shirts", "colors": ["Green"]},
    }
    top, notes = rerank_visual(items, info, query_text="tìm loại áo henley này",
                               query_image=_person_image("long"), k=4)
    ids = [x["product_id"] for x in top]
    # Dài tay (sweater/sơ mi dài tay) phải lên trên polo/thun ngắn tay.
    assert ids.index("sweater") < ids.index("polo")
    assert ids.index("shirt") < ids.index("thun")
    assert any("henley" in n for n in notes)
    assert any("tay dài" in n for n in notes)
    # Điểm giống ảnh gốc giữ nguyên để hiển thị, rerank_score riêng.
    assert top[0]["score"] in (0.75, 0.76)
