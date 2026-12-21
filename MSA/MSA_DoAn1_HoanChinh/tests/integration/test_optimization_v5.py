"""Test đợt tối ưu v5 (16/12/2026): từ chối ngoài phạm vi, không dấu, giá/size,
ngưỡng tìm ảnh, so sánh phân biệt tốt-xấu, đồng nghĩa, gói cloud."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from msa.api.text_search import TextSearcher, parse_filters_vi
from msa.demo_data import demo_catalog
from msa.review_compare import compare_reviews, need_weights, score_product

ROOT = Path(__file__).resolve().parents[2]


def _searcher(tmp_path):
    return TextSearcher(demo_catalog(), cache_dir=tmp_path / "cache")


def test_text_search_no_accent_equivalent(tmp_path):
    ts = _searcher(tmp_path)
    a = ts.search("giày sneaker đen", k=5, filters=parse_filters_vi("giày sneaker đen"))
    b = ts.search("giay sneaker den", k=5, filters=parse_filters_vi("giay sneaker den"))
    assert a and [x["product_id"] for x in a] == [x["product_id"] for x in b]
    f = parse_filters_vi("ao thun trang nu")
    assert f.product_type == "clothing" and f.colors == ["white"] and f.gender == "Women"
    assert parse_filters_vi("mu luoi trai").product_type == "headwear"
    # "tìm" (động từ) bỏ dấu trùng "tím" (màu) — không được lọc màu tím
    assert parse_filters_vi("tìm giày sneaker").colors == []
    assert parse_filters_vi("áo tím nữ").colors == ["purple"]


def test_text_search_garbage_and_synonyms(tmp_path):
    ts = _searcher(tmp_path)
    items, notes = ts.search_with_notes("xyzabc không tồn tại", k=5)
    assert items == [] and notes
    assert ts.search("dép quai hậu", k=5), "đồng nghĩa dép quai hậu -> sandal"
    assert ts.search("giày chạy bộ", k=5), "đồng nghĩa giày chạy bộ -> sneaker"


def test_price_filter_missing_data_fallback_with_note(tmp_path):
    cat = demo_catalog()
    cat["price"] = None
    cat["sizes"] = [[] for _ in range(len(cat))]
    ts = TextSearcher(cat, cache_dir=tmp_path / "cache2")
    items, notes = ts.search_with_notes(
        "giày dưới 500k", k=5, filters=parse_filters_vi("giày dưới 500k"))
    assert items, "thiếu dữ liệu giá vẫn trả sản phẩm gần nhất"
    assert any("chưa có dữ liệu giá" in n for n in notes)


def test_qa_refuses_out_of_scope_and_no_accent():
    pytest.importorskip("chromadb")
    from msa.rag.chroma_store import ChromaReviewQA, ChromaReviewStore
    store = ChromaReviewStore(collection_name="msa_reviews_v5_test")
    store.ingest_products(demo_catalog().to_dict("records"))
    qa = ChromaReviewQA(store)
    for q in ("Thời tiết hôm nay thế nào?", "Giá cổ phiếu hôm nay bao nhiêu?"):
        r = qa.answer(q, "demo_giay_01")
        assert r["refused"] and not r["citations"]
    r = qa.answer("giay nay di bo co em chan khong", "demo_giay_01")
    assert not r["refused"] and r["citations"]
    assert "đánh giá" in r["answer"]


def test_reference_qa_refuses_out_of_scope():
    from msa.reference_reviews import answer_from_reference
    revs = [{"review_id": f"r{i}", "rating": 5, "kind": "reference_same_category",
             "source": "vimrhp", "source_label": "ViMRHP",
             "text": "Giày êm chân, chất lượng tốt, đi bộ thoải mái."} for i in range(10)]
    r = answer_from_reference("Thời tiết hôm nay thế nào?",
                              {"product_id": "fpi_1", "reviews": revs})
    assert r["refused"]
    r2 = answer_from_reference("chat luong the nao", {"product_id": "fpi_1", "reviews": revs})
    assert not r2["refused"] and "tham chiếu" in r2["answer"]


def test_compare_distinguishes_good_bad_and_no_accent_needs():
    good = {"product_id": "g", "title": "Giày tốt", "reviews": [
        {"review_id": f"g{i}", "rating": 5,
         "text": "Êm chân, thoải mái, chất lượng tốt, rất bền, đáng tiền."} for i in range(10)]}
    bad = {"product_id": "b", "title": "Giày kém", "reviews": [
        {"review_id": f"b{i}", "rating": 5,
         "text": "Cứng, đau chân, chất lượng kém, nhanh hỏng, không đáng tiền."} for i in range(10)]}
    res = compare_reviews([good, bad], needs="di bo nhieu, em chan, ben")
    scores = {p["product_id"]: p for p in res["products"]}
    assert scores["g"]["adjusted_score"] > scores["b"]["adjusted_score"] + 0.5
    assert scores["g"]["aspects"]["comfort"]["n_mentions"] == 10
    assert need_weights("di bo nhieu em chan")["comfort"] > need_weights(None)["comfort"]
    s = score_product(good)
    assert s["aspects"]["comfort"]["score"] != 5.0  # co rút theo số lần nhắc


def test_visual_blank_noise_and_tau():
    from msa.search.visual import VisualSearcher, image_quality_issue
    assert image_quality_issue(Image.new("RGB", (200, 200), (255, 255, 255)))
    rng = np.random.default_rng(0)
    noise = Image.fromarray(rng.integers(0, 255, (200, 200, 3), dtype=np.uint8))
    assert image_quality_issue(noise)

    class _Emb:
        has_text = False

        def embed(self, images):
            return np.tile(np.array([[1.0, 0.0]], dtype=np.float32), (len(images), 1))

    meta = pd.DataFrame({"product_id": ["p1"], "product_type": ["footwear"],
                         "sub_category": ["sneaker"], "title": ["Giày"], "image": ["x.jpg"]})
    vs = VisualSearcher(_Emb(), np.array([[0.0, 1.0]], dtype=np.float32), meta, tau_v=0.5923)
    img = Image.new("RGB", (100, 100), (10, 20, 30))
    # ảnh gần đơn sắc bị chặn; ảnh có cấu trúc nhưng điểm dưới tau cũng no_match
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    d.ellipse([10, 10, 90, 90], fill=(200, 30, 30))
    r = vs.query(img, k=5, use_gate=False)
    assert r["no_match"] and r["items"] == []


def test_cloud_package_files():
    assert (ROOT / "requirements.txt").exists()
    assert (ROOT / "requirements.txt").read_text(encoding="utf-8") == \
        (ROOT / "requirements-deploy.txt").read_text(encoding="utf-8")
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    dockerignore = (ROOT / ".dockerignore").read_text(encoding="utf-8")
    for pat in ("runtime/raw/", "runtime/chroma/", "runtime/dinov2-small/"):
        assert pat in gitignore and pat in dockerignore
