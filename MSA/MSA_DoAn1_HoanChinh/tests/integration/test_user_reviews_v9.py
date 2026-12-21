"""Test viết đánh giá v9: lưu bền SQLite, hiện ngay mọi phiên, cập nhật luôn
vào so sánh/hỏi đáp, nhãn riêng, chống spam, ẩn đánh giá xấu.

Yêu cầu gốc (16/12 20:49): gửi link public cho nhóm viết đánh giá thì hệ thống
cập nhật luôn — trước v9 đánh giá là dữ liệu tĩnh, viết không lưu.
"""
from __future__ import annotations

import pytest

from msa.reference_reviews import answer_from_reviews
from msa.review_compare import combined_confidence, compare_reviews, score_product
from msa.review_view import normalize_review, summarize_reviews
from msa.user_reviews import (ReviewRejected, UserReviewStore, merge_user_reviews,
                              validate_review)

TEXT = "Giày đi bộ êm chân, chất lượng tốt, dùng mấy tuần vẫn bền, đúng mô tả."
REF = [{"review_id": f"ref::vimrhp::{i}", "rating": 5, "kind": "reference_same_category",
        "source": "vimrhp", "source_label": "ViMRHP",
        "text": "Sản phẩm cùng loại êm chân, chất lượng tốt, bền và đáng tiền."}
       for i in range(10)]


@pytest.fixture()
def store(tmp_path):
    return UserReviewStore(tmp_path / "user_reviews.sqlite3")


def test_write_persists_across_restart_and_new_session(store, tmp_path):
    rec = store.add_review("p1", 5, TEXT, author="Trung", session_key="phien-a")
    assert rec["kind"] == "user" and rec["author"] == "Trung" and rec["created_at"]
    # Phiên mới + khởi động lại hệ thống (mở kho mới cùng file) vẫn thấy.
    reopened = UserReviewStore(tmp_path / "user_reviews.sqlite3")
    rows = reopened.list_reviews("p1")
    assert len(rows) == 1 and rows[0]["text"] == TEXT
    assert reopened.counts_by_product() == {"p1": 1}
    # Nhãn riêng, phân biệt thật nguồn công khai/tham chiếu.
    norm = normalize_review(rows[0], product_id="p1")
    assert norm["label"] == "Đánh giá do người dùng hệ thống viết"
    assert norm["author"] == "Trung" and norm["stars"].startswith("★★★★★")


def test_validation_and_spam_blocked(store):
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 6, TEXT, session_key="s")
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 5, "ngắn", session_key="s")  # quá ngắn/rỗng thực chất
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 5, "x" * 1001, session_key="s")  # quá dài
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 5, "đẹp " + "a" * 30 + " quá", session_key="s")  # lặp ký tự
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 5, "Xem http://a.example và http://b.example nhé bạn",
                         session_key="s")  # nhiều link
    # HTML bị gỡ khi lưu, không chèn được mã hiển thị.
    rec = store.add_review("p1", 4, "<script>alert(1)</script> Giày êm chân, bền tốt.",
                           session_key="s")
    assert "<script>" not in rec["text"] and "alert(1)" in rec["text"]
    # Trùng nguyên văn trên cùng sản phẩm bị chặn kể cả khác phiên.
    with pytest.raises(ReviewRejected):
        store.add_review("p1", 4, rec["text"], session_key="phien-khac")
    # Giới hạn tần suất theo phiên.
    limited = UserReviewStore(store.path, rate_limit_count=2,
                              rate_limit_window_minutes=10)
    limited.add_review("p2", 5, "Áo vải mềm, mặc thoải mái, đúng mô tả giống hình.",
                       session_key="spam")
    limited.add_review("p3", 5, "Mũ nhẹ, đội thoải mái, chất lượng tốt đáng tiền.",
                       session_key="spam")
    with pytest.raises(ReviewRejected):
        limited.add_review("p4", 5, "Túi chắc chắn, dùng lâu vẫn bền, rất hài lòng.",
                           session_key="spam")
    # Phiên khác vẫn viết được.
    limited.add_review("p4", 5, "Túi chắc chắn, dùng lâu vẫn bền, rất hài lòng.",
                       session_key="nguoi-that")
    assert validate_review(5, TEXT)[0] == 5


