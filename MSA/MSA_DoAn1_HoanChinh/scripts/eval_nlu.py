# repo: scripts/eval_nlu.py
"""Đo lớp hiểu ngôn ngữ (msa.nlu) trên bộ câu khách tự xây data/nlu_eval_cases.jsonl.

Chạy từ thư mục dự án:  python scripts/eval_nlu.py
Báo độ chính xác định tuyến ý định, trích xuất khe, và liệt kê câu sai.
Lưu ý trung thực: bộ câu được xây trong quá trình phát triển (không phải
tập kiểm thử độc lập có người gán nhãn), nên số đo là kiểm chứng hồi quy,
không phải độ chính xác trên khách thật chưa từng thấy.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from msa.nlu import analyze  # noqa: E402

CTX = {"last_results": ["a", "b", "c"], "current_product_id": "a"}


def main() -> int:
    cases = [json.loads(line) for line in
             (ROOT / "data" / "nlu_eval_cases.jsonl").read_text(encoding="utf-8").splitlines()
             if line.strip()]
    ok = slot_ok = slot_tot = 0
    wrong = []
    per_intent: Counter = Counter()
    per_ok: Counter = Counter()
    for c in cases:
        a = analyze(c["text"], session=CTX if c.get("context") else {})
        per_intent[c["intent"]] += 1
        if a.intent == c["intent"]:
            ok += 1
            per_ok[c["intent"]] += 1
        else:
            wrong.append((c["text"], c["intent"], a.intent, a.scores))
        for k, v in (c.get("slots") or {}).items():
            slot_tot += 1
            got = getattr(a.slots, k)
            slot_ok += all(x in got for x in v) if isinstance(v, list) else got == v
    print(f"Bộ kiểm thử: {len(cases)} câu {dict(per_intent)}")
    print(f"Định tuyến ý định: {ok}/{len(cases)} = {ok / len(cases):.1%}")
    for intent in sorted(per_intent):
        print(f"  {intent}: {per_ok[intent]}/{per_intent[intent]}")
    print(f"Trích xuất khe (ca có nhãn khe): {slot_ok}/{slot_tot}")
    for text, want, got, scores in wrong:
        print(f"SAI: {text!r} mong {want} được {got} điểm {scores}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
