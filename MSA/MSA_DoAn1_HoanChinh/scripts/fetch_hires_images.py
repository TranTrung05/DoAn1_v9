"""Tải ảnh độ phân giải cao cho catalog FPI từ Hugging Face Marqo/KAGL.

Bối cảnh: ảnh FPI (small) trong runtime/shared_data/fpi_images chỉ 60x80 px,
hiển thị trên thẻ sản phẩm rộng 150 px bị phóng 2,5 lần nên mờ. Marqo/KAGL
là cùng bộ ảnh Myntra ở độ phân giải gốc (thường 1080x1440 hoặc 1800x2400),
khớp theo item_ID. Script này chỉ tải đúng các sản phẩm trong catalog
(4.593 mã), thu nhỏ về chiều rộng tối đa 480 px (đủ nét cho thẻ 150 px trên
màn hình retina và xem ảnh lớn), lưu vào runtime/shared_data/fpi_images_hires/.

Chạy:  python scripts/fetch_hires_images.py [--limit N] [--workers 16]
Chạy lại được: ảnh đã có sẽ bỏ qua.

Lưu ý nguồn: Marqo/KAGL gắn thẻ MIT nhưng ghi rõ không sở hữu dữ liệu, ảnh
gốc của Myntra, license chưa xác minh như FPI small — chỉ dùng học thuật,
không phát hành lại ảnh.
"""
import argparse
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SHARED = Path(os.environ.get("MSA_SHARED_DATA") or ROOT / "runtime" / "shared_data")
OUT_DIR = SHARED / "fpi_images_hires"
ROWS_API = "https://datasets-server.huggingface.co/rows"
TOTAL_ROWS = 44434
PAGE = 100
MAX_WIDTH = 480


def wanted_ids() -> set:
    d = SHARED / "fpi_images"
    return {int(p.stem) for p in d.glob("*.jpg") if p.stem.isdigit()}


import threading
_local = threading.local()


def _session():
    # Session riêng từng luồng: dùng chung một Session cho nhiều luồng dễ
    # nghẽn pool kết nối qua proxy và mất trang âm thầm.
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
    return _local.session


def fetch_page(offset):
    for attempt in range(6):
        try:
            r = _session().get(ROWS_API, params={
                "dataset": "Marqo/KAGL", "config": "default", "split": "data",
                "offset": offset, "length": PAGE}, timeout=45)
            if r.status_code == 200:
                return r.json()["rows"]
        except requests.RequestException:
            pass
        time.sleep(3 * (attempt + 1))
    return []


def collect_urls(wanted, workers):
    """Quét toàn bộ trang rows API, giữ URL ảnh của các mã cần tải."""
    offsets = list(range(0, TOTAL_ROWS, PAGE))
    found = {}
    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {ex.submit(fetch_page, o): o for o in offsets}
        done = 0
        for fut in as_completed(futs):
            done += 1
            for entry in fut.result():
                row = entry["row"]
                iid = row.get("item_ID")
                if iid in wanted and row.get("image", {}).get("src"):
                    found[iid] = row["image"]["src"]
            if done % 50 == 0:
                print(f"  quét trang {done}/{len(offsets)}, đã khớp {len(found)} mã",
                      flush=True)
    return found


def download_one(iid, url):
    dest = OUT_DIR / f"{iid}.jpg"
    if dest.exists() and dest.stat().st_size > 0:
        return iid, "skip", None
    for attempt in range(4):
        try:
            r = _session().get(url, timeout=(10, 20),
                               headers={"Connection": "close"})
            if r.status_code != 200:
                raise requests.RequestException(f"HTTP {r.status_code}")
            im = Image.open(io.BytesIO(r.content)).convert("RGB")
            orig = im.size
            if im.width > MAX_WIDTH:
                im = im.resize((MAX_WIDTH, round(im.height * MAX_WIDTH / im.width)),
                               Image.LANCZOS)
            tmp = dest.with_suffix(".tmp.jpg")
            im.save(tmp, "JPEG", quality=82)
            tmp.replace(dest)
            return iid, "ok", orig
        except Exception:
            time.sleep(2 * (attempt + 1))
    return iid, "fail", None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="chỉ tải N mã đầu (thử)")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    wanted = wanted_ids()
    have = {int(p.stem) for p in OUT_DIR.glob("*.jpg")
            if p.stem.isdigit() and p.stat().st_size > 0}
    missing = wanted - have
    print(f"Cần ảnh nét cho {len(wanted)} sản phẩm FPI, đã có {len(have)}, "
          f"còn thiếu {len(missing)}")
    urls = collect_urls(missing, workers=6)
    print(f"Khớp được {len(urls)}/{len(missing)} mã còn thiếu trong Marqo/KAGL")
    items = sorted(urls.items())
    import random
    random.Random(16).shuffle(items)  # rải tải, tránh dồn một cụm asset chậm
    if args.limit:
        items = items[:args.limit]

    stats = {"ok": 0, "skip": 0, "fail": 0}
    orig_sizes = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        futs = [ex.submit(download_one, iid, url) for iid, url in items]
        for i, fut in enumerate(as_completed(futs), 1):
            _, status, orig = fut.result()
            stats[status] += 1
            if orig:
                orig_sizes.append(orig)
            if i % 250 == 0:
                print(f"  tải {i}/{len(items)} ok={stats['ok']} "
                      f"skip={stats['skip']} fail={stats['fail']} "
                      f"({round(time.time()-t0)}s)", flush=True)
    print(json.dumps({"stats": stats, "matched": len(urls), "wanted": len(wanted),
                      "seconds": round(time.time() - t0)}, ensure_ascii=False))
    if orig_sizes:
        from collections import Counter
        print("Kích thước gốc phổ biến:", Counter(orig_sizes).most_common(5))


if __name__ == "__main__":
    sys.exit(main())
