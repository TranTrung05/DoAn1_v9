"""Test xem đánh giá v8: trích dẫn/bằng chứng mở được nguyên văn, thẻ sản phẩm
xem được danh sách đánh giá, nhãn thật/tham chiếu + nguồn luôn đi kèm.

Lỗi gốc Trung báo 16/12 20:21: "đánh giá thật thì cũng không thể ấn hay xem được"
— trích dẫn chỉ là chữ tĩnh, bằng chứng cắt 200 ký tự, thẻ không có nút xem.
"""
from __future__ import annotations

import pytest

from msa.demo_data import demo_catalog
from msa.review_compare import compare_reviews, score_product
from msa.review_view import (normalize_review, paginate_reviews, stars,
                             summarize_reviews)

LONG = ("Giày đi bộ rất êm chân, chất lượng tốt, dùng mấy tháng vẫn bền, "
        "đúng mô tả giống hình, đáng tiền. " * 6).strip()  # > 200 ký tự


def _product(pid="p1", reviews=None):
    return {"product_id": pid, "title": "Giày thử", "reviews": reviews or []}


def test_normalize_review_full_text_stars_label_source():
    rec = normalize_review({"review_id": "r1", "rating": 4, "text": LONG},
                           product_id="p1", title="Giày thử")
    assert rec["text"] == LONG and len(rec["text"]) > 200  # nguyên văn, không cắt
    assert rec["stars"].startswith("★★★★☆") and "(4/5)" in rec["stars"]
    assert rec["label"] == "Đánh giá thật của chính sản phẩm"
    ref = normalize_review({"review_id": "ref::vimrhp::9", "rating": 5, "text": LONG,
                            "kind": "reference_same_category", "source": "vimrhp",
                            "source_label": "ViMRHP", "license": "CC BY-NC-ND 4.0"})
    assert "tham chiếu" in ref["label"] and ref["source_label"] == "ViMRHP"
    assert ref["license"] == "CC BY-NC-ND 4.0"
    assert stars(None) == "chưa có sao" and stars(9) == "chưa có sao"


def test_paginate_and_summarize_reviews():
    revs = [{"review_id": f"r{i}", "rating": 5 - (i % 3), "text": f"Đánh giá {i} êm chân."}
            for i in range(12)]
    page = paginate_reviews(revs, shown=5, product_id="p1")
    assert page["total"] == 12 and page["shown"] == 5 and page["remaining"] == 7
    assert all(r["text"] and r["stars"] for r in page["items"])
    page2 = paginate_reviews(revs, shown=10)
    assert page2["shown"] == 10 and page2["remaining"] == 2
    summ = summarize_reviews(revs)
    assert summ["n_own"] == 12 and summ["n_reference"] == 0
    assert summ["mean_rating"] is not None and sum(summ["distribution"].values()) == 12
    ref = summarize_reviews([{**r, "kind": "reference_same_category",
                              "source_label": "ViMRHP"} for r in revs])
    assert ref["reference_only"] and ref["sources"] == ["ViMRHP"]


def test_qa_citations_carry_full_review():
    pytest.importorskip("chromadb")
    from msa.rag.chroma_store import ChromaReviewQA, ChromaReviewStore
    store = ChromaReviewStore(collection_name="msa_reviews_v8_test")
    store.ingest_products([_product(reviews=[
        {"review_id": "long1", "rating": 5, "text": LONG},
        {"review_id": "r2", "rating": 4, "text": "Êm chân, thoải mái khi đi bộ."}])])
    r = ChromaReviewQA(store).answer("Giày này đi bộ có êm chân không?", "p1")
    assert not r["refused"] and r["citations"]
    cit = r["citations"][0]
    assert cit["text"] and cit["rating"] is not None and cit["stars"]
    assert cit["label"] == "Đánh giá thật của chính sản phẩm"
    assert any(c["text"] == LONG for c in r["citations"])  # nguyên văn dài không bị cắt


def test_reference_citations_carry_full_review_and_source():
    from msa.reference_reviews import answer_from_reference
    revs = [{"review_id": f"ref::vimrhp::{i}", "rating": 5, "text": LONG,
             "kind": "reference_same_category", "source": "vimrhp",
             "source_label": "ViMRHP (đánh giá Shopee tiếng Việt)",
             "license": "CC BY-NC-ND 4.0"} for i in range(6)]
    ans = answer_from_reference("Giày này êm chân không?",
                                {"product_id": "fpi_1", "title": "Giày A", "reviews": revs})
    assert not ans["refused"] and ans["citations"]
    cit = ans["citations"][0]
    assert cit["text"] == LONG and "tham chiếu" in cit["label"]
    assert cit["source_label"].startswith("ViMRHP") and cit["license"]


def test_compare_evidence_full_text_behind_each_aspect():
    a = _product("a", [{"review_id": f"a{i}", "rating": 5, "text": LONG} for i in range(8)])
    b = _product("b", [{"review_id": f"b{i}", "rating": 3,
                        "text": "Chất lượng tạm, hơi cứng, chưa êm lắm."} for i in range(8)])
    r = compare_reviews([a, b], needs="đi bộ nhiều, êm chân, bền")
    comfort = r["products"][0]["aspects"]["comfort"]
    assert comfort["n_mentions"] == 8 and len(comfort["evidence"]) == 8  # không dừng ở 2
    ev = comfort["evidence"][0]
    assert ev["text"] == LONG and len(ev["quote"]) <= 200  # nguyên văn + bản cắt tương thích
    assert ev["stars"] and ev["label"] == "Đánh giá thật của chính sản phẩm"
    assert score_product(a)["aspects"]["durability"]["evidence"]


def test_demo_catalog_reviews_viewable():
    df = demo_catalog()
    row = df[df.product_id == "demo_giay_01"].iloc[0]
    page = paginate_reviews(row.reviews or [], shown=5, product_id="demo_giay_01")
    assert page["total"] == 8 and page["summary"]["n_own"] == 8
