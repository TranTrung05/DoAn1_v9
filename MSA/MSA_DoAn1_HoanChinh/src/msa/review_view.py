# repo: src/msa/review_view.py
"""Lớp xem đánh giá (v8): chuẩn hoá một đánh giá để giao diện bấm mở xem được.

Trước v8, trích dẫn hỏi đáp chỉ là dòng chữ tĩnh "Nguồn đánh giá: [1] tên sản
phẩm", bằng chứng so sánh bị cắt 200 ký tự và thẻ sản phẩm không có cách nào
xem đánh giá — khách thấy hệ thống nói "dựa trên đánh giá thật" nhưng không
ấn/xem được đánh giá nào. Module này là hợp đồng dữ liệu dùng chung cho:
  - trích dẫn hỏi đáp (chroma_store / reference_reviews),
  - bằng chứng từng tiêu chí so sánh (review_compare),
  - danh sách đánh giá của một sản phẩm trên thẻ sản phẩm (app_streamlit).
Mọi bản ghi đều mang nguyên văn đầy đủ + sao + nhãn thật/tham chiếu + nguồn,
để giao diện mở xem ngay trong chat mà không phải tra lại dữ liệu.
"""
from __future__ import annotations

REFERENCE_KIND = "reference_same_category"
USER_KIND = "user"
OWN_LABEL = "Đánh giá thật của chính sản phẩm"
REFERENCE_LABEL = "Đánh giá tham chiếu cùng loại (không phải của chính sản phẩm)"
USER_LABEL = "Đánh giá do người dùng hệ thống viết"


def review_label(review: dict) -> str:
    """Nhãn trung thực của một đánh giá: người dùng hệ thống viết (v9), thật
    của chính sản phẩm (nguồn công khai), hay tham chiếu cùng loại."""
    kind = review.get("kind")
    if kind == USER_KIND:
        return USER_LABEL
    return REFERENCE_LABEL if kind == REFERENCE_KIND else OWN_LABEL


def stars(rating) -> str:
    """Chuỗi sao hiển thị, vd '★★★★★ (5/5)'; không có rating -> nói rõ."""
    try:
        r = float(rating)
    except (TypeError, ValueError):
        return "chưa có sao"
    if not 1.0 <= r <= 5.0:
        return "chưa có sao"
    full = int(round(r))
    return "★" * full + "☆" * (5 - full) + f" ({r:g}/5)"


def normalize_review(review: dict, product_id=None, title=None) -> dict:
    """Một đánh giá -> bản ghi xem được: nguyên văn đầy đủ, sao, nhãn, nguồn."""
    text = (review.get("text") or review.get("quote") or "").strip()
    rating = review.get("rating")
    try:
        rating = float(rating) if rating is not None else None
    except (TypeError, ValueError):
        rating = None
    if rating is not None and not 1.0 <= rating <= 5.0:
        rating = None
    kind = review.get("kind") or "own"
    return {
        "review_id": str(review.get("review_id") or review.get("chunk_id") or ""),
        "product_id": product_id or review.get("product_id"),
        "title": title or review.get("title"),
        "rating": rating,
        "stars": stars(rating),
        "text": text,
        "kind": kind,
        "label": review_label({**review, "kind": kind}),
        "source": review.get("source"),
        "source_label": review.get("source_label"),
        "license": review.get("license"),
        "author": review.get("author"),
        "created_at": review.get("created_at"),
    }


def summarize_reviews(reviews: list[dict]) -> dict:
    """Tổng quan danh sách đánh giá của một sản phẩm cho đầu bảng xem đánh giá."""
    revs = [r for r in reviews if (r.get("text") or "").strip()]
    own = [r for r in revs if r.get("kind") not in (REFERENCE_KIND, USER_KIND)]
    user = [r for r in revs if r.get("kind") == USER_KIND]
    ref = [r for r in revs if r.get("kind") == REFERENCE_KIND]
    ratings = []
    for r in revs:
        try:
            v = float(r["rating"])
        except (TypeError, ValueError, KeyError):
            continue
        if 1.0 <= v <= 5.0:
            ratings.append(v)
    dist = {s: sum(1 for v in ratings if round(v) == s) for s in range(5, 0, -1)}
    sources = sorted({r.get("source_label") or r.get("source") for r in ref
                      if r.get("source_label") or r.get("source")})
    return {
        "total": len(revs), "n_own": len(own), "n_user": len(user),
        "n_reference": len(ref),
        "reference_only": bool(revs) and not own and not user,
        "mean_rating": round(sum(ratings) / len(ratings), 2) if ratings else None,
        "distribution": dist, "sources": sources,
    }


def paginate_reviews(reviews: list[dict], shown: int = 5, product_id=None,
                     title=None) -> dict:
    """Trang đánh giá hiện dần: trả `shown` bản ghi đầu đã chuẩn hoá + còn lại bao nhiêu.

    Giao diện giữ `shown` trong session_state và tăng dần khi bấm "Xem thêm",
    nên mở/đóng phần đánh giá không làm mất lịch sử hội thoại."""
    revs = [r for r in reviews if (r.get("text") or "").strip()]
    shown = max(1, int(shown))
    return {
        "items": [normalize_review(r, product_id=product_id, title=title)
                  for r in revs[:shown]],
        "total": len(revs), "shown": min(shown, len(revs)),
        "remaining": max(0, len(revs) - shown),
        "summary": summarize_reviews(revs),
    }
