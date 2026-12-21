"""Test hồi quy v11 (16/12/2026): lỗi thật Trung báo bằng ảnh chụp.

"tìm áo thun dài tay có cổ" được hiểu đúng nhưng trả toàn áo polo ngắn tay.
Nguyên nhân: độ dài tay/kiểu cổ là từ khoá mềm "top" bị tách khỏi truy vấn
lõi, catalog không có trường tay áo (chỉ 15/5.021 tiêu đề ghi rõ "tay dài",
0 áo thun dài tay ghi rõ) nên không có gì phạt sản phẩm sai thuộc tính.

Sửa: thuộc tính quan trọng (độ dài tay/kiểu cổ/mũ/độ dài) là khe riêng,
bằng chứng sản phẩm hai mức explicit (tiêu đề ghi rõ) / inferred (suy luận
theo loại gốc), đúng cộng mạnh, sai phạt rõ, không có đúng tổ hợp thì ghi
chú trung thực thay vì lặng lẽ trả sản phẩm sai thuộc tính.
"""
from __future__ import annotations

import pandas as pd

from msa.api.text_search import TextSearcher, parse_attributes, product_attributes
from msa.demo_data import demo_catalog
from msa.nlu import analyze


def _catalog():
    base = demo_catalog().iloc[0].to_dict()
    rows = []
    for pid, title, article, color in [
        ("t_polo_black", "Puma Men Black Polo T-shirt", "Tshirts", "Black"),
        ("t_thun_short", "Áo Thun Nam Trơn Ngắn Tay Cổ Tròn", None, "Black"),
        ("t_shirt_long", "Áo sơ mi nam dài tay cổ đức", None, "White"),
        ("t_hoodie_long", "Áo Hoodie Nam Dài Tay Có Mũ", None, "Black"),
        ("t_hoodie_nom", "Áo Hoodie Nam Nữ Không Mũ Dài Tay", None, "Grey"),
        ("t_jacket", "ADIDAS Men Black Jacket", "Jackets", "Black"),
        ("t_jacket_hood", "Áo Khoác Dù Có Nón Form Rộng", None, "Black"),
        ("t_sweater_red", "Puma Men Solid Red Sweater", "Sweaters", "Red"),
        ("t_trousers", "Highlander Men Black Trousers", "Trousers", "Black"),
        ("t_shorts", "Puma Men Black Shorts", "Shorts", "Black"),
        ("t_dress", "Femella Women Black Dress", "Dresses", "Black"),
        ("t_polo_brand", "U.S. Polo Assn. Men Solid Black Sweatshirt",
         "Sweatshirts", "Black"),
    ]:
        r = dict(base)
        r.update(product_id=pid, title=title, colors=[color],
                 product_type="clothing", sub_category="top",
                 category="clothing/top", gender="Men", reviews=[],
                 specs={"articleType": article, "usage": "Casual"} if article else {},
                 image_paths=[f"fpi_images/{pid}.jpg"])
        rows.append(r)
    return pd.DataFrame(rows)


def test_parse_and_product_attributes_two_evidence_levels():
    assert parse_attributes("tim ao thun dai tay co co") == {
        "sleeve": "long", "neckline": "collared"}
    assert parse_attributes("ao thun coc tay co tron") == {
        "sleeve": "short", "neckline": "round"}
    assert parse_attributes("ao hoodie khong mu") == {"hood": "no"}
    assert parse_attributes("quan dai nam") == {"length": "long"}
    # Bằng chứng rõ trong tiêu đề thắng suy luận theo loại.
    assert product_attributes("Áo sơ mi nam dài tay", "Shirts")["sleeve"] == \
        ("long", "explicit")
    assert product_attributes("Puma Men Black Polo T-shirt", "Tshirts") == {
        "sleeve": ("short", "inferred"), "neckline": ("collared", "inferred")}
    # Thương hiệu U.S. Polo Assn. không phải cổ polo.
    assert "neckline" not in product_attributes(
        "U.S. Polo Assn. Men Solid Black Sweatshirt", "Sweatshirts")
    assert product_attributes("Puma Men Solid Red Sweater", "Sweaters")["sleeve"] == \
        ("long", "inferred")


def test_nlu_attribute_slot_and_explanation():
    a = analyze("tìm áo thun dài tay có cổ")
    assert a.intent == "search"
    assert a.slots.attributes == {"sleeve": "tay dài", "neckline": "có cổ"}
    assert "áo thun tay dài có cổ" in a.explanation
    assert analyze("ao thun dai tay co co").slots.attributes == a.slots.attributes
    assert "quần dài nam" in analyze("quần dài nam").explanation
    assert "cổ tròn" in analyze("áo thun cổ tròn").explanation
    assert "trơn" not in analyze("áo thun cổ tròn").explanation


def test_long_sleeve_query_penalizes_short_sleeve_polo_and_notes_combo():
    ts = TextSearcher(_catalog())
    for q in ("tìm áo thun dài tay có cổ", "ao thun dai tay co co"):
        out, notes = ts.search_with_notes(q, k=9)
        assert out, q
        # Không còn polo ngắn tay đứng đầu; đầu danh sách là sản phẩm dài tay.
        assert out[0]["product_id"] != "t_polo_black", (q, out)
        assert product_attributes(out[0]["title"]).get("sleeve", (None,))[0] == "long"
        polo = next(r for r in out if r["product_id"] == "t_polo_black")
        assert polo["score"] < out[0]["score"]
        # Catalog không có áo thun dài tay có cổ: phải nói rõ, không giả khớp.
        assert any("chưa có áo thun tay dài có cổ đúng tổ hợp" in n
                   for n in notes), notes


def test_short_sleeve_and_other_attributes():
    ts = TextSearcher(_catalog())
    out, _ = ts.search_with_notes("áo thun ngắn tay", k=9)
    assert out[0]["product_id"] == "t_thun_short"  # bằng chứng rõ thắng suy luận
    out, _ = ts.search_with_notes("áo khoác có mũ", k=9)
    assert out[0]["product_id"] == "t_jacket_hood"
    out, _ = ts.search_with_notes("áo hoodie không mũ", k=9)
    assert out[0]["product_id"] == "t_hoodie_nom"
    out, _ = ts.search_with_notes("quần dài nam", k=9)
    assert out[0]["product_id"] == "t_trousers"
    assert all(r["product_id"] != "t_shorts" or r["score"] < out[0]["score"]
               for r in out)
    # Váy dài: catalog không có bằng chứng độ dài váy -> ghi chú trung thực.
    out, notes = ts.search_with_notes("váy dài", k=9)
    assert any("chưa có" in n and "dáng dài" in n for n in notes), notes


def test_old_cases_still_correct():
    ts = TextSearcher(_catalog())
    out, _ = ts.search_with_notes("Tôi muốn tìm áo len màu đỏ", k=9)
    assert out[0]["product_id"] == "t_sweater_red"
    out, notes = ts.search_with_notes("xyzabc không tồn tại", k=9)
    assert out == []
    assert analyze("Thời tiết hôm nay thế nào?").intent == "ood"
