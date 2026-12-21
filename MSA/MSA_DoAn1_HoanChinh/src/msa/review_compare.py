# repo: src/msa/review_compare.py
"""So sánh đánh giá 2–5 sản phẩm → sản phẩm PHÙ HỢP NHẤT (theo nhu cầu) và TỐT NHẤT (tổng thể).

Bổ sung theo yêu cầu trình bày (slide MSA + module so sánh đánh giá):
- Chấm 5 tiêu chí rút từ chính văn bản đánh giá thật: chất lượng, độ bền, thoải mái,
  đúng mô tả, đáng tiền. Mỗi tiêu chí chỉ chấm khi có đánh giá nhắc tới tiêu chí đó;
  không nhắc → điểm None ("chưa đủ căn cứ"), KHÔNG bịa điểm.
- Kèm số lượng đánh giá, tỷ lệ tích cực, điểm tin cậy theo lượng đánh giá
  (confidence = n / (n + 10)) và điểm tổng có co rút về trung bình (Bayesian shrinkage)
  để sản phẩm ít đánh giá không thắng ảo nhờ vài đánh giá 5 sao.
- Xếp hạng "tốt nhất tổng thể": điểm tiêu chí có trọng số × tin cậy.
- Xếp hạng "phù hợp nhất": trọng số tiêu chí suy từ nhu cầu văn bản của người dùng
  (vd "đi bộ nhiều, êm chân" → tăng trọng số thoải mái + độ bền) + khớp từ khoá nhu cầu
  trong đánh giá. Không nêu nhu cầu → phù hợp nhất = tốt nhất tổng thể.
- Mọi điểm đều kèm trích dẫn đánh giá làm bằng chứng (review_id + đoạn trích).
- Sản phẩm không có đánh giá: insufficient=True, không xếp hạng, nói rõ chưa đủ căn cứ.
- Ba loại bằng chứng (v9): đánh giá thật nguồn công khai của chính sản phẩm và
  đánh giá do người dùng hệ thống viết có trọng số 1,0; đánh giá tham chiếu
  cùng loại trọng số 0,35 trong mọi trung bình/co rút. Độ tin cậy kết hợp hai
  nguồn độc lập: 1 - (1 - tin_cậy_riêng)(1 - tin_cậy_tham_chiếu), trong đó
  tin_cậy_riêng = n_riêng/(n_riêng+10) (n_riêng gồm cả đánh giá người dùng
  viết) và tin_cậy_tham_chiếu = min(n_tham_chiếu/(n_tham_chiếu+10), 0,35).
  Chỉ tham chiếu -> trần 0,35 như cũ; có thêm đánh giá người dùng thật viết
  cho chính sản phẩm thì tin cậy tăng dần theo lượng bằng chứng riêng, không
  còn bị trần tham chiếu một cách máy móc. Chi tiết: docs/USER_REVIEWS.md.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any, Iterable

from .textnorm import normalize as _vn_normalize

ASPECTS: dict[str, dict[str, Any]] = {
    "quality": {"label": "Chất lượng", "keywords": [
        "chất lượng", "chất liệu", "vải", "da thật", "đường may", "may", "gia công", "hoàn thiện",
        "quality", "material", "fabric", "stitching"]},
    "durability": {"label": "Độ bền", "keywords": [
        "bền", "độ bền", "dùng lâu", "mấy tháng", "không hỏng", "không rách", "chắc chắn", "chắc",
        "durable", "long lasting", "sturdy"]},
    "comfort": {"label": "Thoải mái", "keywords": [
        "thoải mái", "êm", "êm chân", "mềm", "nhẹ", "dễ chịu", "không đau", "ôm chân", "vừa chân",
        "comfortable", "soft", "lightweight", "cushion"]},
    "as_described": {"label": "Đúng mô tả", "keywords": [
        "đúng mô tả", "giống hình", "như hình", "đúng màu", "đúng size", "chuẩn size", "y hình",
        "as described", "true to size", "same as picture"]},
    "value": {"label": "Đáng tiền", "keywords": [
        "đáng tiền", "giá tốt", "giá rẻ", "hợp lý", "xứng đáng", "giá cả", "rẻ",
        "value", "worth", "affordable", "good price"]},
}
DEFAULT_WEIGHTS = {"quality": 0.30, "durability": 0.20, "comfort": 0.25,
                   "as_described": 0.10, "value": 0.15}

POSITIVE = ["tốt", "đẹp", "ưng", "hài lòng", "thích", "tuyệt", "xuất sắc", "ổn", "ngon",
            "chất lượng", "bền", "êm", "mềm", "nhẹ", "thoải mái", "đáng tiền", "đúng mô tả",
            "giống hình", "chắc chắn", "good", "great", "excellent", "comfortable", "durable"]
NEGATIVE = ["kém", "tệ", "thất vọng", "không tốt", "hỏng", "rách", "đau", "cứng", "nặng",
            "không giống", "sai màu", "sai size", "không đáng", "đắt", "xấu", "lỗi",
            "poor", "bad", "broken", "uncomfortable", "disappointed"]
NEGATION = ["không", "chưa", "chẳng", "not", "no "]

NEED_ASPECT_HINTS: list[tuple[list[str], str, float]] = [
    (["đi bộ", "đi lại", "đứng lâu", "êm chân", "êm", "thoải mái", "chạy", "thể thao", "tập"], "comfort", 2.0),
    (["bền", "dùng lâu", "lâu dài", "chắc"], "durability", 2.0),
    (["chất lượng", "chất liệu", "đẹp", "sang"], "quality", 1.8),
    (["đúng hình", "giống hình", "đúng mô tả", "đúng màu", "đúng size"], "as_described", 2.0),
    (["rẻ", "đáng tiền", "tiết kiệm", "giá tốt", "ngân sách"], "value", 2.0),
]
PRIOR_MEAN = 3.5      # điểm tiên nghiệm khi ít đánh giá (thang 5)
PRIOR_WEIGHT = 10.0   # số đánh giá giả định của tiên nghiệm
REFERENCE_WEIGHT = 0.35  # trọng số bằng chứng tham chiếu cùng loại (riêng/người dùng = 1,0)
REFERENCE_CONFIDENCE_CAP = 0.35


def _evidence_weight(review: dict) -> float:
    """Trọng số bằng chứng: riêng của sản phẩm (nguồn công khai hoặc người
    dùng hệ thống viết) = 1,0; tham chiếu cùng loại = 0,35."""
    return REFERENCE_WEIGHT if review.get("kind") == "reference_same_category" else 1.0


def combined_confidence(n_own: int, n_reference: int) -> float:
    """Độ tin cậy kết hợp bằng chứng riêng + tham chiếu (xem docstring module).

    n_own gồm đánh giá thật nguồn công khai và đánh giá người dùng viết."""
    conf_own = n_own / (n_own + PRIOR_WEIGHT) if n_own else 0.0
    conf_ref = (min(n_reference / (n_reference + PRIOR_WEIGHT),
                    REFERENCE_CONFIDENCE_CAP) if n_reference else 0.0)
    return 1.0 - (1.0 - conf_own) * (1.0 - conf_ref)


@lru_cache(maxsize=8192)
def _norm(text: str) -> str:
    """Không dấu hai phía: nhu cầu/đánh giá gõ không dấu vẫn khớp từ khoá.

    Cache (v12): cùng văn bản đánh giá được chuẩn hoá lặp lại ở mọi lượt
    so sánh của mọi phiên; cache theo nội dung cắt phần việc lặp này."""
    return _vn_normalize(text or "", expand_teencode=False)


def _word_re(phrase: str) -> re.Pattern:
    return re.compile(rf"(?<!\w){re.escape(phrase)}(?!\w)")


def _contains_norm(norm_text: str, norm_phrase: str) -> bool:
    return _word_re(norm_phrase).search(norm_text) is not None


_POS_N = [_norm(w) for w in POSITIVE]
_NEG_N = [_norm(w) for w in NEGATIVE]
_NEGATION_N = [_norm(w).strip() for w in NEGATION]
# Mẫu regex biên dịch một lần (v12): trước đây re.search biên dịch lại mỗi
# từ khoá x mỗi đánh giá x mỗi lượt so sánh — nút thắt CPU khi đông người.
_POS_RE = [_word_re(w) for w in _POS_N]
_NEG_RE = [_word_re(w) for w in _NEG_N]
_NEGATION_RE = [_word_re(n) for n in _NEGATION_N if n]
_ASPECT_KW_N = {k: [_norm(kw) for kw in v["keywords"]] for k, v in ASPECTS.items()}
_ASPECT_KW_RE = {k: [_word_re(kw) for kw in v] for k, v in _ASPECT_KW_N.items()}
_CLAUSE_RE = re.compile(r"[.!?;,\n]|\bnhung\b|\btuy nhien\b|\bhowever\b|\bbut\b")


@lru_cache(maxsize=8192)
def _sentiment(text: str) -> float:
    """Điểm cảm xúc -1..1 của một đoạn văn bản từ từ khoá, có xét phủ định đứng trước."""
    t = _norm(text)
    score, hits = 0.0, 0
    for patterns, sign in ((_POS_RE, 1), (_NEG_RE, -1)):
        for pat in patterns:
            for m in pat.finditer(t):
                window = t[max(0, m.start() - 14):m.start()]
                negated = any(p.search(window) for p in _NEGATION_RE)
                score += -sign if negated else sign
                hits += 1
    return max(-1.0, min(1.0, score / hits)) if hits else 0.0


@lru_cache(maxsize=8192)
def _aspect_sentiment(text: str, aspect_key: str) -> float:
    """Cảm xúc RIÊNG của một tiêu chí: chỉ xét mệnh đề chứa từ khoá tiêu chí đó.

    Trước đây điểm tiêu chí lấy rating chung của đánh giá nên 93% đánh giá 5 sao
    làm mọi tiêu chí đều 5,0 và sản phẩm không phân biệt được tốt-xấu. Nay cảm xúc
    của đúng mệnh đề nhắc tiêu chí (vd "êm chân nhưng nhanh hỏng": thoải mái dương,
    độ bền âm) là thành phần chính của điểm."""
    pats = _ASPECT_KW_RE[aspect_key]
    clauses = _CLAUSE_RE.split(_norm(text))
    relevant = [c for c in clauses if any(p.search(c) for p in pats)]
    if not relevant:
        return 0.0
    vals = [_sentiment(c) for c in relevant]
    return sum(vals) / len(vals)


def _review_rating(review: dict) -> float | None:
    r = review.get("rating")
    try:
        r = float(r)
    except (TypeError, ValueError):
        return None
    return r if 1.0 <= r <= 5.0 else None


def score_product(product: dict) -> dict:
    """Chấm một sản phẩm từ danh sách đánh giá của nó. Không đánh giá → insufficient."""
    reviews = [r for r in (product.get("reviews") or []) if (r.get("text") or "").strip()]
    pid = product.get("product_id")
    n_ref = sum(1 for r in reviews if r.get("kind") == "reference_same_category")
    n_user = sum(1 for r in reviews if r.get("kind") == "user")
    n_public = len(reviews) - n_ref - n_user
    # Bằng chứng riêng của chính sản phẩm = nguồn công khai + người dùng viết.
    n_own = n_public + n_user
    evidence_weight = round(sum(_evidence_weight(r) for r in reviews), 3)
    base = {"product_id": pid, "title": product.get("title"), "n_reviews": len(reviews),
            "n_own_reviews": n_own, "n_public_reviews": n_public,
            "n_user_reviews": n_user, "n_reference_reviews": n_ref,
            "evidence_weight": evidence_weight,
            "reference_only": bool(reviews) and n_ref == len(reviews),
            "insufficient": not reviews}
    if not reviews:
        return {**base, "aspects": {k: {"label": v["label"], "score": None, "n_mentions": 0,
                                        "evidence": []} for k, v in ASPECTS.items()},
                "positive_ratio": None, "mean_rating": None, "confidence": 0.0,
                "overall_score": None, "adjusted_score": None,
                "note": "Chưa có đánh giá — chưa đủ căn cứ để chấm điểm."}
    ratings = [r for r in (_review_rating(rv) for rv in reviews) if r is not None]
    sentiments = [_sentiment(rv["text"]) for rv in reviews]
    weights = [_evidence_weight(rv) for rv in reviews]
    positive_w = sum(w for rv, s, w in zip(reviews, sentiments, weights)
                     if (_review_rating(rv) or 0) >= 4
                     or ((_review_rating(rv) is None) and s > 0))
    aspects: dict[str, dict] = {}
    for key, spec in ASPECTS.items():
        kw_pats = _ASPECT_KW_RE[key]
        vals, val_weights, evidence = [], [], []
        for rv in reviews:
            t = _norm(rv["text"])
            if any(p.search(t) for p in kw_pats):
                rating = _review_rating(rv)
                # Điểm tiêu chí = cảm xúc riêng của mệnh đề nhắc tiêu chí (trọng số chính)
                # trộn rating chung; co rút về 3,5 theo số lần nhắc ở dưới để ít nhắc
                # không thắng ảo. Phân biệt được sản phẩm tốt-xấu dù rating đều 5 sao.
                sentiment_score = 3.0 + 2.0 * _aspect_sentiment(rv["text"], key)
                vals.append(0.55 * sentiment_score + 0.45 * rating if rating is not None
                            else sentiment_score)
                val_weights.append(_evidence_weight(rv))
                if len(evidence) < 20:
                    # Bằng chứng mang nguyên văn đầy đủ + nhãn/nguồn để bấm mở
                    # xem được; "quote" cắt ngắn giữ cho tương thích cũ.
                    from .review_view import normalize_review
                    evidence.append({**normalize_review(
                        rv, product_id=pid, title=product.get("title")),
                        "quote": rv["text"].strip()[:200]})
        if vals:
            m = len(vals)
            m_eff = sum(val_weights)  # lần nhắc tham chiếu tính 0,35 bằng chứng
            wmean = sum(v * w for v, w in zip(vals, val_weights)) / m_eff
            shrunk = (wmean * m_eff + PRIOR_MEAN * 3.0) / (m_eff + 3.0)
            aspects[key] = {"label": spec["label"], "score": round(shrunk, 2),
                            "raw_score": round(wmean, 2),
                            "n_mentions": m, "evidence": evidence}
        else:
            aspects[key] = {"label": spec["label"], "score": None, "raw_score": None,
                            "n_mentions": 0, "evidence": []}
    scored = {k: v["score"] for k, v in aspects.items() if v["score"] is not None}
    if scored:
        wsum = sum(DEFAULT_WEIGHTS[k] for k in scored)
        overall = sum(scored[k] * DEFAULT_WEIGHTS[k] for k in scored) / wsum
    elif ratings:
        rated = [(r, w) for r, w in zip((_review_rating(rv) for rv in reviews), weights)
                 if r is not None]
        overall = sum(r * w for r, w in rated) / sum(w for _, w in rated)
    else:
        overall = 3.0 + 2.0 * (sum(s * w for s, w in zip(sentiments, weights))
                               / sum(weights))
    # Co rút và tin cậy theo lượng bằng chứng hiệu dụng: tham chiếu tính 0,35,
    # đánh giá người dùng viết cho chính sản phẩm tính đủ 1,0 như đánh giá thật.
    n_eff = sum(weights)
    confidence = combined_confidence(n_own, n_ref)
    adjusted = (overall * n_eff + PRIOR_MEAN * PRIOR_WEIGHT) / (n_eff + PRIOR_WEIGHT)
    if base["reference_only"]:
        note = ("Điểm dựa trên đánh giá tham chiếu cùng loại từ nguồn công khai "
                "(không phải đánh giá của chính sản phẩm này); độ tin cậy bị "
                "giới hạn tối đa 0,35.")
    elif n_user and n_ref:
        note = (f"Điểm gồm {n_user} đánh giá do người dùng hệ thống viết cho chính "
                f"sản phẩm này (trọng số đầy đủ) và {n_ref} đánh giá tham chiếu "
                "cùng loại (trọng số 0,35); độ tin cậy tăng theo lượng đánh giá riêng.")
    elif n_user:
        note = (f"Điểm gồm {n_user} đánh giá do người dùng hệ thống viết cho "
                "chính sản phẩm này.")
    else:
        note = None
    rated_w = [(r, w) for r, w in zip((_review_rating(rv) for rv in reviews), weights)
               if r is not None]
    return {**base, "aspects": aspects,
            "positive_ratio": round(positive_w / n_eff, 3),
            "mean_rating": (round(sum(r * w for r, w in rated_w)
                                  / sum(w for _, w in rated_w), 2) if rated_w else None),
            "confidence": round(confidence, 3),
            "overall_score": round(overall, 2), "adjusted_score": round(adjusted, 2),
            "note": note}


def need_weights(needs: str | None) -> dict[str, float]:
    """Trọng số tiêu chí theo nhu cầu văn bản; không nêu nhu cầu → trọng số mặc định."""
    weights = dict(DEFAULT_WEIGHTS)
    t = _norm(needs or "")
    for hints, aspect, boost in NEED_ASPECT_HINTS:
        if any(_contains_norm(t, _norm(h)) for h in hints):
            weights[aspect] *= boost
    total = sum(weights.values())
    return {k: round(v / total, 4) for k, v in weights.items()}


def _fit_score(scored: dict, weights: dict[str, float], needs: str | None,
               reviews: Iterable[dict]) -> float | None:
    if scored["insufficient"]:
        return None
    vals = {k: v["score"] for k, v in scored["aspects"].items() if v["score"] is not None}
    if vals:
        wsum = sum(weights[k] for k in vals)
        base = sum(vals[k] * weights[k] for k in vals) / wsum
    else:
        base = scored["overall_score"]
    n = scored.get("evidence_weight", scored["n_reviews"])
    fit = (base * n + PRIOR_MEAN * PRIOR_WEIGHT) / (n + PRIOR_WEIGHT)
    if needs:
        words = [w for w in re.findall(r"[a-z]{3,}", _norm(needs))]
        text_all = " ".join(_norm(r.get("text") or "") for r in reviews)
        if words:
            matched = sum(1 for w in set(words) if _contains_norm(text_all, w))
            fit += 0.3 * matched / len(set(words))  # thưởng nhỏ khi đánh giá nhắc đúng nhu cầu
    return round(fit, 2)


def compare_reviews(products: list[dict], needs: str | None = None, gateway=None) -> dict:
    """So sánh 2–5 sản phẩm theo đánh giá.

    products: [{product_id, title, reviews: [{review_id, rating, text}]}].
    Trả bảng điểm từng tiêu chí + bằng chứng, xếp hạng tốt nhất tổng thể và phù hợp nhất,
    kết luận giải thích (luật; nếu có gateway thì nhờ LLM diễn giải trên đúng số liệu này,
    mock khi không có key — LLM không được thêm số ngoài bảng).
    """
    ids = [p.get("product_id") for p in products]
    if not 2 <= len(set(ids)) <= 5:
        raise ValueError("Cần chọn từ 2 đến 5 sản phẩm khác nhau để so sánh đánh giá.")
    weights = need_weights(needs)
    rows = []
    for p in products:
        s = score_product(p)
        s["fit_score"] = _fit_score(s, weights, needs, p.get("reviews") or [])
        rows.append(s)
    ranked = [r for r in rows if not r["insufficient"]]
    best_overall = max(ranked, key=lambda r: (r["adjusted_score"], r["confidence"])) if ranked else None
    best_fit = max(ranked, key=lambda r: (r["fit_score"], r["confidence"])) if ranked else None
    conclusion = _conclusion(rows, best_overall, best_fit, needs)
    source = "internal"
    if gateway is not None and ranked and not getattr(gateway, "mock", False):
        res = gateway.generate(_llm_prompt(rows, best_overall, best_fit, needs), temperature=0)
        if res.get("source") != "fallback" and (res.get("answer") or "").strip():
            conclusion, source = res["answer"].strip(), res.get("source", "gemini")
    return {"needs": needs, "weights": weights, "products": rows,
            "best_overall": best_overall["product_id"] if best_overall else None,
            "best_fit": best_fit["product_id"] if best_fit else None,
            "conclusion": conclusion, "source": source}


def _conclusion(rows, best_overall, best_fit, needs) -> str:
    if not best_overall:
        return ("Chưa đủ căn cứ để so sánh: các sản phẩm được chọn chưa có đánh giá. "
                "Hệ thống không bịa điểm khi thiếu đánh giá.")
    _ref = (" (đánh giá tham chiếu cùng loại, không phải của chính sản phẩm)"
            if best_overall.get("reference_only") else
            (f" (gồm {best_overall['n_user_reviews']} đánh giá do người dùng hệ thống viết)"
             if best_overall.get("n_user_reviews") else ""))
    parts = [f"Tốt nhất tổng thể: {best_overall['title']} ({best_overall['product_id']}) — "
             f"điểm điều chỉnh {best_overall['adjusted_score']}/5 từ {best_overall['n_reviews']} đánh giá{_ref}, "
             f"tỷ lệ tích cực {int(best_overall['positive_ratio'] * 100)}%, "
             f"độ tin cậy {best_overall['confidence']}."]
    if needs and best_fit:
        if best_fit["product_id"] == best_overall["product_id"]:
            parts.append(f"Với nhu cầu \"{needs}\", đây cũng là sản phẩm phù hợp nhất "
                         f"(điểm phù hợp {best_fit['fit_score']}/5).")
        else:
            parts.append(f"Phù hợp nhất với nhu cầu \"{needs}\": {best_fit['title']} "
                         f"({best_fit['product_id']}) — điểm phù hợp {best_fit['fit_score']}/5.")
    lacking = [r["title"] for r in rows if r["insufficient"]]
    if lacking:
        parts.append("Chưa đủ căn cứ chấm điểm (chưa có đánh giá): " + ", ".join(str(x) for x in lacking) + ".")
    return " ".join(parts)


def _llm_prompt(rows, best_overall, best_fit, needs) -> str:
    lines = []
    for r in rows:
        if r["insufficient"]:
            lines.append(f"- {r['product_id']} {r['title']}: chưa có đánh giá")
            continue
        asp = ", ".join(f"{v['label']}={v['score']}" for v in r["aspects"].values() if v["score"] is not None)
        lines.append(f"- {r['product_id']} {r['title']}: điểm điều chỉnh {r['adjusted_score']}/5, "
                     f"{r['n_reviews']} đánh giá, tích cực {int(r['positive_ratio'] * 100)}%, {asp}")
    return ("Bạn là trợ lý mua sắm. Dưới đây là BẢNG ĐIỂM so sánh đánh giá đã tính từ dữ liệu thật. "
            "Chỉ được dùng số liệu trong bảng, không thêm thuộc tính hay con số nào khác. "
            "Viết tối đa 4 câu tiếng Việt: sản phẩm tốt nhất tổng thể, sản phẩm phù hợp nhất với nhu cầu "
            "(nếu có nhu cầu) và lý do dựa trên điểm tiêu chí.\n"
            f"NHU CẦU: {needs or '(không nêu)'}\nBẢNG ĐIỂM:\n" + "\n".join(lines) +
            f"\nTỐT NHẤT TỔNG THỂ (theo luật): {best_overall['product_id']}"
            + (f"\nPHÙ HỢP NHẤT (theo luật): {best_fit['product_id']}" if best_fit else ""))
