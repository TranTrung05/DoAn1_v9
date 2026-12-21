"""Test lớp hiểu ngôn ngữ v7: bộ 132 câu khách đa dạng + khe thông tin.

Bộ câu ở data/nlu_eval_cases.jsonl gồm câu vòng vo, thiếu chủ ngữ, không
dấu, teencode, sai chính tả nhẹ, tiếp nối ngữ cảnh, mơ hồ, ngoài phạm vi.
Đây là bộ hồi quy xây trong quá trình phát triển, không phải tập độc lập.
"""
from __future__ import annotations

import json
from pathlib import Path

from msa.nlu import analyze, extract_slots

ROOT = Path(__file__).resolve().parents[2]
CTX = {"last_results": ["a", "b", "c"], "current_product_id": "a"}


def _cases():
    return [json.loads(line) for line in
            (ROOT / "data" / "nlu_eval_cases.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_nlu_eval_set_at_least_100_cases_and_accuracy():
    cases = _cases()
    assert len(cases) >= 100
    assert any(c["text"] == "tôi muốn chọn mẫu áo trắng có cổ" for c in cases)
    ok = sum(analyze(c["text"], session=CTX if c.get("context") else {}).intent
             == c["intent"] for c in cases)
    assert ok / len(cases) >= 0.95, f"định tuyến {ok}/{len(cases)}"


def test_nlu_slots_original_sentence():
    a = analyze("tôi muốn chọn mẫu áo trắng có cổ")
    assert a.intent == "search"
    assert a.slots.product_type == "clothing"
    assert a.slots.colors == ["trắng"]
    assert "có cổ" in a.slots.styles
    assert "áo" in a.explanation and "trắng" in a.explanation


def test_nlu_indirect_and_context():
    assert analyze("có mẫu váy hoa nào không").intent == "search"
    assert analyze("cái thứ 2 có bền không?", session=CTX).intent == "qa"
    assert analyze("cái đó thì sao").intent == "clarify"  # chưa có SP nào
    assert analyze("thời tiết hôm nay thế nào?", session=CTX).intent == "ood"
    assert analyze("giayy den").intent == "search"  # sai chính tả nhẹ
    s = extract_slots("giay di bo em chan duoi 500 nghin")
    assert s.product_type == "footwear" and s.price_max == 500000
