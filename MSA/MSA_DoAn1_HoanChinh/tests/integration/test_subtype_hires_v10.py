"""Test hồi quy v10 (16/12/2026): hai lỗi thật Trung báo trên trình duyệt.

1. Ảnh sản phẩm mờ: ảnh FPI gốc 60x80 px hiển thị 150 px. Sửa bằng bản nét
   480 px trong fpi_images_hires (scripts/fetch_hires_images.py tải từ
   Marqo/KAGL, cùng bộ ảnh Myntra độ phân giải gốc), giao diện ưu tiên bản
   nét, bấm "Xem ảnh lớn" xem 480 px; chưa có bản nét thì hiển thị 90 px.
2. "Tôi muốn tìm áo len màu đỏ" bị hiểu thành "tìm áo đỏ" và trả áo polo đỏ:
   chất liệu/kiểu áo ("len") là khe subtype quan trọng, không được rơi khi
   nới lỏng; catalog có 39 Sweaters (6 đỏ) nhưng văn bản index thiếu từ khoá
   "áo len" nên không khớp được.
"""
from __future__ import annotations

import os
from pathlib import Path

import pandas as pd
import pytest

from msa.api.text_search import TextSearcher, parse_filters_vi
from msa.demo_data import demo_catalog
from msa.nlu import analyze

ROOT = Path(__file__).resolve().parents[2]
HIRES_DIR = ROOT / "runtime" / "shared_data" / "fpi_images_hires"


def _catalog_with_sweater_and_polo():
    base = demo_catalog().iloc[0].to_dict()
    rows = []
    for pid, title, article, color in [
        ("t_sweater_red", "Puma Men Solid Red Sweater", "Sweaters", "Red"),
        ("t_sweater_grey", "Proline Grey Sweater", "Sweaters", "Grey"),
        ("t_polo_red", "US Polo Men Red Polo Tshirt", "Tshirts", "Red"),
        ("t_shirt_red", "Highlander Men Red Shirt", "Shirts", "Red"),
        ("t_jacket_black", "ADIDAS Men Black Jacket", "Jackets", "Black"),
        ("t_jeans_blue", "Spykar Women Blue Jeans", "Jeans", "Blue"),
    ]:
        r = dict(base)
        r.update(product_id=pid, title=title, colors=[color],
                 product_type="clothing", sub_category="top",
                 category="clothing/top", gender="Men", reviews=[],
                 specs={"articleType": article, "usage": "Casual"},
                 image_paths=[f"fpi_images/{pid}.jpg"])
        rows.append(r)
    return pd.DataFrame(rows)


def test_nlu_keeps_subtype_slot_and_describes_it():
    a = analyze("Tôi muốn tìm áo len màu đỏ")
    assert a.intent == "search"
    assert a.slots.subtype == "len"
    assert a.slots.colors == ["đỏ"]
    assert "áo len đỏ" in a.explanation
    for q, subtype in [("áo khoác đen", "khoác"), ("quần jean xanh", "jean"),
                       ("áo hoodie xám", "hoodie"), ("áo sơ mi trắng", "sơ mi"),
                       ("ao len tim", "len")]:
        assert analyze(q).slots.subtype == subtype, q
    assert analyze("áo len tím").slots.colors == ["tím"]


def test_search_red_sweater_returns_sweaters_not_polo(tmp_path):
    ts = TextSearcher(_catalog_with_sweater_and_polo(),
                      cache_dir=tmp_path / "cache_v10")
    for q in ("Tôi muốn tìm áo len màu đỏ", "ao len mau do"):
        items, notes = ts.search_with_notes(q, k=5, filters=parse_filters_vi(q))
        assert items, q
        assert items[0]["product_id"] == "t_sweater_red", (q, items)
        assert "Sweater" in items[0]["title"]
        assert not any("chưa có áo len" in n for n in notes)
    items, _ = ts.search_with_notes("áo khoác đen", k=3)
    assert items[0]["product_id"] == "t_jacket_black"
    items, _ = ts.search_with_notes("quần jean xanh", k=3)
    assert items[0]["product_id"] == "t_jeans_blue"


def test_search_missing_subtype_says_so_instead_of_silent_substitute(tmp_path):
    cat = _catalog_with_sweater_and_polo()
    cat = cat[cat.product_id != "t_sweater_red"]
    cat = cat[cat.product_id != "t_sweater_grey"]  # catalog không còn áo len
    ts = TextSearcher(cat.reset_index(drop=True), cache_dir=tmp_path / "cache_v10b")
    items, notes = ts.search_with_notes("áo len màu đỏ", k=5)
    if items:  # trả gợi ý gần nhất thì phải nói rõ chưa đúng loại
        assert any("chưa có áo len" in n for n in notes), notes


@pytest.mark.skipif(not HIRES_DIR.is_dir() or not any(HIRES_DIR.glob("*.jpg")),
                    reason="chưa tải ảnh nét (chạy scripts/fetch_hires_images.py)")
def test_hires_images_are_actually_sharper_than_60x80():
    from PIL import Image
    files = sorted(HIRES_DIR.glob("*.jpg"))
    assert len(files) >= 4000, f"mới có {len(files)} ảnh nét"
    for p in files[:: max(1, len(files) // 50)][:50]:
        with Image.open(p) as im:
            assert im.width >= 300, (p.name, im.size)  # gốc 60 px, thẻ 150 px


def test_fetch_script_targets_catalog_ids_only():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "fetch_hires", ROOT / "scripts" / "fetch_hires_images.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.MAX_WIDTH == 480
    if (ROOT / "runtime" / "shared_data" / "fpi_images").is_dir():
        assert len(mod.wanted_ids()) == 4593
