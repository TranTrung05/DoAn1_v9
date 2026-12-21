# repo: src/msa/real_data.py
"""Gộp catalog sản phẩm FPI với sản phẩm + đánh giá ViMRHP thành một catalog chạy hệ thống.

Bối cảnh dữ liệu thật (kiểm chứng 16/12/2026):
- Fashion Product Images: catalog 4.593 SP + ảnh, KHÔNG có đánh giá/giá/size.
- ViMRHP Fashion: 509 SP Shopee / 11.009 review tiếng Việt; bỏ 81 đồng hồ ngoài phạm vi
  → 428 SP / 9.403 review (9.317 sau khử trùng) — đây là nguồn đánh giá thật cho
  hỏi đáp ChromaDB và so sánh đánh giá.
Hai nguồn là hai tập sản phẩm khác nhau (không khớp mã), nên catalog gộp giữ cả hai:
SP FPI phục vụ tìm ảnh/chữ/so sánh thuộc tính, SP ViMRHP phục vụ hỏi đáp + so sánh đánh giá.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path

import pandas as pd

from .rag.data import SUB2TYPE, EXCLUDED_SUBS


def vimrhp_rows(jsonl_path: str | Path) -> list[dict]:
    """Đọc vimrhp_fashion_products.jsonl → các dòng catalog cùng schema với catalog FPI."""
    rows = []
    with Path(jsonl_path).open(encoding="utf-8") as f:
        for line in f:
            p = json.loads(line)
            sub = p.get("vimrhp_subcategory")
            if sub in EXCLUDED_SUBS:
                continue
            seen, revs = set(), []
            for rv in p.get("reviews", []):
                rid = str(rv.get("comment_id"))
                if rid in seen or not (rv.get("text") or "").strip():
                    continue
                seen.add(rid)
                revs.append({"review_id": rid, "rating": rv.get("rating"), "text": rv["text"]})
            ratings = [r["rating"] for r in revs if isinstance(r.get("rating"), (int, float))]
            # Ảnh ViMRHP chưa tải local (zip 7,2 GB) nhưng jsonl có URL ảnh Shopee:
            # giữ lại để giao diện hiện ảnh qua CDN, thiếu URL thì UI hiện khung giữ chỗ.
            image_urls = p.get("image_urls") or []
            if isinstance(image_urls, str):
                try:
                    image_urls = ast.literal_eval(image_urls)
                except (ValueError, SyntaxError):
                    image_urls = []
            image_urls = [u for u in image_urls if isinstance(u, str) and u.startswith("http")]
            rows.append(dict(
                product_id=p["product_id"], title=p.get("title"), category=f"vimrhp/{sub}",
                brand=None, price=None, currency=None, colors=[], sizes=[],
                description=None, specs={"image_urls": image_urls}, image_paths=[],
                rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
                rating_count=len(revs), reviews=revs, source="vimrhp",
                source_url=p.get("source_url"), license="CC BY-NC-ND 4.0",
                product_type=SUB2TYPE.get(sub, "unknown"), sub_category=sub,
                gender="Unisex", size_system="none", view_type="studio",
                variant_id=None, language="vi"))
    return rows


def merge_vimrhp(catalog: pd.DataFrame, jsonl_path: str | Path) -> pd.DataFrame:
    """Catalog FPI + SP ViMRHP (nếu file tồn tại); không có file → giữ nguyên catalog."""
    path = Path(jsonl_path)
    if not path.exists():
        return catalog
    extra = pd.DataFrame(vimrhp_rows(path))
    if extra.empty:
        return catalog
    merged = pd.concat([catalog, extra], ignore_index=True)
    return merged.drop_duplicates(subset="product_id", keep="first").reset_index(drop=True)


def _catalog_cache_path(path: Path) -> Path:
    cache_dir = Path(os.environ.get("MSA_CACHE_DIR")
                     or Path(__file__).resolve().parents[2] / "runtime" / "cache")
    return cache_dir / "catalog_merged.pkl"


def _sources_fingerprint(path: Path) -> str:
    h = hashlib.sha1()
    for name in (path.name, "vimrhp_fashion_products.jsonl", "reference_reviews.jsonl"):
        f = path.parent / name
        h.update(name.encode())
        h.update(str(f.stat().st_size if f.exists() else -1).encode())
        h.update(str(int(f.stat().st_mtime) if f.exists() else -1).encode())
    return h.hexdigest()[:16]


def load_full_catalog(catalog_path: str | Path):
    """Catalog chạy hệ thống: FPI + ViMRHP + đánh giá tham chiếu thật cùng loại.

    Sản phẩm chưa có đánh giá riêng được gắn đánh giá tham chiếu từ nguồn công khai
    (ViMRHP + Amazon Reviews 2023) với nhãn kind/source rõ ràng — xem reference_reviews.py.
    Trả (catalog, stats_bổ_sung). Thiếu file pool -> stats rỗng, hệ thống chạy như cũ.
    Catalog gộp được cache ra đĩa theo vân tay file nguồn: khởi động lạnh đọc thẳng,
    nguồn đổi thì tự dựng lại.
    """
    from .data.converters import read_catalog
    from .reference_reviews import attach_reference_reviews, load_pool

    path = Path(catalog_path)
    cache_p = _catalog_cache_path(path)
    meta_p = cache_p.with_suffix(".json")
    fingerprint = _sources_fingerprint(path)
    try:
        if cache_p.exists() and meta_p.exists() and \
                json.loads(meta_p.read_text(encoding="utf-8")).get("fingerprint") == fingerprint:
            cached = pd.read_pickle(cache_p)
            return cached["catalog"], cached["stats"]
    except Exception:  # noqa: BLE001 - cache hỏng thì dựng lại từ nguồn
        pass
    merged = merge_vimrhp(read_catalog(path), path.parent / "vimrhp_fashion_products.jsonl")
    pool = load_pool(path.parent / "reference_reviews.jsonl")
    catalog, stats = attach_reference_reviews(merged, pool)
    try:
        cache_p.parent.mkdir(parents=True, exist_ok=True)
        pd.to_pickle({"catalog": catalog, "stats": stats}, cache_p)
        meta_p.write_text(json.dumps({"fingerprint": fingerprint}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return catalog, stats
