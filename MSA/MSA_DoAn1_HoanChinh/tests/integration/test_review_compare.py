"""Test module so sánh đánh giá + ChromaDB QA + endpoint /compare/reviews (dữ liệu demo mock)."""
from __future__ import annotations

import pytest

from msa.demo_data import demo_catalog
from msa.review_compare import compare_reviews, need_weights, score_product


def _products(*pids):
    df = demo_catalog().set_index("product_id", drop=False)
    return [{"product_id": p, "title": df.loc[p].title, "reviews": df.loc[p].reviews or []}
            for p in pids]


def test_score_product_aspects_and_evidence():
    s = score_product(_products("demo_giay_01")[0])
    assert not s["insufficient"] and s["n_reviews"] == 8
    assert s["aspects"]["comfort"]["score"] >= 4.0
    assert s["aspects"]["comfort"]["evidence"], "phải có trích dẫn bằng chứng"
    assert 0 < s["confidence"] < 1 and s["positive_ratio"] >= 0.8


def test_no_reviews_insufficient_not_fabricated():
    s = score_product(_products("demo_giay_04")[0])
    assert s["insufficient"] and s["overall_score"] is None and s["adjusted_score"] is None
    assert all(a["score"] is None for a in s["aspects"].values())


def test_few_reviews_lower_confidence_and_shrinkage():
    few = score_product(_products("demo_giay_02")[0])   # 2 đánh giá 5 sao
    many = score_product(_products("demo_giay_01")[0])  # 8 đánh giá tốt
    assert few["confidence"] < many["confidence"]
    assert few["adjusted_score"] < few["overall_score"], "ít đánh giá phải bị co rút về trung bình"


def test_best_overall_and_best_fit():
    r = compare_reviews(_products("demo_giay_01", "demo_giay_02", "demo_giay_03", "demo_giay_04"),
                        needs="đi bộ nhiều, êm chân")
    assert r["best_overall"] == "demo_giay_01"
    assert r["best_fit"] == "demo_giay_01"
    assert "demo_giay_04" not in (r["best_overall"], r["best_fit"])
    assert "Chưa đủ căn cứ" in r["conclusion"]  # giày 04 chưa có đánh giá


def test_need_weights_boost_comfort():
    w = need_weights("đi bộ nhiều, êm chân")
    assert w["comfort"] > need_weights(None)["comfort"]


def test_bad_count_rejected():
    with pytest.raises(ValueError):
        compare_reviews(_products("demo_giay_01"))
    with pytest.raises(ValueError):
        compare_reviews(_products(*(["demo_giay_01"] * 6)))


def test_chroma_qa_grounded_and_refusal():
    pytest.importorskip("chromadb")
    from msa.rag.chroma_store import ChromaReviewQA, ChromaReviewStore
    store = ChromaReviewStore()
    n = store.ingest_products(demo_catalog().to_dict("records"))
    assert n > 0 and store.count() == n
    qa = ChromaReviewQA(store)
    r = qa.answer("Giày này đi bộ có êm chân không?", "demo_giay_01")
    assert not r["refused"] and r["citations"]
    assert all(c["product_id"] == "demo_giay_01" for c in r["citations"])
    r2 = qa.answer("Sản phẩm này bảo hành bao lâu?", "demo_giay_04")  # chưa có đánh giá
    assert r2["refused"] and not r2["citations"]


def test_chroma_empty_store_clear_message():
    pytest.importorskip("chromadb")
    from msa.rag.chroma_store import ChromaReviewQA, ChromaReviewStore
    r = ChromaReviewQA(ChromaReviewStore(collection_name="msa_reviews_empty_test")).answer(
        "êm không?", "demo_giay_01")
    assert r["refused"] and "chưa có dữ liệu" in r["answer"]


def test_api_compare_reviews_endpoint(tmp_path):
    from fastapi.testclient import TestClient
    from msa.api.main import State, create_app
    st = State(catalog=demo_catalog(), log_dir=str(tmp_path / "logs"))
    client = TestClient(create_app(st))
    r = client.post("/compare/reviews", json={
        "product_ids": ["demo_giay_01", "demo_giay_03", "demo_giay_04"],
        "needs": "đi bộ nhiều, êm chân"})
    assert r.status_code == 200
    body = r.json()
    assert body["route"] == "compare_reviews"
    assert body["review_compare"]["best_overall"] == "demo_giay_01"
    assert body["review_compare"]["best_fit"] == "demo_giay_01"
    assert body["citations"], "phải kèm trích dẫn đánh giá"
    r_bad = client.post("/compare/reviews", json={"product_ids": ["demo_giay_01", "khong_co"]})
    assert r_bad.status_code == 400


def test_reference_reviews_labeled_and_confidence_capped():
    """Đánh giá tham chiếu thật cùng loại: chấm được, nhãn nguồn rõ, tin cậy trần 0.35."""
    import pandas as pd
    from msa.reference_reviews import answer_from_reference, attach_reference_reviews

    pool = [{"review_id": f"a{i}", "text": "Giày êm chân, chất lượng tốt, đi bộ thoải mái, bền.",
             "rating": 5, "product_type": "footwear", "source": "vimrhp",
             "kind": "reference_same_category"} for i in range(20)]
    cat = pd.DataFrame([
        {"product_id": "fpi_1", "title": "Giày A", "product_type": "footwear", "reviews": []},
        {"product_id": "sp_1", "title": "Giày B", "product_type": "footwear",
         "reviews": [{"review_id": "own1", "rating": 5, "text": "Êm chân, chất lượng tốt."}]},
    ])
    out, stats = attach_reference_reviews(cat, pool, per_product=10)
    assert stats["products_supplemented"] == 1 and stats["reviews_added"] == 10
    ref = out.iloc[0].reviews
    assert all(r["kind"] == "reference_same_category" and r["source"] == "vimrhp"
               and r["license"] for r in ref)
    assert out.iloc[1].reviews[0]["review_id"] == "own1"  # đánh giá riêng giữ nguyên
    s = score_product({"product_id": "fpi_1", "title": "Giày A", "reviews": ref})
    assert s["reference_only"] and s["confidence"] <= 0.35 and s["adjusted_score"] is not None
    assert "tham chiếu" in (s["note"] or "")
    ans = answer_from_reference("Giày này êm chân không?",
                                {"product_id": "fpi_1", "reviews": ref})
    assert not ans["refused"] and "tham chiếu" in ans["answer"]
    assert ans["citations"][0]["kind"] == "reference_same_category"
