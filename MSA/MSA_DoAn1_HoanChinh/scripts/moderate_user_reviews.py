# repo: scripts/moderate_user_reviews.py
"""Quản trị đánh giá người dùng viết (v9) từ dòng lệnh, không cần giao diện.

  python scripts/moderate_user_reviews.py list [--limit 20]
  python scripts/moderate_user_reviews.py hide <review_id>
  python scripts/moderate_user_reviews.py show <review_id>

Ẩn là ẩn khỏi danh sách/so sánh/hỏi đáp ngay, không xóa cứng. Đường dẫn kho
theo MSA_USER_REVIEWS_DB hoặc runtime/user_reviews.sqlite3 mặc định.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from msa.user_reviews import UserReviewStore  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["list", "hide", "show"])
    ap.add_argument("review_id", nargs="?")
    ap.add_argument("--limit", type=int, default=20)
    args = ap.parse_args()
    store = UserReviewStore()
    if args.command == "list":
        rows = store.list_recent(limit=args.limit)
        if not rows:
            print("Chưa có đánh giá người dùng nào.")
        for r in rows:
            print(f"{r['review_id']} | {r['status']} | {r['rating']} sao | "
                  f"{r['product_id']} | {r.get('author') or 'ẩn danh'} | "
                  f"{r['created_at']} | {r['text'][:120]}")
        return 0
    if not args.review_id:
        ap.error(f"Lệnh {args.command} cần review_id (xem bằng lệnh list).")
    ok = (store.hide_review(args.review_id) if args.command == "hide"
          else store.unhide_review(args.review_id))
    print(("Đã ẩn " if args.command == "hide" else "Đã hiện lại ")
          + args.review_id if ok else f"Không tìm thấy {args.review_id}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
