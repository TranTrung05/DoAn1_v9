"""Hồi quy v16: đọc giá trong câu tiếng Việt.

Lỗi: từ v15 `_n()` dùng textnorm.normalize, tách "1,5tr" thành "1 5 trieu"
nên "từ 1,5tr" thành giá tối thiểu 1 đồng, "dưới 1.500.000đ" thành 1 đồng.
Giá nay đọc từ câu gốc (`parse_price_vi`), cả ở tìm kiếm lẫn chatbot (NLU).
"""
from __future__ import annotations

import pytest

from msa.api.text_search import parse_filters_vi, parse_price_vi
from msa.nlu import analyze, extract_slots
from msa.textnorm import normalize


@pytest.mark.parametrize("text, lo, hi", [
    ("giày nữ dưới 500k", None, 500_000),
    ("áo khoác nam từ 1,5tr", 1_500_000, None),
    ("áo từ 1.5 triệu", 1_500_000, None),
    ("túi dưới 1.500.000đ", None, 1_500_000),
    ("túi dưới 1,500,000 vnd", None, 1_500_000),
    ("giày tối đa 2tr5", None, 2_500_000),
    ("mũ không quá 300 nghìn", None, 300_000),
    ("kính trên 2 củ", 2_000_000, None),
    ("áo từ 200k đến dưới 500k", 200_000, 500_000),
    ("dưới 500000", None, 500_000),
    ("giay duoi 500 nghin", None, 500_000),   # câu đã chuẩn hoá vẫn đọc được
    ("túi xách màu đen", None, None),         # "tu" trong "túi" không phải "từ"
    ("áo size m tu do", None, None),
])
def test_parse_price_vi(text, lo, hi):
    assert parse_price_vi(text) == (lo, hi)


def test_parse_filters_vi_uses_raw_price():
    f = parse_filters_vi("áo khoác có mũ nam xanh navy từ 1,5tr")
    assert f.price_min == 1_500_000 and f.product_type == "clothing" and f.gender == "Men"


def test_chatbot_nlu_reads_decimal_price():
    s = extract_slots(normalize("giày dưới 1,5tr"), raw="giày dưới 1,5tr")
    assert s.price_max == 1_500_000
    a = analyze("tìm túi xách dưới 1.200.000đ")
    assert a.slots.price_max == 1_200_000