def test_hide_removes_everywhere(store):
    rec = store.add_review("p1", 1, "Giày cứng, đi đau chân, chất lượng kém, nhanh hỏng.",
                           session_key="s")
    assert store.hide_review(rec["review_id"])
    assert store.list_reviews("p1") == [] and store.counts_by_product() == {}
    assert store.list_recent()[0]["status"] == "hidden"  # không xóa cứng
    assert store.unhide_review(rec["review_id"])
    assert len(store.list_reviews("p1")) == 1


def test_confidence_mixed_evidence_transparent():
    # Chỉ tham chiếu: trần 0,35 như cũ. Chỉ riêng: n/(n+10) như cũ.
    assert combined_confidence(0, 10) == pytest.approx(0.35)
    assert combined_confidence(10, 0) == pytest.approx(0.5)
    # Thêm đánh giá người dùng thật viết: tin cậy vượt trần tham chiếu dần dần,
    # không nhảy vọt ngang sản phẩm nhiều đánh giá thật.
    assert 0.35 < combined_confidence(1, 10) < 0.45
    assert combined_confidence(5, 10) > combined_confidence(1, 10)
    assert combined_confidence(1, 0) == pytest.approx(1 / 11)


def test_compare_updates_immediately_with_user_review(store):
    product = {"product_id": "fpi_1", "title": "Giày A", "reviews": list(REF)}
    before = score_product(product)
    assert before["reference_only"] and before["confidence"] <= 0.35
    store.add_review("fpi_1", 5, TEXT, author="Thành viên nhóm", session_key="s")
    merged = merge_user_reviews(product["reviews"], store.list_reviews("fpi_1"))
    after = score_product({**product, "reviews": merged})
    assert not after["reference_only"] and after["n_user_reviews"] == 1
    assert after["confidence"] > before["confidence"] > 0
    assert after["note"] and "người dùng hệ thống viết" in after["note"]
    # Bằng chứng tiêu chí chứa đánh giá người dùng với nhãn riêng.
    ev = [e for asp in after["aspects"].values() for e in asp["evidence"]]
    assert any(e["kind"] == "user" and "người dùng hệ thống" in e["label"] for e in ev)
    # So sánh hai sản phẩm phản ánh đánh giá mới trong kết luận.
    other = {"product_id": "fpi_2", "title": "Giày B", "reviews": list(REF)}
    result = compare_reviews([{**product, "reviews": merged}, other],
                             needs="đi bộ nhiều, êm chân, bền")
    row = next(r for r in result["products"] if r["product_id"] == "fpi_1")
    assert row["n_user_reviews"] == 1 and row["confidence"] > 0.35


def test_qa_updates_immediately_with_user_review(store):
    product = {"product_id": "fpi_1", "title": "Giày A", "reviews": list(REF)}
    store.add_review("fpi_1", 5,
                     "Mình đi bộ mỗi ngày thấy êm chân rõ rệt, đế mềm, không đau chân.",
                     author="Trung", session_key="s")
    merged = merge_user_reviews(product["reviews"], store.list_reviews("fpi_1"))
    ans = answer_from_reviews("Giày này đi bộ có êm chân không?",
                              {**product, "reviews": merged})
    assert not ans["refused"]
    assert "người dùng hệ thống viết" in ans["answer"]
    assert any(c["kind"] == "user" and c["author"] == "Trung"
               for c in ans["citations"])
    # Sản phẩm chưa có đánh giá nào: người dùng viết đầu tiên -> hỏi đáp dùng luôn.
    store.add_review("fpi_new", 4, "Áo vải mềm nhẹ, mặc thoải mái, đúng màu giống hình.",
                     session_key="s2")
    ans2 = answer_from_reviews(
        "Áo này mặc có thoải mái không?",
        {"product_id": "fpi_new", "title": "Áo mới",
         "reviews": store.list_reviews("fpi_new")})
    assert not ans2["refused"] and ans2["citations"][0]["kind"] == "user"
    # Ngoài phạm vi vẫn từ chối dù có đánh giá người dùng.
    ans3 = answer_from_reviews("Thời tiết hôm nay thế nào?",
                               {**product, "reviews": merged})
    assert ans3["refused"] and not ans3["citations"]


def test_summarize_counts_user_separately(store):
    store.add_review("p1", 5, TEXT, session_key="s")
    summ = summarize_reviews(merge_user_reviews(REF, store.list_reviews("p1")))
    assert summ["n_user"] == 1 and summ["n_reference"] == 10 and summ["n_own"] == 0
    assert not summ["reference_only"] and summ["total"] == 11
