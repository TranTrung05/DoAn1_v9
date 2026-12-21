# repo: src/msa/reference_reviews.py
"""Đánh giá THAM CHIẾU thật từ nguồn công khai cho sản phẩm chưa có đánh giá riêng.

Nguyên tắc trung thực (không sinh đánh giá giả):
- Mọi đánh giá bổ sung là văn bản thật của người mua từ dataset công khai:
  ViMRHP (tiếng Việt, Shopee, CC BY-NC-ND 4.0, học thuật) và
  Amazon Reviews 2023 (McAuley Lab UCSD, phát hành cho nghiên cứu, maintainer
  không gán license — dùng học thuật/đồ án, ghi nguồn, không thương mại hoá).
- Đánh giá bổ sung KHÔNG phải của chính sản phẩm được gắn: khớp theo nhóm hàng
  (product_type) nên luôn mang kind="reference_same_category" + source + license,
  giao diện/so sánh/hỏi đáp phải hiển thị nhãn "đánh giá tham chiếu cùng loại".
- Chỉ gắn cho sản phẩm chưa có đánh giá riêng; sản phẩm có đánh giá thật giữ nguyên.
- Chọn mẫu tất định theo product_id (hash) để kết quả ổn định giữa các lần chạy.
"""
from __future__ import annotations

import hashlib
import json
import random
from pathlib import Path
from typing import Iterable

REFERENCE_KIND = "reference_same_category"
REFERENCE_LABEL = "Đánh giá tham chiếu cùng loại"
SOURCES = {
    "vimrhp": {"label": "ViMRHP (đánh giá Shopee tiếng Việt)",
               "license": "CC BY-NC-ND 4.0 — học thuật, phi thương mại",
               "url": "https://huggingface.co/datasets/trucmtnguyen/ViMRHP"},
    "amazon_reviews_2023": {"label": "Amazon Reviews 2023 (McAuley Lab, UCSD)",
                            "license": "Phát hành cho nghiên cứu, maintainer không gán license — học thuật, ghi nguồn",
                            "url": "https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023"},
}


def load_pool(path: str | Path) -> list[dict]:
    """Đọc pool đánh giá tham chiếu JSONL; không có file -> [] (hệ thống chạy như cũ)."""
    p = Path(path)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").split("\n"):
        line = line.strip()
        if line:
            out.append(json.loads(line))
    return out


def attach_reference_reviews(catalog, pool: Iterable[dict], per_product: int = 10):
    """Gắn đánh giá tham chiếu cùng nhóm hàng cho sản phẩm chưa có đánh giá riêng.

    Trả (catalog_mới, stats). Ưu tiên đánh giá tiếng Việt (ViMRHP) khoảng 60%,
    còn lại Amazon; thiếu một nguồn thì lấy nguồn kia bù.
    """
    pool = list(pool)
    if not pool or per_product <= 0:
        return catalog, {"products_supplemented": 0, "reviews_added": 0}
    by_type_source: dict[tuple[str, str], list[dict]] = {}
    for rv in pool:
        by_type_source.setdefault((rv.get("product_type"), rv.get("source")), []).append(rv)

    df = catalog.copy()
    reviews_col = list(df["reviews"])
    stats = {"products_supplemented": 0, "reviews_added": 0, "by_source": {}}
    for i, row in enumerate(df.itertuples()):
        own = reviews_col[i] or []
        if len(own) > 0:
            continue
        ptype = getattr(row, "product_type", None)
        vn = by_type_source.get((ptype, "vimrhp"), [])
        amz = by_type_source.get((ptype, "amazon_reviews_2023"), [])
        if not vn and not amz:
            continue
        seed = int(hashlib.md5(str(row.product_id).encode()).hexdigest()[:8], 16)
        rng = random.Random(seed)
        n_vn = min(len(vn), round(per_product * 0.6)) if vn else 0
        n_amz = min(len(amz), per_product - n_vn) if amz else 0
        n_vn = min(len(vn), per_product - n_amz)
        picked = (rng.sample(vn, n_vn) if n_vn else []) + (rng.sample(amz, n_amz) if n_amz else [])
        attached = []
        for rv in picked:
            src = rv.get("source")
            attached.append({
                "review_id": f"ref::{src}::{rv.get('review_id')}",
                "rating": rv.get("rating"),
                "text": rv.get("text"),
                "kind": REFERENCE_KIND,
                "source": src,
                "source_label": SOURCES.get(src, {}).get("label", src),
                "license": SOURCES.get(src, {}).get("license"),
                "match_level": "same_product_type",
                "reference_for_product_type": ptype,
            })
            stats["by_source"][src] = stats["by_source"].get(src, 0) + 1
        if attached:
            reviews_col[i] = attached
            stats["products_supplemented"] += 1
            stats["reviews_added"] += len(attached)
    df["reviews"] = reviews_col
    return df, stats

