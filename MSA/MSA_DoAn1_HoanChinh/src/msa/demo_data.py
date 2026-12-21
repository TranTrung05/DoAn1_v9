# repo: src/msa/demo_data.py
"""Catalog demo nhỏ (dữ liệu MOCK ghi rõ nhãn) để chạy Streamlit/API khi chưa sinh dữ liệu thật.

Bật bằng MSA_DEMO_MOCK=1. Đây KHÔNG phải dữ liệu thật của đồ án: 8 sản phẩm tự soạn,
đánh giá tiếng Việt tự soạn để trình diễn đủ 4 luồng (tìm ảnh/chữ, hỏi đáp, so sánh đánh giá),
gồm cả sản phẩm chưa có đánh giá và sản phẩm ít đánh giá để thấy cơ chế tin cậy.
"""
from __future__ import annotations

import pandas as pd

_REVIEWS = {
    "demo_giay_01": [
        (5, "Giày rất êm chân, đi bộ cả ngày vẫn thoải mái, chất liệu tốt."),
        (5, "Đi bộ nhiều mà không đau chân, đế mềm nhẹ, đáng tiền."),
        (4, "Chất lượng tốt, đúng mô tả, giống hình, đi êm."),
        (5, "Dùng mấy tháng vẫn bền, chắc chắn, không hỏng."),
        (4, "Thoải mái, nhẹ, giá hợp lý so với chất lượng."),
        (5, "Êm chân nhất trong tầm giá, đi bộ đường dài rất ổn."),
        (4, "Đúng size, đúng màu, chất liệu vải thoáng."),
        (5, "Bền, êm, đáng tiền, sẽ mua lại."),
    ],
    "demo_giay_02": [
        (5, "Đẹp, chất lượng xuất sắc, êm và bền."),
        (5, "Rất hài lòng, thoải mái, đáng tiền."),
    ],
    "demo_giay_03": [
        (3, "Mẫu đẹp nhưng đi lâu hơi đau chân, đế cứng."),
        (2, "Chất liệu kém, dùng ít hôm đã rách, không đáng tiền."),
        (3, "Đúng mô tả nhưng nặng, không thoải mái khi đi bộ nhiều."),
        (4, "Giá rẻ, tạm ổn, chất lượng trung bình."),
        (2, "Không giống hình, sai màu, thất vọng."),
        (3, "Bền tạm được nhưng cứng, đi bộ lâu mỏi."),
    ],
    "demo_giay_04": [],
    "demo_ao_01": [
        (5, "Vải cotton mềm, mặc thoải mái, chất lượng tốt."),
        (4, "Đúng mô tả, giống hình, đường may chắc chắn."),
        (5, "Mặc mấy tháng vẫn bền, không hỏng form, đáng tiền."),
        (4, "Nhẹ, thoáng, giá hợp lý."),
        (5, "Chất liệu tốt, mặc êm, rất ưng."),
    ],
    "demo_ao_02": [
        (4, "Áo đẹp, vải ổn, đúng size."),
        (3, "Chất lượng trung bình, mặc hơi nóng."),
        (4, "Giá rẻ, đáng tiền, giao nhanh."),
        (2, "Không giống hình, vải mỏng, thất vọng."),
    ],
    "demo_mu_01": [
        (5, "Mũ nhẹ, đội thoải mái, chất liệu tốt, đúng mô tả."),
        (4, "Bền, chắc chắn, giá hợp lý."),
        (5, "Đẹp, giống hình, đáng tiền."),
    ],
    "demo_tui_01": [
        (4, "Túi chất liệu da tốt, đường may chắc, bền."),
        (5, "Đẹp, đúng mô tả, đựng được nhiều đồ."),
        (3, "Hơi nặng, giá đắt so với chất lượng."),
        (4, "Dùng lâu vẫn bền, hài lòng."),
    ],
}

_PRODUCTS = [
    ("demo_giay_01", "Giày sneaker chạy bộ màu đen", "footwear", "sneaker", "Black", 890_000),
    ("demo_giay_02", "Giày sneaker cao cấp màu trắng", "footwear", "sneaker", "White", 1_590_000),
    ("demo_giay_03", "Giày sneaker giá rẻ màu đỏ", "footwear", "sneaker", "Red", 350_000),
    ("demo_giay_04", "Giày sandal mới màu nâu", "footwear", "sandal", "Brown", 450_000),
    ("demo_ao_01", "Áo thun cotton màu trắng", "clothing", "top", "White", 250_000),
    ("demo_ao_02", "Áo thun in hình màu đen", "clothing", "top", "Black", 180_000),
    ("demo_mu_01", "Mũ lưỡi trai màu navy", "headwear", "cap", "Navy Blue", 220_000),
    ("demo_tui_01", "Túi xách da màu nâu", "accessory", "bag", "Brown", 1_200_000),
]


def demo_catalog() -> pd.DataFrame:
    rows = []
    for pid, title, ptype, sub, color, price in _PRODUCTS:
        revs = [{"review_id": f"{pid}_r{i}", "rating": rating, "text": text}
                for i, (rating, text) in enumerate(_REVIEWS[pid])]
        ratings = [r["rating"] for r in revs]
        rows.append(dict(
            product_id=pid, title=title, category=f"{ptype}/{sub}", brand="DemoBrand",
            price=float(price), currency="VND", colors=[color], sizes=["40", "41", "42"] if ptype == "footwear" else ["M", "L"],
            description=f"{title} (dữ liệu demo mock).",
            specs={"material": "vải", "usage": "Casual"}, image_paths=[],
            rating=round(sum(ratings) / len(ratings), 2) if ratings else None,
            rating_count=len(revs), reviews=revs, source="demo_mock", source_url=None,
            license="demo", product_type=ptype, sub_category=sub, gender="Unisex",
            size_system="EU" if ptype == "footwear" else "alpha", view_type="studio",
            variant_id=None, language="vi"))
    return pd.DataFrame(rows)
