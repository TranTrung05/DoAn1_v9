# repo: src/msa/api/text_search.py
"""Tìm sản phẩm bằng văn bản + bộ lọc (US_37 – Owner: Hoàng, Support: Trung).

- Xếp hạng TF-IDF (word 1-2gram) trên văn bản sản phẩm đã làm giàu từ khoá tiếng Việt (vì catalog FPI tiếng Anh).
- Bộ lọc cứng: product_type, sub_category, màu (theo HỌ màu, nhận tiếng Việt/Anh), giới tính, khoảng giá, size.
- Re-rank: điểm TF-IDF + thưởng nhỏ khi màu/nhóm trong câu truy vấn khớp thuộc tính có cấu trúc.
- `parse_filters_vi(query)` trích bộ lọc từ câu tiếng Việt (loại, màu, giới tính, "dưới 500k") – tuỳ chọn.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..textnorm import normalize as _vn_normalize
from ..textnorm import strip_accents

import numpy as np
import pandas as pd

COLOR_FAMILY = {  # màu gốc (EN, chữ thường) → họ màu
    "black": "black", "white": "white", "off white": "white", "cream": "beige", "beige": "beige", "khaki": "beige",
    "nude": "beige", "skin": "beige", "tan": "brown", "brown": "brown", "coffee brown": "brown", "bronze": "brown",
    "mushroom brown": "brown", "copper": "brown", "taupe": "brown", "grey": "grey", "grey melange": "grey", "charcoal": "grey",
    "steel": "grey", "silver": "silver", "metallic": "silver", "gold": "gold", "red": "red", "maroon": "red", "burgundy": "red",
    "rust": "red", "pink": "pink", "rose": "pink", "peach": "pink", "magenta": "pink", "fuchsia": "pink", "blue": "blue",
    "navy blue": "blue", "turquoise blue": "blue", "teal": "blue", "sea green": "green", "green": "green",
    "olive": "green", "lime green": "green", "fluorescent green": "green", "yellow": "yellow", "mustard": "yellow",
    "orange": "orange", "coral": "orange", "purple": "purple", "lavender": "purple", "mauve": "purple", "multi": "multi",
}
VI_COLOR = {"đen": "black", "trắng": "white", "be": "beige", "kem": "beige", "nâu": "brown", "xám": "grey", "ghi": "grey",
            "bạc": "silver", "vàng gold": "gold", "đỏ": "red", "đô": "red", "hồng": "pink", "xanh dương": "blue",
            "xanh navy": "blue", "xanh lam": "blue", "navy": "blue", "xanh lá": "green", "xanh rêu": "green", "vàng": "yellow",
            "cam": "orange", "tím": "purple", "nhiều màu": "multi"}
FAMILY_VI = {"black": "đen", "white": "trắng", "beige": "be kem", "brown": "nâu", "grey": "xám ghi", "silver": "bạc",
             "gold": "vàng gold", "red": "đỏ", "pink": "hồng", "blue": "xanh dương navy", "green": "xanh lá",
             "yellow": "vàng", "orange": "cam", "purple": "tím", "multi": "nhiều màu"}
SUB_VI = {"sneaker": "giày thể thao sneaker", "leather_shoe": "giày da giày tây", "sandal": "dép sandal xăng đan",
          "boot": "giày boot bốt", "heel_flat*": "giày cao gót giày búp bê", "top": "áo áo thun áo sơ mi",
          "bottom": "quần quần jean quần short", "dress": "váy đầm", "outerwear": "áo khoác", "cap": "mũ lưỡi trai nón",
          "beanie": "mũ len", "bucket": "mũ bucket", "wide_brim": "mũ rộng vành", "wide_brim*": "mũ rộng vành",
          "bag": "túi túi xách balo", "belt": "thắt lưng dây nịt", "eyewear": "kính kính mắt kính râm"}
TYPE_VI = {"footwear": "giày dép", "clothing": "quần áo", "headwear": "mũ nón", "accessory": "phụ kiện"}
GENDER_VI = {"Men": "nam", "Women": "nữ", "Unisex": "nam nữ unisex", "Boys": "bé trai", "Girls": "bé gái"}
QUERY_TYPE_KW = [("giày", "footwear"), ("dép", "footwear"), ("sandal", "footwear"), ("sneaker", "footwear"),
                 ("áo", "clothing"), ("quần", "clothing"), ("váy", "clothing"), ("đầm", "clothing"),
                 ("mũ", "headwear"), ("nón", "headwear"), ("túi", "accessory"), ("balo", "accessory"),
                 ("thắt lưng", "accessory"), ("kính", "accessory")]

# Đồng nghĩa thời trang cơ bản (dạng không dấu): cụm khách hay gõ -> từ khoá catalog.
SYNONYMS = {
    "dep quai hau": "sandal dep sandal", "xang dan": "sandal dep",
    "giay chay bo": "sneaker giay the thao", "giay the thao": "sneaker",
    "ao phong": "ao thun top", "ao thun": "top", "quan bo": "quan jean bottom",
    "quan jean": "bottom", "mu luoi trai": "cap mu non", "non ket": "cap mu luoi trai",
    "tui deo cheo": "tui xach bag", "tui deo vai": "tui xach bag",
    "giay cao got": "heel giay cao got", "giay bup be": "heel flat",
    "vay dam": "dress vay dam",
    "that lung": "belt day nit", "day nit": "belt that lung",
    "kinh ram": "eyewear kinh mat", "balo": "bag tui",
    "ao so mi": "shirt top ao", "so mi": "shirt", "ao polo": "shirt top polo",
    "vay hoa": "dress vay floral", "hoa": "floral",
    # Chất liệu/kiểu áo là khe quan trọng, không được rơi khi nới lỏng
    # (lỗi thật 16/12: "áo len màu đỏ" trả áo polo đỏ).
    "ao len": "sweater ao len", "ao ni": "sweatshirt ao ni",
    "ao hoodie": "hoodie sweatshirt", "hoodie": "sweatshirt hoodie",
    "ao khoac": "jacket outerwear ao khoac", "chan vay": "skirt chan vay",
    "quan short": "shorts quan short", "quan tay": "trousers quan tay",
    # v15: trang sức có thật trong catalog (nhẫn/vòng/bông tai ViMRHP);
    # mở rộng sang từ khoá tiêu đề thật, "trang" không phải màu trắng.
    "trang suc": "nhan vong co vong tay bong tai day chuyen khuyen tai trang suc",
}
# Kiểu sản phẩm con (subtype) khách nêu rõ: nhãn tiếng Việt + từ khoá trong
# văn bản index. Sản phẩm đúng kiểu được cộng điểm mạnh để không bị loại
# khác (polo/thun) chen lên chỉ vì khớp màu; không có đúng kiểu thì ghi chú rõ.
SUBTYPES = {
    "ao len": ("áo len", {"sweater", "sweaters", "len"}),
    "ao ni": ("áo nỉ", {"sweatshirt", "sweatshirts", "ni"}),
    "ao hoodie": ("áo hoodie", {"hoodie", "sweatshirt", "sweatshirts"}),
    "hoodie": ("áo hoodie", {"hoodie", "sweatshirt", "sweatshirts"}),
    "ao khoac": ("áo khoác", {"jacket", "jackets", "outerwear", "khoac"}),
    "ao so mi": ("áo sơ mi", {"shirt", "shirts"}),
    "so mi": ("áo sơ mi", {"shirt", "shirts"}),
    "ao thun": ("áo thun", {"tshirt", "tshirts", "thun"}),
    "ao phong": ("áo thun", {"tshirt", "tshirts", "thun"}),
    "ao polo": ("áo polo", {"polo"}),
    "quan jean": ("quần jean", {"jeans", "jean"}),
    "quan bo": ("quần jean", {"jeans", "jean"}),
    "chan vay": ("chân váy", {"skirt", "skirts"}),
    "quan short": ("quần short", {"shorts", "short"}),
    "mu luoi trai": ("mũ lưỡi trai", {"cap", "caps"}),
    "giay cao got": ("giày cao gót", {"heel", "heels"}),
    "trang suc": ("trang sức", {"nhan", "vong", "bong", "khuyen", "chuyen"}),
}
# Từ khoá tiếng Việt theo articleType gốc của catalog (specs["articleType"]):
# không có bảng này, "áo len" không khớp được Sweaters vì văn bản index chỉ
# có "áo áo thun áo sơ mi" cho mọi sản phẩm nhóm top.

# Bằng chứng kiểu con của sản phẩm: articleType gốc và/hoặc tiêu đề.
_SUBTYPE_EVIDENCE = {
    "ao len": ({"Sweaters"}, r"\b(sweater|ao len)\b"),
    "ao ni": ({"Sweatshirts"}, r"\b(sweatshirt|ao ni)\b"),
    "ao hoodie": (set(), r"\bhoodie\b"),
    "hoodie": (set(), r"\bhoodie\b"),
    "ao khoac": ({"Jackets", "Rain Jacket"}, r"\b(jacket|ao khoac)\b"),
    "ao so mi": ({"Shirts"}, r"(?<!\bt )\bshirt\b|\bao so mi\b"),
    "so mi": ({"Shirts"}, r"(?<!\bt )\bshirt\b|\bao so mi\b"),
    "ao thun": ({"Tshirts"}, r"\b(ao thun|tshirt|t shirt)\b"),
    "ao phong": ({"Tshirts"}, r"\b(ao thun|ao phong|tshirt|t shirt)\b"),
    "ao polo": (set(), r"\bpolo(?!\s+assn)\b"),
    "quan jean": ({"Jeans"}, r"\b(jeans|jean)\b"),
    "quan bo": ({"Jeans"}, r"\b(jeans|jean)\b"),
    "chan vay": ({"Skirts"}, r"\b(skirt|chan vay)\b"),
    "quan short": ({"Shorts"}, r"\b(shorts|quan short)\b"),
    "mu luoi trai": ({"Caps"}, r"\b(cap|mu luoi trai)\b"),
    "giay cao got": ({"Heels"}, r"\b(heel|cao got)\b"),
    "trang suc": (set(), r"\b(nhan|vong co|vong tay|bong tai|khuyen tai|"
                          r"day chuyen|trang suc)\b"),
}

ARTICLE_VI = {
    "Sweaters": "ao len sweater", "Sweatshirts": "ao ni sweatshirt hoodie",
    "Tshirts": "ao thun tshirt", "Shirts": "ao so mi shirt",
    "Jackets": "ao khoac jacket", "Rain Jacket": "ao khoac mua rain jacket",
    "Blazers": "ao blazer vest", "Jeans": "quan jean jeans",
    "Shorts": "quan short shorts", "Trousers": "quan tay trousers",
    "Track Pants": "quan the thao track pants", "Leggings": "quan legging",
    "Capris": "quan capri lung", "Dresses": "vay dam dress",
    "Skirts": "chan vay skirt", "Jumpsuit": "jumpsuit bo lien",
    "Kurtas": "ao kurta dai", "Tops": "ao top",
    "Heels": "giay cao got heel", "Flats": "giay bup be flat",
    "Sandals": "dep sandal", "Flip Flops": "dep tong flip flops",
    "Sports Sandals": "dep sandal the thao", "Caps": "mu luoi trai cap non",
    "Handbags": "tui xach handbag", "Backpacks": "balo backpack",
    "Clutches": "tui cam tay clutch", "Laptop Bag": "tui laptop",
    "Duffel Bag": "tui du lich duffel", "Messenger Bag": "tui deo cheo messenger",
    "Sunglasses": "kinh ram sunglasses", "Belts": "that lung belt",
    "Formal Shoes": "giay tay formal", "Casual Shoes": "giay casual",
    "Sports Shoes": "giay the thao sneaker sports",
}
_SUB_EXTRA = {"sneaker": "giay chay bo", "sandal": "dep quai hau xang dan",
              "top": "ao phong", "bottom": "quan bo", "bag": "tui deo cheo tui deo vai",
              "cap": "non ket"}


def _n(s: str) -> str:
    """Chuẩn hoá không dấu hai phía: 'Áo thun trắng' và 'ao thun trang' thành một."""
    return _vn_normalize(s or "", expand_teencode=False)


QUERY_TYPE_KW_N = [(_n(k), v) for k, v in QUERY_TYPE_KW]
VI_COLOR_N = {_n(k): v for k, v in VI_COLOR.items()}


def expand_synonyms(q_norm: str) -> str:
    extra = [v for k, v in SYNONYMS.items() if re.search(rf"(?<!\w){re.escape(k)}(?!\w)", q_norm)]
    return (q_norm + " " + " ".join(extra)).strip() if extra else q_norm


# ---------------------------------------------------------------------------
# Làm sạch câu khách gõ tự nhiên (v7, sửa lỗi thật 16/12: "tôi muốn chọn mẫu
# áo trắng có cổ" bị báo không tìm thấy). Nguyên nhân: từ ý định/lịch sự
# ("tôi/muốn/chọn/mẫu") và thuộc tính kiểu dáng ("có cổ") bị tính như từ khoá
# sản phẩm hiếm/lạ trong độ phủ IDF, kéo điểm phủ xuống dưới ngưỡng dù catalog
# có nhiều áo trắng. Cách sửa: tách ý định khỏi truy vấn, kiểu dáng thành từ
# khoá MỀM (chỉ cộng điểm xếp hạng, không chặn kết quả).
# ---------------------------------------------------------------------------

# Cụm ý định/lịch sự khách hay gõ, dạng không dấu. Áp lặp tới khi hết.
_INTENT_PHRASES = [
    r"^(tim kiem|tim)\s+",  # động từ tìm ở đầu câu, không phải màu tím
    r"(toi|minh|em|anh|chi|ban|shop oi|ad oi)\s+(muon|can|thich|dinh)\s+(chon|lua|mua|tim|lay|xem|kiem)?",
    r"(cho|giup)\s+(toi|minh|em|anh|chi)\s+(xem|tim|chon|lua|kiem|goi y)?",
    r"(tim|kiem|chon|lua|goi y|tu van)\s+(giup|ho|dum)\s+(toi|minh|em|anh|chi)?",
    r"\b(co|con)\s+(mau|cai|doi|chiec)?\s*(?=.+\bnao khong\b)",  # "có mẫu váy hoa nào không"
    r"\bnao khong\b", r"\bkhong a\b", r"\bduoc khong\b",
    r"^(xin chao|chao|alo|hi|hello)\b",
    # v15: hỏi tiếp chuyển nhóm hàng — bỏ khung câu, giữ tên nhóm hàng.
    r"^(the\s+)?con\s+", r"\bthi sao\b", r"\bsao\s*$",
]
# Từ ý định/lượng từ/loại từ đứng riêng: bỏ khỏi truy vấn sản phẩm.
# Không bỏ "em" (êm chân) hay "anh" khi đứng riêng vì trùng thuộc tính/tên.
_INTENT_TOKENS = {
    "toi", "minh", "muon", "chon", "lua", "mau", "xem", "giup", "ho", "dum",
    "doi", "cai", "chiec", "con", "nao", "nhung", "cac", "mot", "vai",
    "thich", "dinh", "lay", "mua", "ban", "shop", "ad", "oi", "a", "nhe",
    "nha", "voi", "cho", "can",  # "cần" ý định; "cân" hiếm trong mô tả SP
}
# Thuộc tính kiểu dáng: catalog không có trường cấu trúc cho chúng nên chỉ làm
# từ khoá mềm cộng điểm (qua từ đồng nghĩa gần), tuyệt đối không chặn kết quả.
_STYLE_SOFT = {
    # Thuộc tính có khe riêng (độ dài tay/cổ/mũ/độ dài): tách khỏi truy vấn
    # lõi để không chặn độ phủ, nhưng KHÔNG còn là từ khoá mềm chung chung
    # "top" nữa — chúng được chấm điểm mạnh/phạt rõ ở hệ thuộc tính bên dưới
    # (lỗi thật 16/12: "áo thun dài tay có cổ" trả toàn polo ngắn tay).
    "co co": "", "co tron": "", "co tim": "", "co chu v": "",
    "co vuong": "", "co be": "", "co duc": "",
    "co cao": "", "khong co": "", "co polo": "",
    "tay dai": "", "dai tay": "", "tay ngan": "", "ngan tay": "",
    "coc tay": "", "tay lo": "", "khong tay": "", "sat nach": "",
    "co mu": "", "khong mu": "", "co non": "", "khong non": "",
    "quan dai": "", "quan ngan": "", "vay dai": "", "vay ngan": "",
    "dam dai": "", "dam ngan": "", "dang dai": "", "dang ngan": "",
    "tay phong": "top",
    "form rong": "top", "dang rong": "top", "form om": "top", "dang om": "top",
    "co gian": "", "thoang mat": "", "mem min": "", "day dan": "",
}
# Từ neo nhận diện được sản phẩm: có neo thì mới được nới lỏng điều kiện phụ;
# câu rác không neo ("xyzabc không tồn tại") vẫn bị loại như v5.
_ANCHOR_TOKENS = (
    {k for k, _ in QUERY_TYPE_KW_N}
    | set(VI_COLOR_N) | {"nam", "nu", "sneaker", "sandal", "boot", "jean",
                         "thun", "polo", "shirt", "dress", "cap", "bag",
                         "heel", "belt", "eyewear", "beanie", "bucket",
                         "len", "da", "vai", "cotton", "hoa", "ke", "soc"})


def clean_search_query(query: str) -> tuple[str, str]:
    """Câu khách gõ -> (truy vấn lõi, từ khoá mềm kiểu dáng), đều không dấu.

    "tôi muốn chọn mẫu áo trắng có cổ" -> ("ao trang", "shirt polo so mi")
    "có mẫu váy hoa nào không"        -> ("vay hoa", "")
    "xyzabc không tồn tại"            -> ("xyzabc ton tai", "")  # vẫn bị ngưỡng loại
    """
    q = _n(query or "")
    q = re.sub(r"[?!.,;:]+", " ", q)
    for _ in range(3):
        before = q
        for pat in _INTENT_PHRASES:
            q = re.sub(pat, " ", q)
        if q == before:
            break
    soft: list[str] = []
    for phrase in sorted(_STYLE_SOFT, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", q):
            if _STYLE_SOFT[phrase]:
                soft.append(_STYLE_SOFT[phrase])
            # Cụm độ dài chứa danh từ sản phẩm ("váy dài", "quần ngắn"):
            # giữ danh từ trong truy vấn lõi, chỉ tách thuộc tính dài/ngắn.
            keep = phrase.split()[0] if phrase in (
                "quan dai", "quan ngan", "vay dai", "vay ngan",
                "dam dai", "dam ngan") else " "
            q = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", keep, q)
    toks = [t for t in re.findall(r"\b\w+\b", q) if t not in _INTENT_TOKENS]
    return " ".join(toks), " ".join(soft)



# ---------------------------------------------------------------------------
# Thuộc tính quan trọng khách hay nêu (v11): độ dài tay, kiểu cổ, có/không
# mũ, độ dài quần/váy. Catalog KHÔNG có trường cấu trúc cho các thuộc tính
# này (specs chỉ có season/usage/year/articleType; đo thật 16/12: chỉ
# 15/5.021 tiêu đề ghi rõ "tay dài", 0 áo thun dài tay ghi rõ). Vì vậy bằng
# chứng của sản phẩm có hai mức trung thực:
#   - explicit: tiêu đề ghi rõ ("tay dài", "cộc tay", "cổ tròn", "có mũ"...).
#   - inferred: suy luận theo loại sản phẩm gốc (Sweaters/Jackets/Kurtas
#     thường dài tay; Tshirts/polo thường ngắn tay; Shirts/polo có cổ...).
# Sản phẩm đúng thuộc tính được cộng điểm mạnh, sai thuộc tính bị phạt rõ;
# không có đúng tổ hợp thì ghi chú trung thực, không lặng lẽ trả sản phẩm
# sai thuộc tính như thể khớp.
# ---------------------------------------------------------------------------
ATTRIBUTE_LABELS = {  # chiều -> (nhãn chiều, {giá trị: nhãn hiển thị})
    "sleeve": ("độ dài tay", {"long": "tay dài", "short": "tay ngắn",
                              "sleeveless": "không tay", "three_quarter": "tay lỡ"}),
    "neckline": ("kiểu cổ", {"collared": "có cổ", "round": "cổ tròn",
                             "vneck": "cổ tim", "square": "cổ vuông",
                             "high": "cổ cao", "none": "không cổ"}),
    "hood": ("mũ", {"yes": "có mũ", "no": "không mũ"}),
    "length": ("độ dài", {"long": "dáng dài", "short": "dáng ngắn"}),
}
# Cụm khách gõ (không dấu) -> (chiều, giá trị). Cụm phủ định xét trước.
_ATTRIBUTE_QUERY = [
    ("khong mu", "hood", "no"), ("khong non", "hood", "no"),
    ("co mu", "hood", "yes"), ("co non", "hood", "yes"),
    ("khong tay", "sleeve", "sleeveless"), ("sat nach", "sleeve", "sleeveless"),
    ("tay dai", "sleeve", "long"), ("dai tay", "sleeve", "long"),
    ("tay ngan", "sleeve", "short"), ("ngan tay", "sleeve", "short"),
    ("coc tay", "sleeve", "short"), ("tay lo", "sleeve", "three_quarter"),
    ("khong co", "neckline", "none"), ("co tron", "neckline", "round"),
    ("co tim", "neckline", "vneck"), ("co chu v", "neckline", "vneck"),
    ("co vuong", "neckline", "square"), ("co cao", "neckline", "high"),
    ("co polo", "neckline", "collared"), ("co be", "neckline", "collared"),
    ("co duc", "neckline", "collared"), ("co co", "neckline", "collared"),
    ("quan dai", "length", "long"), ("vay dai", "length", "long"),
    ("dam dai", "length", "long"), ("dang dai", "length", "long"),
    ("quan ngan", "length", "short"), ("vay ngan", "length", "short"),
    ("dam ngan", "length", "short"), ("dang ngan", "length", "short"),
]
# Bằng chứng rõ trong tiêu đề (không dấu, gồm cả tiếng Anh của catalog FPI).
_ATTRIBUTE_TITLE = [
    ("khong mu", "hood", "no"), ("khong non", "hood", "no"),
    ("co mu", "hood", "yes"), ("co non", "hood", "yes"),
    ("hoodie", "hood", "yes"), ("hooded", "hood", "yes"),
    ("sleeveless", "sleeve", "sleeveless"), ("khong tay", "sleeve", "sleeveless"),
    ("sat nach", "sleeve", "sleeveless"),
    ("tay dai", "sleeve", "long"), ("dai tay", "sleeve", "long"),
    ("long sleeve", "sleeve", "long"), ("full sleeve", "sleeve", "long"),
    ("tay ngan", "sleeve", "short"), ("ngan tay", "sleeve", "short"),
    ("coc tay", "sleeve", "short"), ("short sleeve", "sleeve", "short"),
    ("half sleeve", "sleeve", "short"),
    ("tay lo", "sleeve", "three_quarter"), ("three quarter", "sleeve", "three_quarter"),
    ("co tron", "neckline", "round"), ("round neck", "neckline", "round"),
    ("crew neck", "neckline", "round"),
    ("co tim", "neckline", "vneck"), ("co chu v", "neckline", "vneck"),
    ("v neck", "neckline", "vneck"),
    ("co vuong", "neckline", "square"), ("co cao", "neckline", "high"),
    ("turtle neck", "neckline", "high"), ("mock neck", "neckline", "high"),
    ("co be", "neckline", "collared"), ("co duc", "neckline", "collared"),
    ("quan dai", "length", "long"), ("vay dai", "length", "long"),
    ("dam dai", "length", "long"), ("maxi dress", "length", "long"),
    ("maxi skirt", "length", "long"),
    ("quan ngan", "length", "short"), ("vay ngan", "length", "short"),
    ("dam ngan", "length", "short"), ("mini dress", "length", "short"),
    ("mini skirt", "length", "short"),
]
# Suy luận theo loại sản phẩm gốc khi tiêu đề không ghi rõ. Chỉ dùng các
# loại gần như chắc chắn về thuộc tính; loại mơ hồ (Tops/Dresses/Skirts)
# để trống thay vì đoán.
_ATTRIBUTE_INFERRED_ARTICLE = {
    "Sweaters": {"sleeve": "long"}, "Sweatshirts": {"sleeve": "long"},
    "Jackets": {"sleeve": "long"}, "Rain Jacket": {"sleeve": "long"},
    "Blazers": {"sleeve": "long", "neckline": "collared"},
    "Kurtas": {"sleeve": "long"},
    "Tshirts": {"sleeve": "short"},
    "Shirts": {"neckline": "collared"},
    "Jeans": {"length": "long"}, "Trousers": {"length": "long"},
    "Leggings": {"length": "long"}, "Track Pants": {"length": "long"},
    "Shorts": {"length": "short"},
}
_ATTRIBUTE_INFERRED_TITLE = [
    (r"\b(ao len|sweater|ao ni|sweatshirt|ao khoac|jacket|hoodie)\b", "sleeve", "long"),
    (r"\bao thun\b", "sleeve", "short"),
    (r"\b(polo(?!\s+assn)|ao so mi)\b", "neckline", "collared"),
]


def parse_attributes(q_norm: str) -> dict[str, str]:
    """Trích thuộc tính quan trọng khách nêu rõ: {chiều: giá trị}."""
    out: dict[str, str] = {}
    for phrase, dim, value in _ATTRIBUTE_QUERY:
        if dim not in out and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", q_norm):
            out[dim] = value
    return out


def product_attributes(title: str, article_type: str | None = None) -> dict[str, tuple[str, str]]:
    """Bằng chứng thuộc tính của một sản phẩm: {chiều: (giá trị, mức)} với
    mức 'explicit' (tiêu đề ghi rõ) hoặc 'inferred' (suy luận theo loại)."""
    t = _n(title or "")
    out: dict[str, tuple[str, str]] = {}
    for phrase, dim, value in _ATTRIBUTE_TITLE:
        if dim not in out and re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", t):
            out[dim] = (value, "explicit")
    for dim, value in _ATTRIBUTE_INFERRED_ARTICLE.get(article_type or "", {}).items():
        out.setdefault(dim, (value, "inferred"))
    for pat, dim, value in _ATTRIBUTE_INFERRED_TITLE:
        if dim not in out and re.search(pat, t):
            out[dim] = (value, "inferred")
    return out

def color_family(c: str) -> str | None:
    """Màu (EN hoặc VI) → họ màu; không biết → None."""
    c = _n(c)
    if c in COLOR_FAMILY:
        return COLOR_FAMILY[c]
    if c in VI_COLOR_N:
        return VI_COLOR_N[c]
    if c in FAMILY_VI:
        return c
    return None


@dataclass
class Filters:
    product_type: str | None = None
    sub_category: str | None = None
    colors: list[str] = field(default_factory=list)
    gender: str | None = None
    include_unisex: bool = True
    price_min: float | None = None
    price_max: float | None = None
    size: str | None = None

    def active(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], True)}


def parse_filters_vi(query: str) -> Filters:
    """Trích bộ lọc đơn giản từ câu tiếng Việt: loại (từ khoá đầu tiên), màu, nam/nữ, 'dưới/trên Nk'."""
    q = _n(query)
    # "tìm" bỏ dấu thành "tim" trùng màu tím: bỏ cụm động từ tìm kiếm trước khi
    # trích màu ("tìm giày" là động từ, "áo tím" mới là màu).
    q = re.sub(r"^(tim kiem|tim|cho minh tim|muon tim|can tim)\s+", "", q)
    q = re.sub(r"\b(muon|can|cho minh)\s+tim\s+", " ", q)
    # v15: cụm ghép che trước khi trích màu/loại ("trang sức" không phải
    # màu trắng, "đồ chơi/đồ gia dụng" không phải màu đỏ).
    jewelry = bool(re.search(r"(?<!\w)trang suc(?!\w)", q))
    for phrase in ("trang suc", "do choi", "do gia dung", "do dien tu",
                   "dong ho deo tay", "dong ho", "dien thoai"):
        q = re.sub(rf"(?<!\w){phrase}(?!\w)", " ", q)
    f = Filters()
    best = None
    for kw, pt in QUERY_TYPE_KW_N:
        m = re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", q)
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), pt)
    f.product_type = best[1] if best else None
    if jewelry:
        f.product_type = "accessory"
    for kw in sorted(VI_COLOR_N, key=len, reverse=True):
        if re.search(rf"(?<!\w){re.escape(kw)}(?!\w)", q):
            fam = VI_COLOR_N[kw]
            if fam not in f.colors:
                f.colors.append(fam)
            q = re.sub(rf"(?<!\w){re.escape(kw)}(?!\w)", " ", q)
    if re.search(r"(?<!\w)nu(?!\w)", q) and not re.search(r"(?<!\w)nam(?!\w)", q):
        f.gender = "Women"
    elif re.search(r"(?<!\w)nam(?!\w)", q) and not re.search(r"(?<!\w)nu(?!\w)", q):
        f.gender = "Men"

    # Giá đọc từ câu GỐC: _n() tách "1,5tr" thành "1 5 trieu" nên mất số thập phân.
    f.price_min, f.price_max = parse_price_vi(query)
    return f


_PRICE_UNIT = {"k": 1e3, "nghin": 1e3, "ngan": 1e3, "tr": 1e6, "trieu": 1e6, "cu": 1e6}
_PRICE_NUM = r"(\d+(?:[.,]\d+)*)"
_PRICE_TAIL = r"(?:\s*(trieu|nghin|ngan|tr|cu|k)(?![a-z])(\d{1,3}(?!\d))?)?"


def _price_value(num: str, unit: str | None, tail: str | None) -> float:
    """'1,5'+'tr' -> 1,5 triệu; '1.500.000' -> 1.500.000; '2'+'tr'+'5' -> 2,5 triệu."""
    if re.fullmatch(r"\d{1,3}(?:([.,])\d{3})(?:\1\d{3})*", num) and (unit is None or len(num) > 5):
        v = float(re.sub(r"[.,]", "", num))          # dấu phân cách hàng nghìn
    elif re.fullmatch(r"\d+(?:[.,]\d+)?", num):
        v = float(num.replace(",", "."))             # dấu thập phân
    else:
        v = float(re.sub(r"[.,]", "", num))
    if tail and unit:
        v += int(tail) / 10 ** len(tail)
    return v * _PRICE_UNIT.get(unit or "", 1)


def parse_price_vi(text: str) -> tuple[float | None, float | None]:
    """Trích (giá tối thiểu, giá tối đa) từ câu tiếng Việt, giữ nguyên dấu . và ,.

    Hiểu: 'dưới 500k', 'từ 1,5tr', 'trên 1.5 triệu', 'dưới 1.500.000đ', 'tối đa 2tr5',
    'không quá 2 củ'; câu đã chuẩn hoá ('duoi 500 nghin') cũng đọc được.
    """
    s = strip_accents((text or "").lower())
    s = re.sub(r"\s+", " ", s)
    lo = hi = None
    m = re.search(rf"(?<![a-z])(duoi|toi da|khong qua)\s*{_PRICE_NUM}{_PRICE_TAIL}", s)
    if m:
        hi = _price_value(m.group(2), m.group(3), m.group(4))
    m = re.search(rf"(?<![a-z])(tren|tu|it nhat)\s*{_PRICE_NUM}{_PRICE_TAIL}", s)
    if m:
        lo = _price_value(m.group(2), m.group(3), m.group(4))
    return lo, hi


def doc_text(r) -> str:
    """Văn bản để index: tiêu đề + thuộc tính + từ khoá tiếng Việt suy ra từ thuộc tính có cấu trúc."""
    specs = r.specs if isinstance(r.specs, dict) else {}
    fams = {color_family(c) for c in (r.colors or [])} - {None}
    parts = [r.title or "", r.category or "", r.sub_category or "", r.product_type or "", " ".join(r.colors or []),
             r.gender or "", str(specs.get("usage") or ""), str(specs.get("season") or ""),
             str(specs.get("articleType") or ""), ARTICLE_VI.get(specs.get("articleType"), ""),
             SUB_VI.get(r.sub_category, ""), _SUB_EXTRA.get(r.sub_category, ""),
             TYPE_VI.get(r.product_type, ""), GENDER_VI.get(r.gender, ""),
             # v15: sản phẩm trang sức thật (tiêu đề nhẫn/vòng/bông tai…)
             # mang từ khoá nhóm "trang suc" để truy vấn nguyên cụm khớp.
             "trang suc" if re.search(
                 r"\b(nhan|vong co|vong tay|bong tai|khuyen tai|day chuyen|"
                 r"trang suc)\b", _n(r.title or "")) else "",
             " ".join(FAMILY_VI[f] for f in fams)]
    return _n(" ".join(parts))


class TextSearcher:
    """TF-IDF + bộ lọc metadata + re-rank nhẹ.

    - Chuẩn hoá không dấu hai phía: gõ "ao thun trang nu" ra như "áo thun trắng nữ".
    - Đồng nghĩa thời trang cơ bản (dép quai hậu -> sandal, giày chạy bộ -> sneaker...).
    - Ngưỡng liên quan: câu rác không trả kết quả bừa (điểm TF-IDF tối thiểu +
      độ phủ từ khoá có trọng số IDF; từ lạ không có trong catalog bị phạt nặng).
    - Ưu tiên nhẹ sản phẩm có đánh giá thật/ảnh khi điểm gần nhau.
    - Catalog chưa có giá/size: bỏ điều kiện đó và ghi chú rõ thay vì báo trống
      (không bịa giá). Dùng search_with_notes() để lấy ghi chú.
    - Cache TF-IDF ra đĩa (MSA_TEXT_CACHE_DIR hoặc runtime/cache cạnh dữ liệu):
      khởi động lạnh đọc thẳng ma trận đã dựng, không dựng lại ~5 giây.
    """

    MIN_SIM = 0.04
    MIN_COVERAGE = 0.45

    def __init__(self, catalog: pd.DataFrame, cache_dir: str | Path | None = None):
        self.df = catalog.reset_index(drop=True)
        self.docs = [doc_text(r) for r in self.df.itertuples()]
        self.fam = [frozenset(color_family(c) for c in (cs or [])) - {None} for cs in self.df.colors]
        self.has_price = bool(pd.to_numeric(self.df.price, errors="coerce").notna().any()) \
            if "price" in self.df else False
        self.has_sizes = any(bool(sz) for sz in self.df.sizes) if "sizes" in self.df else False
        self._own_reviews = np.array([
            sum(1 for r in (revs or []) if r.get("kind") != "reference_same_category")
            for revs in self.df.reviews], dtype=float) if "reviews" in self.df else np.zeros(len(self.df))
        self._has_image = np.array([
            bool(paths) or bool((specs or {}).get("image_urls")) if isinstance(specs, dict) else bool(paths)
            for paths, specs in zip(self.df.image_paths, self.df.specs)], dtype=float)
        # Bằng chứng thuộc tính từng sản phẩm (v11): mảng bool theo chiều/giá
        # trị/mức bằng chứng để cộng điểm đúng thuộc tính, phạt sai thuộc tính.
        self._attr: dict[str, dict[str, dict[str, np.ndarray]]] = {}
        _evidence = [product_attributes(t, (sp or {}).get("articleType")
                                        if isinstance(sp, dict) else None)
                     for t, sp in zip(self.df.title, self.df.specs)]
        for dim, (_label, values) in ATTRIBUTE_LABELS.items():
            self._attr[dim] = {}
            for value in values:
                self._attr[dim][value] = {
                    level: np.array([ev.get(dim) == (value, level)
                                     for ev in _evidence], dtype=bool)
                    for level in ("explicit", "inferred")}
        self._cache_dir = Path(cache_dir or os.environ.get("MSA_TEXT_CACHE_DIR")
                               or Path(__file__).resolve().parents[2] / "runtime" / "cache")
        self.X = self.vocab = self.idf = None
        if not self._load_cache():
            self._build()
            self._save_cache()

    # ------------------------------------------------------------------ TF-IDF
    def _fingerprint(self) -> str:
        h = hashlib.sha1()
        h.update(str(len(self.df)).encode())
        for pid in self.df.product_id.astype(str):
            h.update(pid.encode()); h.update(b"|")
        # Băm toàn bộ văn bản index: đổi cách dựng doc_text (vd thêm từ khoá
        # articleType) là cache TF-IDF cũ tự hết hạn, không dùng nhầm.
        for d in self.docs:
            h.update(d.encode()); h.update(b"|")
        return h.hexdigest()[:16]

    def _build(self):
        from sklearn.feature_extraction.text import TfidfVectorizer
        vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, token_pattern=r"(?u)\b\w+\b")
        self.X = vec.fit_transform(self.docs).tocsr()
        self.vocab = dict(vec.vocabulary_)
        self.idf = np.asarray(vec.idf_, dtype=float)

    def _save_cache(self):
        try:
            from scipy import sparse
            self._cache_dir.mkdir(parents=True, exist_ok=True)
            sparse.save_npz(self._cache_dir / "tfidf_X.npz", self.X)
            (self._cache_dir / "tfidf_meta.json").write_text(json.dumps(
                {"fingerprint": self._fingerprint(), "vocab": self.vocab,
                 "idf": self.idf.tolist()}), encoding="utf-8")
        except Exception:  # noqa: BLE001 - cache hỏng không được làm sập tìm kiếm
            pass

    def _load_cache(self) -> bool:
        try:
            meta_p = self._cache_dir / "tfidf_meta.json"
            x_p = self._cache_dir / "tfidf_X.npz"
            if not (meta_p.exists() and x_p.exists()):
                return False
            meta = json.loads(meta_p.read_text(encoding="utf-8"))
            if meta.get("fingerprint") != self._fingerprint():
                return False
            from scipy import sparse
            X = sparse.load_npz(x_p).tocsr()
            if X.shape[0] != len(self.df):
                return False
            self.X, self.vocab = X, {k: int(v) for k, v in meta["vocab"].items()}
            self.idf = np.asarray(meta["idf"], dtype=float)
            return True
        except Exception:  # noqa: BLE001
            return False

    def _query_vec(self, q_norm: str):
        """Vector TF-IDF của câu hỏi (1-2gram, sublinear, chuẩn hoá L2) — khớp sklearn."""
        from scipy import sparse
        toks = re.findall(r"\b\w+\b", q_norm)
        grams = toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]
        counts: dict[int, int] = {}
        for g in grams:
            j = self.vocab.get(g)
            if j is not None:
                counts[j] = counts.get(j, 0) + 1
        if not counts:
            return sparse.csr_matrix((1, len(self.vocab))), toks
        idx = np.array(sorted(counts))
        vals = (1.0 + np.log([counts[j] for j in idx])) * self.idf[idx]
        norm = float(np.linalg.norm(vals)) or 1.0
        return sparse.csr_matrix((vals / norm, (np.zeros(len(idx)), idx)),
                                 shape=(1, len(self.vocab))), toks

    def _coverage(self, toks: list[str]) -> np.ndarray:
        """Độ phủ từ khoá đơn có trọng số IDF; từ lạ (không có trong catalog)
        tính IDF tối đa ở mẫu số nên câu rác bị điểm phủ thấp."""
        stop = {"khong", "cua", "cho", "va", "la", "co", "duoi", "tren", "toi", "da",
                "qua", "it", "nhat", "tu", "nghin", "ngan", "trieu", "k", "tr",
                "tim", "mua", "ban", "shop", "oi", "a", "nhe", "voi", "the", "nao"} | _INTENT_TOKENS
        uniq = [t for t in dict.fromkeys(toks) if t not in stop and not t.isdigit()]
        if not uniq:
            return np.zeros(len(self.df))
        max_idf = float(self.idf.max()) if len(self.idf) else 1.0
        cols, weights, denom = [], [], 0.0
        for t in uniq:
            j = self.vocab.get(t)
            if j is None:
                denom += 2.5 * max_idf  # từ lạ phạt nặng: câu rác chứa từ không có trong catalog
            else:
                cols.append(j); weights.append(self.idf[j]); denom += self.idf[j]
        if not cols or denom == 0:
            return np.zeros(len(self.df))
        present = (self.X[:, cols] > 0).astype(float)
        return np.asarray(present @ np.array(weights)).ravel() / denom

    def mask(self, f: Filters) -> np.ndarray:
        d = self.df
        m = np.ones(len(d), bool)
        if f.product_type:
            m &= (d.product_type == f.product_type).to_numpy()
        if f.sub_category:
            m &= (d.sub_category == f.sub_category).to_numpy()
        if f.colors:
            want = {color_family(c) or _n(c) for c in f.colors}
            m &= np.array([bool(fs & want) for fs in self.fam])
        if f.gender:
            ok = {f.gender} | ({"Unisex"} if f.include_unisex else set())
            m &= d.gender.isin(ok).to_numpy()
        if f.price_min is not None or f.price_max is not None:
            p = pd.to_numeric(d.price, errors="coerce")
            pm = p.notna()  # SP không có giá bị loại khi người dùng lọc giá
            if f.price_min is not None:
                pm &= p >= f.price_min
            if f.price_max is not None:
                pm &= p <= f.price_max
            m &= pm.to_numpy()
        if f.size:
            s = _n(str(f.size))
            m &= np.array([s in {_n(str(x)) for x in (sz or [])} for sz in d.sizes])
        return m

    def search_with_notes(self, query: str, k: int = 10,
                          filters: Filters | None = None) -> tuple[list[dict], list[str]]:
        f = filters or Filters()
        notes: list[str] = []
        # Catalog chưa có giá/size: bỏ điều kiện, ghi chú rõ, vẫn trả kết quả gần nhất.
        if (f.price_min is not None or f.price_max is not None) and not self.has_price:
            f = Filters(**{**f.__dict__, "price_min": None, "price_max": None})
            notes.append("Catalog hiện chưa có dữ liệu giá nên hệ thống bỏ điều kiện giá "
                         "và trả sản phẩm gần nhất; giá sẽ bổ sung khi có dữ liệu thật.")
        if f.size and not self.has_sizes:
            f = Filters(**{**f.__dict__, "size": None})
            notes.append("Catalog hiện chưa có dữ liệu size nên hệ thống bỏ điều kiện size "
                         "và trả sản phẩm gần nhất.")
        m = self.mask(f)
        if not m.any():
            return [], notes
        # Tách ý định/lịch sự + kiểu dáng mềm khỏi truy vấn lõi (v7).
        q_core, soft = clean_search_query(query or "")
        qf = parse_filters_vi(query or "")
        bonus = np.zeros(len(self.df))
        if qf.colors:
            bonus += 0.05 * np.array([bool(fs & set(qf.colors)) for fs in self.fam])
        if qf.product_type:
            bonus += 0.05 * (self.df.product_type == qf.product_type).to_numpy()
        bonus += 0.02 * np.minimum(self._own_reviews, 20) / 20.0 + 0.01 * self._has_image
        # Kiểu sản phẩm con khách nêu rõ (áo len/áo khoác/quần jean...) là khe
        # quan trọng: cộng điểm mạnh cho sản phẩm đúng kiểu, không để sản phẩm
        # khác kiểu chỉ khớp màu chen lên; nới lỏng cũng không được làm rơi khe này.
        q_norm = _n(query or "")
        subtype_label, subtype_match = None, None
        for phrase in sorted(SUBTYPES, key=len, reverse=True):
            if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", q_norm):
                subtype_label = SUBTYPES[phrase][0]
                # Bằng chứng kiểu con lấy từ articleType/tiêu đề thật, không
                # lấy từ khoá index chung chung (mọi áo nhóm top đều có chữ
                # "áo thun" trong văn bản index nên khớp kiểu bị loãng).
                articles, title_pat = _SUBTYPE_EVIDENCE[phrase]
                subtype_match = np.array([
                    ((sp or {}).get("articleType") in articles
                     if isinstance(sp, dict) else False)
                    or bool(re.search(title_pat, _n(t or "")))
                    for t, sp in zip(self.df.title, self.df.specs)], dtype=bool)
                bonus += 0.25 * subtype_match
                break

        # Thuộc tính quan trọng (tay dài/ngắn, kiểu cổ, mũ, độ dài): đúng
        # được cộng mạnh, sai bị phạt rõ — không rơi khi nới lỏng vì điểm
        # thuộc tính nằm trong bonus dùng cho mọi bậc thang nới lỏng.
        attrs = parse_attributes(q_norm)
        attr_match: dict[str, np.ndarray] = {}
        attr_explicit_match: dict[str, np.ndarray] = {}
        for dim, value in attrs.items():
            exp_m = self._attr[dim][value]["explicit"]
            inf_m = self._attr[dim][value]["inferred"]
            exp_opp = np.zeros(len(self.df), bool)
            inf_opp = np.zeros(len(self.df), bool)
            for other in ATTRIBUTE_LABELS[dim][1]:
                if other != value:
                    exp_opp |= self._attr[dim][other]["explicit"]
                    inf_opp |= self._attr[dim][other]["inferred"]
            bonus += 0.45 * exp_m + 0.20 * inf_m - 0.45 * exp_opp - 0.40 * inf_opp
            attr_match[dim] = exp_m | inf_m
            attr_explicit_match[dim] = exp_m

        def _score(core: str, min_cov: float) -> np.ndarray:
            q = expand_synonyms((core + " " + soft).strip())
            if not q:
                return np.where(m, bonus, -np.inf)
            qv, _ = self._query_vec(q)
            sims = np.asarray((self.X @ qv.T).todense()).ravel()
            coverage = self._coverage(re.findall(r"\b\w+\b", core))
            relevant = (sims >= self.MIN_SIM) & (coverage >= min_cov)
            return np.where(m & relevant, sims + bonus, -np.inf)

        score = _score(q_core, self.MIN_COVERAGE)
        n_ok = int(np.isfinite(score).sum())
        if n_ok == 0 and q_core:
            # Thang nới lỏng dần điều kiện phụ thay vì báo trống ngay, nhưng chỉ
            # khi câu có từ neo sản phẩm nhận diện được; câu rác không neo
            # ("xyzabc không tồn tại") giữ nguyên bị loại như v5.
            core_toks = re.findall(r"\b\w+\b", q_core)
            anchors = [t for t in core_toks if t in _ANCHOR_TOKENS]
            if anchors:
                # Bậc 1: hạ ngưỡng phủ, giữ nguyên truy vấn lõi.
                score = _score(q_core, 0.30)
                n_ok = int(np.isfinite(score).sum())
                if n_ok:
                    notes.append("Mình nới lỏng một phần điều kiện phụ để trả sản phẩm "
                                 "gần nhất với mô tả của bạn.")
            if n_ok == 0 and len(anchors) >= 1 and len(anchors) < len(core_toks):
                # Bậc 2: chỉ giữ từ neo (loại/màu/chất liệu nhận diện được),
                # bỏ thuộc tính lạ catalog không có dữ liệu để khớp.
                score = _score(" ".join(dict.fromkeys(anchors)), self.MIN_COVERAGE)
                n_ok = int(np.isfinite(score).sum())
                if n_ok:
                    notes.append("Catalog chưa có dữ liệu cho một phần mô tả phụ nên mình "
                                 "trả sản phẩm gần nhất theo loại/màu bạn nêu.")
        if n_ok == 0:
            if q_core:
                notes.append("Chưa thấy sản phẩm đủ liên quan với mô tả này; "
                             "bạn thử mô tả loại sản phẩm, màu hoặc kiểu dáng cụ thể hơn nhé.")
            return [], notes
        idx = np.argsort(-score, kind="stable")[: min(k, n_ok)]
        attr_desc = " ".join(ATTRIBUTE_LABELS[d][1][v] for d, v in attrs.items())
        combo_ok = np.ones(len(self.df), bool)
        if subtype_match is not None:
            combo_ok &= subtype_match
        for dim in attrs:
            combo_ok &= attr_match[dim]
        if (subtype_label or attrs) and not combo_ok[idx].any():
            # Không có đúng tổ hợp kiểu + thuộc tính khách nêu: nói rõ,
            # không lặng lẽ trả sản phẩm sai thuộc tính như thể khớp
            # (vd chưa có áo thun dài tay có cổ thì phải báo, gợi ý gần nhất
            # là áo dài tay có cổ).
            want = " ".join(x for x in (subtype_label, attr_desc) if x)
            if not subtype_label:
                want = "sản phẩm " + want
            notes.append(f"Catalog chưa có {want} đúng tổ hợp như mô tả của bạn; "
                         "đây là các gợi ý gần nhất, chưa phải đúng loại bạn tìm.")
        elif attrs and any(attr_match[d][idx].any()
                           and not attr_explicit_match[d][idx].any()
                           for d in attrs):
            # Đúng thuộc tính nhưng chỉ suy luận theo loại sản phẩm: nói rõ
            # mức bằng chứng vì catalog không có trường thuộc tính cấu trúc.
            notes.append("Catalog không có trường dữ liệu riêng cho "
                         + ", ".join(ATTRIBUTE_LABELS[d][0] for d in attrs)
                         + " nên phần này được suy luận theo loại sản phẩm; "
                         "bạn xem ảnh để chắc chắn trước khi chọn.")
        out = []
        for i in idx:
            r = self.df.iloc[i]
            out.append({"product_id": r.product_id, "title": r.title, "price": None if pd.isna(r.price) else r.price,
                        "score": round(float(score[i]), 6), "image": (r.image_paths or [None])[0],
                        "product_type": r.product_type, "sub_category": r.sub_category, "colors": list(r.colors or []),
                        "gender": r.gender, "sizes": list(r.sizes or [])})
        return out, notes

    def search(self, query: str, k: int = 10, filters: Filters | None = None) -> list[dict]:
        return self.search_with_notes(query, k=k, filters=filters)[0]

    def relevance(self, query: str) -> float:
        """Độ giống ngữ nghĩa truy vấn–catalog trong [0,1] cho lớp NLU chấm
        điểm ý định: điểm TF-IDF cao nhất của truy vấn lõi đã làm sạch.
        Câu rác/ngoài phạm vi gần 0; mô tả sản phẩm thật cao rõ rệt."""
        core, soft = clean_search_query(query or "")
        q = expand_synonyms((core + " " + soft).strip())
        if not q:
            return 0.0
        qv, _ = self._query_vec(q)
        if qv.nnz == 0:
            return 0.0
        sims = np.asarray((self.X @ qv.T).todense()).ravel()
        return float(sims.max()) if len(sims) else 0.0