def answer_from_reviews(question: str, product: dict, k: int = 5) -> dict:
    """Hỏi đáp trực tiếp trên danh sách đánh giá của một sản phẩm (v9).

    Dùng khi sản phẩm chưa có đánh giá thật nguồn công khai trong ChromaDB:
    đánh giá người dùng vừa viết (kind="user", bằng chứng riêng) và/hoặc đánh
    giá tham chiếu cùng loại. Cùng cổng phạm vi, xếp hạng TF-IDF không dấu và
    tổng hợp nhiều đánh giá; đánh giá riêng được ưu tiên nhẹ khi xếp hạng trích
    dẫn, và câu trả lời luôn nói rõ thành phần bằng chứng."""
    from .rag.chroma_store import (REFUSAL_MSG, question_in_scope, rank_reviews,
                                   synthesize_answer)

    revs = [r for r in (product.get("reviews") or []) if (r.get("text") or "").strip()]
    if not revs:
        return {"answer": "Sản phẩm này chưa có đánh giá riêng và cũng chưa có đánh giá "
                          "tham chiếu cùng loại — chưa đủ thông tin để trả lời. "
                          "Bạn có thể là người đầu tiên viết đánh giá cho sản phẩm này.",
                "citations": [], "retrieval_score": 0.0, "refused": True, "source": "internal"}
    if not question_in_scope(question):
        return {"answer": REFUSAL_MSG, "citations": [], "retrieval_score": 0.0,
                "refused": True, "source": "internal"}
    raw = rank_reviews(question, revs, max(k * 3, k))
    # Bằng chứng riêng (người dùng viết/thật) ưu tiên hơn tham chiếu khi điểm gần nhau.
    ranked = sorted(
        ((sc if r.get("kind") != REFERENCE_KIND else sc * 0.7, r) for sc, r in raw),
        key=lambda x: -x[0])
    ranked = [(sc, r) for sc, r in ranked if sc >= 0.02][:k]
    if not ranked:
        return {"answer": "Chưa đủ thông tin trong đánh giá hiện có để trả lời câu hỏi này.",
                "citations": [], "retrieval_score": 0.0, "refused": True, "source": "internal"}
    n_user = sum(1 for r in revs if r.get("kind") == "user")
    n_ref = sum(1 for r in revs if r.get("kind") == REFERENCE_KIND)
    n_public = len(revs) - n_user - n_ref
    top = ranked[0][1]
    from .review_view import normalize_review
    citations = [{**normalize_review(r, product_id=product.get("product_id"),
                                     title=product.get("title")),
                  "field": "review", "chunk_id": r.get("review_id")}
                 for _, r in ranked]
    if n_ref and not n_user and not n_public:
        disclosure = ("Lưu ý: sản phẩm này chưa có đánh giá riêng; câu trả lời dựa trên "
                      "đánh giá tham chiếu cùng loại từ nguồn công khai "
                      f"({top.get('source_label') or top.get('source')}), không phải đánh giá "
                      "của chính sản phẩm. ")
    elif n_user and n_ref and not n_public:
        disclosure = (f"Câu trả lời dựa trên {n_user} đánh giá do người dùng hệ thống viết "
                      f"cho chính sản phẩm này và {n_ref} đánh giá tham chiếu cùng loại "
                      "từ nguồn công khai (không phải của chính sản phẩm, trọng số thấp hơn). ")
    elif n_user:
        disclosure = (f"Câu trả lời tính cả {n_user} đánh giá do người dùng hệ thống viết "
                      "cho chính sản phẩm này. ")
    else:
        disclosure = ""
    return {"answer": disclosure + synthesize_answer(question, revs, ranked),
            "citations": citations, "retrieval_score": ranked[0][0],
            "refused": False, "source": "internal"}


def answer_from_reference(question: str, product: dict, k: int = 5) -> dict:
    """Tương thích cũ: hỏi đáp cho sản phẩm chỉ có đánh giá tham chiếu."""
    product = {**product, "reviews": [r for r in (product.get("reviews") or [])
                                      if r.get("kind") == REFERENCE_KIND]}
    return answer_from_reviews(question, product, k=k)
