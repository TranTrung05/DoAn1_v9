"""Dựng pool đánh giá tham chiếu thật từ nguồn công khai -> runtime/shared_data/reference_reviews.jsonl.

Nguồn:
1. ViMRHP (tiếng Việt, Shopee) — CC BY-NC-ND 4.0, học thuật.
   Đọc từ runtime/shared_data/vimrhp_fashion_products.jsonl đã tái tạo.
2. Amazon Reviews 2023, Amazon_Fashion (McAuley Lab, UCSD) — phát hành cho nghiên cứu,
   maintainer không gán license; dùng học thuật/đồ án, ghi nguồn, không thương mại hoá.
   Tải 6 lát cắt rải đều trong file review (mỗi lát 8 MB) thay vì cả file 1 GB.

Phân loại theo nhóm hàng bằng từ khoá trong tiêu đề + nội dung đánh giá.
Chạy: python scripts/build_reference_reviews.py [--amazon-dir /tmp/amz]
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "runtime" / "shared_data"
OUT = SHARED / "reference_reviews.jsonl"
AMAZON_URL = ("https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023/"
              "resolve/main/raw/review_categories/Amazon_Fashion.jsonl")
OFFSETS = [0, 175_000_000, 350_000_000, 525_000_000, 700_000_000, 875_000_000]
SLICE = 8_000_000
CAP_PER_TYPE_SOURCE = 2500

CATEGORY_KEYWORDS = {
    "footwear": ["shoe", "sneaker", "sandal", "boot", "heel", "loafer", "slipper", "footwear"],
    "headwear": ["cap", "hat", "beanie", "visor"],
    "accessory": ["handbag", "bag", "backpack", "belt", "sunglasses", "wallet", "watch", "purse", "tote"],
    "clothing": ["shirt", "dress", "jeans", "pants", "jacket", "top", "skirt", "shorts",
                 "trousers", "kurta", "t-shirt", "blouse", "sweater"],
}
VIMRHP_TYPE = {"GiayDepNam": "footwear", "GiayDepNu": "footwear",
               "ThoiTrangNam": "clothing", "ThoiTrangNu": "clothing",
               "PhuKienNu": "accessory", "DongHo": "accessory"}


def classify(text: str) -> str | None:
    t = " " + (text or "").lower() + " "
    hits = {k: sum(1 for w in ws if re.search(r"\b" + re.escape(w) + r"s?\b", t))
            for k, ws in CATEGORY_KEYWORDS.items()}
    best = max(hits, key=hits.get)
    return best if hits[best] > 0 else None


def vimrhp_pool() -> list[dict]:
    path = SHARED / "vimrhp_fashion_products.jsonl"
    out, seen = [], set()
    if not path.exists():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        p = json.loads(line)
        ptype = VIMRHP_TYPE.get(p.get("vimrhp_subcategory") or p.get("sub_category") or p.get("category"))
        if not ptype:
            continue
        for rv in p.get("reviews") or []:
            text = (rv.get("text") or "").strip()
            if not 40 <= len(text) <= 1200:
                continue
            key = text[:120].lower()
            if key in seen:
                continue
            seen.add(key)
            out.append({"review_id": str(rv.get("review_id") or rv.get("comment_id")), "text": text,
                        "rating": rv.get("rating"), "product_type": ptype,
                        "source": "vimrhp", "kind": "reference_same_category"})
    return out


def amazon_pool(workdir: Path) -> list[dict]:
    workdir.mkdir(parents=True, exist_ok=True)
    files = []
    for off in OFFSETS:
        f = workdir / f"rev_{off}.jsonl"
        if not f.exists() or f.stat().st_size < SLICE // 2:
            subprocess.run(["curl", "-sL", "-r", f"{off}-{off + SLICE}", AMAZON_URL,
                            "-o", str(f)], check=True)
        files.append(f)
    out, seen, counts = [], set(), Counter()
    for f in files:
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            text = (r.get("text") or "").strip()
            if not 60 <= len(text) <= 1200:
                continue
            key = text[:120].lower()
            if key in seen:
                continue
            ptype = classify((r.get("title") or "") + " " + text)
            if not ptype or counts[ptype] >= CAP_PER_TYPE_SOURCE:
                continue
            seen.add(key)
            counts[ptype] += 1
            out.append({"review_id": f"{r.get('parent_asin')}-{r.get('timestamp')}",
                        "text": text, "rating": r.get("rating"), "product_type": ptype,
                        "source": "amazon_reviews_2023", "kind": "reference_same_category"})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--amazon-dir", default="/tmp/amz")
    args = ap.parse_args()
    pool = vimrhp_pool() + amazon_pool(Path(args.amazon_dir))
    # Giới hạn ViMRHP mỗi nhóm để pool gọn (đánh giá gốc vẫn nằm ở sản phẩm ViMRHP)
    capped, counts = [], Counter()
    for rv in pool:
        key = (rv["product_type"], rv["source"])
        if counts[key] >= CAP_PER_TYPE_SOURCE:
            continue
        counts[key] += 1
        capped.append(rv)
    SHARED.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in capped) + "\n",
                   encoding="utf-8")
    print(f"pool={len(capped)} -> {OUT} ({OUT.stat().st_size / 1e6:.1f} MB)")
    print(Counter((r['product_type'], r['source']) for r in capped))


if __name__ == "__main__":
    main()
