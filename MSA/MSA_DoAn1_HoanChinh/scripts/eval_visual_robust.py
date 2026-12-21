# repo: scripts/eval_visual_robust.py
"""Đánh giá tìm ảnh dưới biến đổi mạnh (proxy cho ảnh đời thật).

Lấy mẫu ảnh catalog FPI, áp biến đổi mạnh hơn bộ eval instance hiện có:
xoay 15 độ, cắt 70% tâm, đổi sáng/tương phản, dán lên nền màu khác, và tổ hợp
cả bốn. Báo top-1/top-5 (sản phẩm gốc có trong kết quả không) theo từng biến đổi.

GIỚI HẠN TRUNG THỰC: đây vẫn là ảnh catalog biến đổi, CHƯA phải ảnh chụp đời thật
(ánh sáng, góc chụp, nền thật, sản phẩm đang mặc/cầm). Số đo chỉ để biết độ bền
tương đối của DINOv2-S, không thay bộ ảnh chụp thật vài chục tấm trước bảo vệ.

Chạy: MSA_DINOV2_PATH=runtime/dinov2-small python scripts/eval_visual_robust.py --n 60
"""
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def transforms(img, rng: random.Random):
    from PIL import Image, ImageEnhance
    w, h = img.size
    yield "xoay15", img.rotate(15, expand=False, fillcolor=(240, 240, 240))
    yield "cat70", img.crop((int(w * 0.15), int(h * 0.15), int(w * 0.85), int(h * 0.85)))
    yield "doi_sang", ImageEnhance.Brightness(
        ImageEnhance.Contrast(img).enhance(1.35)).enhance(0.72)
    bg = Image.new("RGB", (w, h), (rng.randint(120, 220), rng.randint(120, 220), rng.randint(120, 220)))
    small = img.resize((int(w * 0.62), int(h * 0.62)))
    bg.paste(small, (int(w * 0.19), int(h * 0.19)))
    yield "nen_khac", bg
    combo = img.rotate(-12, expand=False, fillcolor=(200, 210, 220))
    combo = combo.crop((int(w * 0.1), int(h * 0.1), int(w * 0.9), int(h * 0.9)))
    yield "to_hop", ImageEnhance.Brightness(combo).enhance(1.25)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()

    from PIL import Image

    from msa.paths import visual_index_dir
    from msa.search.visual import VisualSearcher

    searcher = VisualSearcher.load(visual_index_dir())
    meta = searcher.meta
    rng = random.Random(args.seed)
    rows = meta.sample(n=min(args.n, len(meta)), random_state=args.seed)
    stats: dict[str, list[int]] = {}
    for row in rows.itertuples():
        img_path = Path(row.image)
        if not img_path.exists():  # meta lưu đường dẫn tuyệt đối của máy build
            img_path = ROOT / "runtime" / "shared_data" / "fpi_images" / img_path.name
        if not img_path.exists():
            continue
        img = Image.open(img_path).convert("RGB")
        for name, timg in transforms(img, rng):
            hits = searcher.search(timg, k=5)
            ids = [h["product_id"] for h in hits]
            st = stats.setdefault(name, [0, 0, 0])
            st[0] += 1
            st[1] += bool(ids and ids[0] == row.product_id)
            st[2] += row.product_id in ids
    print(f"Bộ biến đổi mạnh trên {args.n} ảnh catalog (proxy, chưa phải ảnh chụp thật):")
    for name, (n, top1, top5) in stats.items():
        print(f"- {name}: n={n} top-1 {top1}/{n} ({top1/n:.1%}) top-5 {top5}/{n} ({top5/n:.1%})")


if __name__ == "__main__":
    main()
