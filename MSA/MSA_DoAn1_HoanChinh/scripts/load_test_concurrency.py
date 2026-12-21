# repo: scripts/load_test_concurrency.py
"""Đo tải đồng thời MSA (v12): N người thao tác cùng giây trên dữ liệu thật.

Mỗi người: tìm chữ + hỏi đáp + so sánh + viết đánh giá (kho TẠM riêng,
không ghi vào kho đánh giá của nhóm). Hai kịch bản:
- same: mọi người cùng câu hỏi mẫu (cache dùng chung phát huy).
- varied: mỗi người một câu khác nhau (cache ít trúng, đo sức CPU thật).

Chạy: MSA_SHARED_DATA=runtime/shared_data MSA_DINOV2_PATH=runtime/dinov2-small \
      MSA_LLM_MOCK=1 MSA_QA_BACKEND=chroma python scripts/load_test_concurrency.py
"""
from __future__ import annotations

import os
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))


def pct(vals, q):
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(q * len(s)))] * 1000)


def main():
    from msa.api.main import _default_catalog
    from msa.api.text_search import TextSearcher, parse_filters_vi
    from msa.perf_cache import SharedCache, norm_key
    from msa.real_data import load_full_catalog
    from msa.reference_reviews import answer_from_reviews
    from msa.review_compare import compare_reviews
    from msa.user_reviews import UserReviewStore, merge_user_reviews

    path, _ = _default_catalog()
    catalog, _ = load_full_catalog(path)
    searcher = TextSearcher(catalog)
    reviews_by_id = {pid: (r or []) for pid, r in zip(catalog.product_id, catalog.reviews)}
    titles = dict(zip(catalog.product_id, catalog.title))
    own = {pid: sum(1 for r in revs if r.get("kind") != "reference_same_category")
           for pid, revs in reviews_by_id.items()}
    ref_ids = [p for p in catalog.product_id if own[p] == 0][:50]
    tmp = tempfile.mkdtemp(prefix="msa-load-")
    store = UserReviewStore(Path(tmp) / "load.sqlite3")
    cache = SharedCache()

    def product(pid):
        return {"product_id": pid, "title": titles[pid],
                "reviews": merge_user_reviews(reviews_by_id.get(pid, []),
                                              store.list_reviews(str(pid)))}

    queries_same = "Tìm giày sneaker đen đi bộ"
    queries_varied = [
        "áo thun trắng nữ", "giày sneaker đen", "áo len đỏ", "quần jean xanh nam",
        "mũ lưỡi trai đen", "túi xách nữ", "áo khoác đen", "váy hoa nữ",
        "giày chạy bộ êm chân", "áo sơ mi trắng nam", "dép sandal nữ",
        "áo hoodie đen", "quần short nam", "đồng hồ nam", "kính mát nữ",
        "ba lô đen", "áo polo xanh", "giày cao gót đỏ", "nón kết trắng",
        "áo thun dài tay",
    ]

    def run(n, mode):
        lat = {"search": [], "qa": [], "compare": [], "write": []}
        errors = []
        barrier = threading.Barrier(n)

        def user(i):
            q = queries_same if mode == "same" else queries_varied[i % len(queries_varied)]
            pid = ref_ids[i % len(ref_ids)]
            try:
                barrier.wait()
                t = time.perf_counter()
                cache.get_or_compute(norm_key("search", q), lambda: searcher.search_with_notes(
                    q, k=9, filters=parse_filters_vi(q)))
                lat["search"].append(time.perf_counter() - t)
                t = time.perf_counter()
                cache.get_or_compute(
                    norm_key("qa", pid, "chất lượng thế nào", store.version()),
                    lambda: answer_from_reviews("chất lượng thế nào", product(pid)))
                lat["qa"].append(time.perf_counter() - t)
                ids = tuple(ref_ids[(i + j) % len(ref_ids)] for j in range(3))
                t = time.perf_counter()
                cache.get_or_compute(
                    norm_key("compare", ids, "êm chân bền", store.version()),
                    lambda: compare_reviews([product(x) for x in ids], needs="êm chân bền"))
                lat["compare"].append(time.perf_counter() - t)
                t = time.perf_counter()
                store.add_review(pid, 5, f"Đánh giá tải {mode} {n} người dùng {i} êm bền tốt.",
                                 session_key=f"load-{mode}-{n}-{i}")
                lat["write"].append(time.perf_counter() - t)
            except Exception as e:  # noqa: BLE001
                errors.append(repr(e))

        threads = [threading.Thread(target=user, args=(i,)) for i in range(n)]
        t0 = time.perf_counter()
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wall = time.perf_counter() - t0
        print(f"[{mode}] n={n} wall={wall:.2f}s errors={len(errors)} "
              + " ".join(f"{k}: med={pct(v, .5)}ms p95={pct(v, .95)}ms max={pct(v, 1.0)}ms"
                         for k, v in lat.items()))
        if errors:
            print("  errors:", errors[:3])

    for mode in ("same", "varied"):
        for n in (5, 10, 20, 40, 80):
            run(n, mode)
    print("cache:", cache.stats())
    print("reviews written (temp):", store.total_visible())


if __name__ == "__main__":
    main()
