# repo: src/msa/nlu.py
"""Lớp hiểu ngôn ngữ (NLU) của chatbot MSA — v7.

Mục tiêu: hiểu câu khách gõ tự nhiên, vòng vo, thiếu chủ ngữ, không dấu,
sai chính tả nhẹ, tiếp nối ngữ cảnh — bằng suy luận nhiều tầng có điểm số,
không vá từng câu bằng luật rời rạc. Luật từ khoá chỉ là MỘT tín hiệu trong
hệ điểm; quyết định cuối cùng cộng dồn từ:

  1. Chuẩn hoá tiếng Việt (bỏ dấu, teencode) + sửa chính tả nhẹ theo từ điển
     thời trang (difflib, chỉ sửa khi rất giống một từ neo đã biết).
  2. Trích xuất khe thông tin (slots): loại sản phẩm, màu, giới tính, kiểu
     dáng, nhu cầu sử dụng, điều kiện giá, chỉ định ngữ cảnh (cái đầu tiên /
     cái thứ 2 / nó / 3 cái đầu).
  3. Chấm điểm ý định từ nhiều tín hiệu: mẫu câu hỏi, động từ ý định, khe
     thông tin hiện diện, ngữ cảnh hội thoại, điểm giống ngữ nghĩa của truy
     vấn với catalog (tiêm từ TextSearcher), và điểm của Router luật cũ.
  4. Quyết định: ý định điểm cao nhất thắng nếu vượt ngưỡng và hơn ý định
     thứ hai một khoảng; thiếu thông tin thì suy mặc định hợp lý và NÓI RÕ
     mình đang hiểu thế nào; chỉ hỏi lại (clarify) khi thật sự không đủ căn cứ.

Ý định: search (tìm sản phẩm), visual (tìm bằng ảnh), qa (hỏi đánh giá),
compare (so sánh/chọn tốt nhất), chitchat (chào hỏi), info (hỏi thông tin
hệ thống/danh mục/giá/cách dùng), about (hỏi ai làm ra hệ thống),
out_of_catalog (nhóm hàng catalog thời trang chưa có: kính cận, chăm sóc
da/mỹ phẩm…), ood (ngoài phạm vi), clarify (mơ hồ).
Chạy hoàn toàn khi Gemini mock; khi có LLM thật, LLM chỉ
cần thay/tăng tín hiệu chấm điểm, kiến trúc khe + quyết định giữ nguyên
(xem docs/NLU_ARCHITECTURE.md).
"""
from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field

from msa.api.text_search import (
    ATTRIBUTE_LABELS, _STYLE_SOFT, clean_search_query, parse_attributes,
    parse_filters_vi, parse_price_vi,
)
from msa.textnorm import normalize

INTENTS = ("search", "visual", "qa", "compare", "chitchat", "info", "about",
           "out_of_catalog", "ood", "clarify")

# --- Từ điển neo thời trang cho sửa chính tả nhẹ + nhận diện khe ----------
_TYPE_WORDS = {  # từ -> (product_type, nhãn tiếng Việt)
    "giay": ("footwear", "giày"), "dep": ("footwear", "dép"),
    "sandal": ("footwear", "dép sandal"), "sneaker": ("footwear", "giày sneaker"),
    "boot": ("footwear", "giày boot"), "ao": ("clothing", "áo"),
    "quan": ("clothing", "quần"), "vay": ("clothing", "váy"),
    "dam": ("clothing", "đầm"), "mu": ("headwear", "mũ"),
    "non": ("headwear", "nón"), "tui": ("accessory", "túi"),
    "balo": ("accessory", "balo"), "kinh": ("accessory", "kính"),
    "nhan": ("accessory", "nhẫn"), "vong": ("accessory", "vòng"),
    "that": ("accessory", "thắt lưng"),
}
_COLOR_WORDS = {"den": "đen", "trang": "trắng", "do": "đỏ", "hong": "hồng",
                "xanh": "xanh", "vang": "vàng", "nau": "nâu", "xam": "xám",
                "tim": "tím", "cam": "cam", "be": "be", "kem": "kem",
                "bac": "bạc", "navy": "navy"}
_STYLE_LABELS = {"co co": "có cổ", "co tron": "cổ tròn", "co tim": "cổ tim",
                 "co vuong": "cổ vuông", "co be": "cổ bẻ", "co duc": "cổ đức",
                 "co cao": "cổ cao", "khong co": "không cổ", "co polo": "cổ polo",
                 "tay dai": "tay dài", "dai tay": "tay dài", "tay ngan": "tay ngắn",
                 "ngan tay": "tay ngắn", "tay lo": "tay lỡ", "khong tay": "không tay",
                 "tay phong": "tay phồng", "coc tay": "tay ngắn",
                 "sat nach": "không tay", "co chu v": "cổ tim",
                 "co mu": "có mũ", "khong mu": "không mũ",
                 "co non": "có mũ", "khong non": "không mũ",
                 "quan dai": "quần dài", "quan ngan": "quần ngắn",
                 "vay dai": "váy dài", "vay ngan": "váy ngắn",
                 "dam dai": "đầm dài", "dam ngan": "đầm ngắn",
                 "dang dai": "dáng dài", "dang ngan": "dáng ngắn", "form rong": "form rộng",
                 "dang rong": "dáng rộng", "form om": "form ôm", "dang om": "dáng ôm",
                 "co gian": "co giãn", "thoang mat": "thoáng mát",
                 "mem min": "mềm mịn", "day dan": "dày dặn"}
_STYLE_WORDS = {  # cụm kiểu dáng -> nhãn hiển thị
    **{k: _STYLE_LABELS.get(k, k) for k in _STYLE_SOFT},
    "so mi": "sơ mi", "polo": "polo", "thun": "thun", "khoac": "khoác",
    "hoodie": "hoodie", "jean": "jean", "short": "short", "hoa": "hoa",
    "ke": "kẻ", "soc": "sọc", "tron": "trơn", "cao got": "cao gót",
    "luoi trai": "lưỡi trai", "deo cheo": "đeo chéo", "xach tay": "xách tay",
}
# Kiểu sản phẩm con / chất liệu là khe quan trọng riêng, không gộp vào kiểu
# dáng mềm: "áo len" khác hẳn "áo polo" dù cùng màu. Cụm -> nhãn hiển thị.
_SUBTYPE_WORDS = {
    "ao len": "len", "ao ni": "nỉ", "ao hoodie": "hoodie", "hoodie": "hoodie",
    "ao khoac": "khoác", "ao so mi": "sơ mi", "so mi": "sơ mi",
    "ao thun": "thun", "ao phong": "thun", "ao polo": "polo",
    "quan jean": "jean", "quan bo": "jean", "chan vay": "chân váy",
    # v15: trang sức CÓ thật trong catalog (nhẫn/vòng/bông tai ViMRHP) —
    # nhận diện nguyên cụm, "trang" không phải màu trắng.
    "trang suc": "trang sức", "vong co": "vòng cổ", "vong tay": "vòng tay",
    "bong tai": "bông tai", "day chuyen": "dây chuyền",
    "quan short": "short", "mu luoi trai": "lưỡi trai",
    "giay cao got": "cao gót", "giay sneaker": "sneaker",
    "dep sandal": "sandal", "tui xach": "xách",
}
_NEED_WORDS = {
    "di bo": "đi bộ nhiều", "chay bo": "chạy bộ", "em chan": "êm chân",
    "di lam": "đi làm", "di hoc": "đi học", "du tiec": "dự tiệc",
    "mua dong": "mùa đông", "mua he": "mùa hè", "the thao": "thể thao",
    "ben": "bền", "thoang": "thoáng mát", "nhe": "nhẹ", "am": "ấm",
    "chong nuoc": "chống nước", "de phoi do": "dễ phối đồ",
    "dam cuoi": "đám cưới", "troi lanh": "trời lạnh",
}
_LEXICON = (set(_TYPE_WORDS) | set(_COLOR_WORDS) | {"nam", "nu", "thun",
            "khoac", "jean", "sneaker", "sandal", "polo", "hoodie", "hoa",
            "len", "ni", "sweater", "ben", "em", "tot", "dep", "re", "gia",
            "size"})
# Từ thường gặp không được "sửa" sang từ neo (tránh sửa sai).
_COMMON = {"muon", "chon", "mau", "minh", "tim", "xem", "giup", "cai",
           "nao", "khong", "duoc", "the", "nay", "kia", "cho", "voi",
           "cua", "la", "co", "va", "thi", "sao", "nhieu", "it", "hon",
           "nhat", "tot", "dep", "ben", "em", "re", "gia", "bao", "may",
           "giam", "khuyen", "ship", "hang", "tang", "mac", "troi", "lanh",
           "doi", "lay", "them", "nua", "khac", "giong", "nhu", "trong",
           # v14: từ chức năng/chủ đề thật không được "sửa" sang từ neo —
           # "chăm sóc da" từng bị sửa "cham"→"cam" rồi hiểu thành "cam sọc".
           "cham", "soc", "can", "ban", "lam", "nguoi", "sinh", "tao",
           "danh", "muc", "loai", "nhung", "san", "pham", "duong", "my",
           "kinh", "thuoc", "cung", "cap", "thong", "tin", "he", "thong",
           "cach", "dung", "su", "huong", "dan", "ai", "nhom", "sinh",
           "vien", "do", "an", "chat", "bot", "tro", "ly",
           "trang", "suc", "dong", "thoai", "gia", "dung", "dien"}

_QA_PATTERNS = [
    (r"chat luong|danh gia|review|nhan xet|phan hoi", 2.2),
    (r"co (ben|tot|em|on|dep|thoai mai|dang|nen mua|bi|hong|rach|phai mau)", 2.0),
    (r"(ben|em|tot|on|thoai mai) khong|the nao|ra sao|dung (duoc|lau|ben)", 1.6),
    (r"nguoi (ta|dung|mua) (noi|danh gia|nhan xet)|khach (noi|danh gia)", 2.0),
    (r"size|kich co|vua (khong|chan)|form (to|nho|chuan)", 1.2),
    (r"dau chan|moi (mat|chan)|chat lieu|ra sao|\bnong khong\b|\bam khong\b|\bmat khong\b", 1.8),
    (r"thi sao|giam gia|khuyen mai|uu dai|bao nhieu tien", 1.6),
]
_COMPARE_PATTERNS = [
    (r"so sanh|khac nhau|khac gi|hon kem", 2.6),
    (r"(tot|phu hop|dang mua|nen mua|nen chon|re|ben|em|dep|am|thoang|nhe|mem) nhat", 2.6),
    (r"\bnao\b.{0,28}\bnhat\b|\bnen (mua|chon|lay)\b", 2.4),
    (r"\b(re|tot|ben|em|dep|am|thoang) hon\b|chon gi\b|mac gi\b", 2.0),
    (r"(cai|doi|chiec|mau) nao (tot|ben|em|dang mua|phu hop|nen)", 2.4),
    (r"nen (mua|chon|lay) (cai|doi|chiec|mau) nao|chon giup|goi y (cai|doi|mau)", 2.4),
    (r"\b\d+\s*(cai|doi|chiec|mau) dau\b", 1.2),
]
_SEARCH_PATTERNS = [
    (r"\b(tim|kiem|cho xem|xem mau|co mau|con mau|muon mua|muon chon|can mua|can tim|lay cho|dat mua)\b", 1.8),
    (r"\b(muon|can|thich|dinh)\b.{0,20}\b(ao|giay|quan|vay|dam|mu|non|tui|dep|balo|kinh)\b", 1.8),
    (r"\bnao khong\b|\bcon khong\b|\bco ban\b", 1.0),
    # v15: hỏi tiếp chuyển nhóm hàng "thế còn X thì sao / còn X không".
    (r"^(the )?con .+\b(thi sao|sao|khong|ko|k)\b", 2.0),
]
_OOD_PATTERNS = [
    (r"\b(thoi tiet|gia (vang|xang|co phieu)|co phieu|chung khoan|bitcoin|ty gia|bong da|ty so)\b", 3.0),
    (r"\b(lap trinh|python|java|nau an|cach nau|cong thuc|mon an|chinh tri|bau cu|phuong trinh|ve may bay|khach san)\b", 3.0),
    (r"\b(dien thoai|iphone|laptop|xe may|o to|bai hat|ca si|benh|thuoc|bac si|tu vi|so xo)\b", 3.0),
    (r"\b(ship|giao hang|van chuyen|phi ship)\b", 2.6),
]
_GREET_PATTERNS = [
    (r"^(xin )?chao\b|^hi\b|^hello|^alo\b|cam on|tam biet", 2.6),
    (r"ban (lam duoc gi|co the lam gi)|gioi thieu (ban than|he thong)", 2.6),
]
# v14: hỏi thông tin hệ thống/danh mục — trả lời danh mục thật kèm số lượng,
# không trả thẻ sản phẩm ngẫu nhiên ("bạn bán những sp gì" từng ra 1 sản phẩm).
_INFO_PATTERNS = [
    (r"\b(ban|shop|cua hang|he thong) (dang )?ban (nhung |cac )?(san pham|loai|mat hang|do|hang)? ?(gi|nao)\b", 3.4),
    (r"\bban (nhung |cac )?(san pham|loai|mat hang) (gi|nao)\b|\bban gi\b", 3.4),
    (r"\bco (nhung |cac )?(loai|san pham|mat hang|nhom hang|danh muc) (nao|gi)\b", 3.4),
    (r"\bdanh muc\b|\bcatalog co (gi|nhung gi)\b|\bhe thong co (gi|nhung gi)\b", 3.2),
    (r"\bshop co (gi|nhung gi|nhung loai nao)\b|\bcua hang co (gi|nhung gi)\b", 3.2),
    (r"(?<!danh )\bgia (ca )?(the nao|ra sao|sao|bao nhieu)\b|\bbang gia\b", 3.0),
    (r"\bcach (dung|su dung)\b|\bhuong dan\b|\bdung (the nao|ra sao|sao)\b|\bsu dung (the nao|ra sao)\b", 3.0),
    (r"\bban (lam duoc gi|co the lam gi|giup duoc gi)\b", 3.0),
]
# v14: hỏi ai làm ra hệ thống — trả lời trung thực theo README dự án.
# "m" cuối câu là teencode "mày" (ai làm ra m), không phải size M.
_ABOUT_PATTERNS = [
    (r"\bai (la nguoi |da )?(lam|tao|sinh|viet|phat trien) ra (ban|m|may|he thong|chatbot|tro ly)\b", 3.6),
    (r"\b(ban|m|may) (la ai|ten (la )?gi|do ai (lam|tao))\b", 3.4),
    (r"\b(nhom|doi) nao (lam|thuc hien)\b|\bsinh vien nao\b|\bdo an cua ai\b", 3.2),
    (r"\bgioi thieu (ve )?(ban|he thong|do an)\b", 3.0),
]
# v14: nhóm hàng catalog THỜI TRANG hiện chưa có. Nhận diện theo cụm rõ ràng
# để phân biệt "da" chất liệu (thắt lưng da/túi da/giày da vẫn tìm bình
# thường) với "chăm sóc da/mỹ phẩm" (ngoài catalog, không trả thắt lưng da).
# Cụm -> (nhãn nhóm hàng, gợi ý nhóm gần nhất trong catalog hoặc None)
_OUT_OF_CATALOG = {
    "kinh can": ("kính cận", "kính râm/kính mát"),
    "kinh thuoc": ("kính thuốc/kính cận", "kính râm/kính mát"),
    "trong kinh": ("tròng kính cận", "kính râm/kính mát"),
    "kinh ap trong": ("kính áp tròng", "kính râm/kính mát"),
    "cham soc da": ("sản phẩm chăm sóc da", None),
    "duong da": ("sản phẩm dưỡng da", None),
    "my pham": ("mỹ phẩm", None),
    "skincare": ("sản phẩm chăm sóc da (skincare)", None),
    "kem chong nang": ("kem chống nắng", None),
    "kem duong": ("kem dưỡng", None),
    "sua rua mat": ("sữa rửa mặt", None),
    "son moi": ("son môi", None),
    "nuoc hoa": ("nước hoa", None),
    "dau goi": ("dầu gội", None),
    "thuc pham chuc nang": ("thực phẩm chức năng", None),
    "do choi": ("đồ chơi", None),
    "noi that": ("nội thất", None),
    "xe dap": ("xe đạp", None),
    "sach vo": ("sách vở", None),
    # v15: nhóm phổ biến khách hay hỏi tiếp — nhận diện nguyên cụm trước
    # khi trích màu/thuộc tính ("đồng hồ" không phải màu/hồ, "đồ gia dụng"
    # không phải màu đỏ). Catalog đo thật 0 đồng hồ.
    "dong ho deo tay": ("đồng hồ đeo tay", "phụ kiện thời trang"),
    "dong ho": ("đồng hồ", "phụ kiện thời trang"),
    "dien thoai": ("điện thoại", None),
    "do gia dung": ("đồ gia dụng", None),
    "do dien tu": ("đồ điện tử", None),
    "laptop": ("laptop", None),
    "may tinh": ("máy tính", None),
    "tu lanh": ("tủ lạnh", None),
    "may giat": ("máy giặt", None),
    "noi com dien": ("nồi cơm điện", None),
    "xe may": ("xe máy", None),
    "thuc pham": ("thực phẩm", None),
}
_VISUAL_PATTERNS = [(r"giong anh|nhu anh|trong anh|bang anh|anh (nay|minh gui|em gui|gui)", 3.2)]
_CONTEXT_REF = re.compile(
    r"(cai|doi|chiec|ao|giay|mau) (dau tien|thu \d+|thu hai|thu ba|nay|kia|do)"
    r"|\bno\b|\d+\s*(cai|doi|chiec|mau) dau")


@dataclass
class Slots:
    product_type: str | None = None
    product_label: str | None = None
    subtype: str | None = None  # kiểu con/chất liệu: len, khoác, sơ mi, jean...
    colors: list[str] = field(default_factory=list)
    gender: str | None = None
    styles: list[str] = field(default_factory=list)
    # Thuộc tính quan trọng có khe riêng (v11): độ dài tay/kiểu cổ/mũ/độ dài,
    # giá trị là nhãn tiếng Việt, vd {"sleeve": "tay dài", "neckline": "có cổ"}.
    attributes: dict[str, str] = field(default_factory=dict)
    needs: list[str] = field(default_factory=list)
    price_min: float | None = None
    price_max: float | None = None
    context_ref: str | None = None
    # v14: nhóm hàng ngoài catalog (kính cận, chăm sóc da…) + gợi ý gần nhất.
    out_of_catalog: str | None = None
    nearest_category: str | None = None
    query_core: str = ""
    soft_terms: str = ""

    def filled(self) -> int:
        return sum(bool(x) for x in (self.product_type, self.subtype, self.colors,
                                     self.gender, self.styles, self.attributes,
                                     self.needs,
                                     self.price_max, self.price_min,
                                     self.context_ref))

    def describe(self) -> str:
        """Câu 'mình đang hiểu là…' để nói rõ suy luận với khách. Phải phản
        ánh đủ khe đã trích, đặc biệt kiểu con/chất liệu (áo LEN đỏ, không
        được rút thành áo đỏ)."""
        parts = []
        if self.product_label:
            parts.append(self.product_label)
        if self.subtype and self.subtype not in (self.product_label or ""):
            parts.append(self.subtype)
        parts += [c for c in self.colors]
        for s in self.styles:
            if s == self.subtype:
                continue
            # "quần dài" sau nhãn loại "quần" chỉ còn "dài" để khỏi lặp.
            if self.product_label and s.startswith(self.product_label + " ") \
                    and s.split()[1] in ("dài", "ngắn"):
                parts.append(s.split()[1])
            else:
                parts.append(s)
        if self.gender:
            parts.append("nữ" if self.gender == "Women" else "nam")
        if self.needs:
            parts.append("nhu cầu " + ", ".join(self.needs))
        if self.price_max:
            parts.append(f"dưới {int(self.price_max):,}đ".replace(",", "."))
        return " ".join(parts)


@dataclass
class Analysis:
    intent: str
    confidence: float
    scores: dict[str, float]
    slots: Slots
    normalized: str
    corrected: str
    explanation: str = ""
    signals: list[str] = field(default_factory=list)


def _correct_typos(norm: str) -> tuple[str, list[str]]:
    """Sửa chính tả nhẹ: token lạ rất giống một từ neo thời trang thì sửa.
    Chỉ sửa khi độ giống >= 0,82 và token không phải từ thường gặp — thà
    không sửa còn hơn sửa sai ý khách."""
    out, fixes = [], []
    for tok in norm.split():
        if tok in _LEXICON or tok in _COMMON or len(tok) < 3 or tok.isdigit():
            out.append(tok)
            continue
        collapsed = re.sub(r"(.)\1+", r"\1", tok)
        if collapsed != tok and collapsed in _LEXICON:
            out.append(collapsed)
            fixes.append(f"{tok}→{collapsed}")
            continue
        if len(tok) < 4:  # từ ngắn sửa rất dễ sai (thu->thun, nau->nam)
            out.append(tok)
            continue
        m = [c for c in difflib.get_close_matches(tok, _LEXICON, n=3, cutoff=0.82)
             if c[0] == tok[0]][:1]
        if m and m[0] != tok:
            out.append(m[0])
            fixes.append(f"{tok}→{m[0]}")
        else:
            out.append(tok)
    return " ".join(out), fixes


def extract_slots(norm: str, raw: str | None = None) -> Slots:
    """Trích khe thông tin từ câu đã chuẩn hoá (không dấu).

    raw: câu gốc của khách (nếu có) để đọc giá – câu chuẩn hoá đã tách
    "1,5tr" thành "1 5 trieu" nên mất phần thập phân."""
    f = parse_filters_vi(norm)
    if raw:
        f.price_min, f.price_max = parse_price_vi(raw)
    # v15: cụm ghép nhận diện NGUYÊN CỤM trước khi trích màu/loại — bỏ dấu
    # không được biến từ ghép thành màu ("trang sức"→trắng, "đồ chơi"→đỏ).
    masked = norm
    for phrase in sorted(list(_OUT_OF_CATALOG) + ["trang suc"],
                         key=len, reverse=True):
        masked = re.sub(rf"(?<!\w){re.escape(phrase)}(?!\w)", " ", masked)
    slots = Slots(colors=[_COLOR_WORDS.get(c, c) for c in
                          _color_tokens(masked)],
                  gender=f.gender, price_min=f.price_min, price_max=f.price_max)
    # Nhóm hàng ngoài catalog (v14): cụm rõ ràng thắng loại sản phẩm con —
    # "kính cận" không phải tìm kính thường, "chăm sóc da" không phải da
    # chất liệu. Cụm dài nhất khớp trước.
    for phrase, (label, nearest) in sorted(_OUT_OF_CATALOG.items(),
                                           key=lambda kv: -len(kv[0])):
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", norm):
            slots.out_of_catalog = label
            slots.nearest_category = nearest
            break
    # Loại sản phẩm: từ neo xuất hiện sớm nhất trong câu.
    best = None
    for word, (ptype, label) in _TYPE_WORDS.items():
        m = re.search(rf"(?<!\w){word}(?!\w)", masked)
        # "vậy" bỏ dấu trùng "váy": "bán gì vậy" không phải tìm váy. Chỉ tính
        # váy khi từ trước không phải từ hỏi (gì/nào/sao/thế).
        if word == "vay" and m:
            prev = masked[:m.start()].strip().split()
            if prev and prev[-1] in ("gi", "nao", "sao", "the", "thi", "la"):
                m = None
        if m and (best is None or m.start() < best[0]):
            best = (m.start(), ptype, label)
    if best:
        slots.product_type, slots.product_label = best[1], best[2]
    elif f.product_type:
        slots.product_type = f.product_type
    if re.search(r"(?<!\w)trang suc(?!\w)", norm):
        # Trang sức có thật trong catalog (phụ kiện ViMRHP): tìm đúng nhóm.
        slots.product_type, slots.product_label = "accessory", "trang sức"
    for phrase, label in sorted(_SUBTYPE_WORDS.items(), key=lambda kv: -len(kv[0])):
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", norm):
            slots.subtype = label
            break
    for phrase, label in sorted(_STYLE_WORDS.items(), key=lambda kv: -len(kv[0])):
        if phrase == "tron" and "co tron" in norm:
            continue  # "cổ tròn" là kiểu cổ, không phải hoạ tiết trơn
        if phrase == "soc" and not re.search(
                r"\b(ke|ao|quan|vay|dam|thun|polo|so mi|hoodie) soc\b", norm):
            continue  # "sóc" trong "chăm sóc" không phải hoạ tiết sọc (v14)
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", norm) \
                and label not in slots.styles:
            slots.styles.append(label)
    for phrase, label in _NEED_WORDS.items():
        if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", norm) \
                and label not in slots.needs:
            slots.needs.append(label)
    slots.attributes = {dim: ATTRIBUTE_LABELS[dim][1][value]
                        for dim, value in parse_attributes(norm).items()}
    m = _CONTEXT_REF.search(norm)
    if m:
        slots.context_ref = m.group(0)
    slots.query_core, slots.soft_terms = clean_search_query(norm)
    return slots


def _color_tokens(norm: str) -> list[str]:
    # "tìm" (động từ) bỏ dấu trùng "tím": chỉ tính tím khi đứng sau danh từ SP.
    out = []
    for tok in norm.split():
        if tok in _COLOR_WORDS and tok not in out:
            if tok == "tim" and not re.search(
                    r"\b(ao|giay|quan|vay|dam|mu|non|tui|dep|mau|len|ni|khoac|"
                    r"thun|polo|jean|hoodie|mi)\s+tim\b", norm):
                continue
            # "cam" màu chỉ khi sau danh từ sản phẩm/"màu" — tránh nhiễu từ
            # "chăm" bị bỏ dấu/sửa chính tả (v14, ca "chăm sóc da"→"cam sọc").
            if tok == "cam" and not re.search(
                    r"\b(ao|giay|quan|vay|dam|mu|non|tui|dep|mau|len|ni|khoac|"
                    r"thun|polo|jean|hoodie|mi|balo)\s+cam\b", norm):
                continue
            out.append(tok)
    return out


def analyze(text: str, session: dict | None = None,
            semantic_score: float | None = None,
            router_route: str | None = None,
            router_confidence: float = 0.0,
            has_image: bool = False) -> Analysis:
    """Phân tích một lượt khách nhắn thành ý định + khe + điểm từng ý định.

    semantic_score: độ giống ngữ nghĩa truy vấn–catalog trong [0,1] (tiêm từ
    TextSearcher.relevance); router_*: tín hiệu Router luật cũ. Cả hai đều
    chỉ là tín hiệu cộng điểm, không quyết định một mình.
    """
    session = session or {}
    norm = normalize(text or "")
    corrected, fixes = _correct_typos(norm)
    slots = extract_slots(corrected, raw=text)
    scores = {i: 0.0 for i in INTENTS}
    signals: list[str] = []
    if fixes:
        signals.append("sửa chính tả nhẹ: " + ", ".join(fixes))

    def add(intent: str, patterns, why: str):
        for pat, w in patterns:
            if re.search(pat, corrected):
                scores[intent] += w
                signals.append(f"{why}: /{pat[:28]}…/ +{w}")

    add("qa", _QA_PATTERNS, "mẫu hỏi đánh giá")
    add("compare", _COMPARE_PATTERNS, "mẫu so sánh/tốt nhất")
    add("search", _SEARCH_PATTERNS, "mẫu tìm/mua")
    add("ood", _OOD_PATTERNS, "chủ đề ngoài phạm vi")
    add("chitchat", _GREET_PATTERNS, "chào hỏi")
    add("info", _INFO_PATTERNS, "hỏi thông tin hệ thống/danh mục")
    add("about", _ABOUT_PATTERNS, "hỏi ai làm ra hệ thống")
    if slots.out_of_catalog:
        scores["out_of_catalog"] += 3.6
        signals.append(f"nhóm hàng ngoài catalog={slots.out_of_catalog} +3.6")
    add("visual", _VISUAL_PATTERNS, "nhắc tới ảnh")

    # Khe thông tin: có loại/màu/kiểu dáng = mô tả sản phẩm -> tìm kiếm;
    # có nhu cầu + hỏi chọn = so sánh; chỉ định ngữ cảnh + hỏi tính chất = qa.
    if slots.product_type:
        scores["search"] += 1.6
        signals.append(f"khe loại sản phẩm={slots.product_label} +1.6 search")
    if slots.colors:
        scores["search"] += 0.7
    if slots.styles:
        scores["search"] += 0.5
    if slots.needs and scores["compare"] > 0:
        scores["compare"] += 0.8
        signals.append("khe nhu cầu + hỏi chọn +0.8 compare")
    if slots.price_max or slots.price_min:
        scores["search"] += 0.6
    has_context = bool(session.get("last_results") or session.get("current_product_id"))
    if slots.context_ref and has_context:
        scores["qa"] += 1.2
        if re.search(r"\d+\s*(cai|doi|chiec|mau) dau", corrected):
            scores["compare"] += 1.6
        signals.append("chỉ định ngữ cảnh + có kết quả trước +1.2 qa")
    elif slots.context_ref and not slots.product_type:
        scores["clarify"] += 1.4
        signals.append("chỉ định ngữ cảnh nhưng chưa có sản phẩm nào +1.4 clarify")
    if has_image:
        scores["visual"] += 4.0
        signals.append("có ảnh đính kèm +4.0 visual")

    # Tín hiệu ngữ nghĩa catalog: truy vấn giống catalog thì nghiêng về tìm
    # kiếm; không giống chút nào và không khe nào thì nghiêng mơ hồ/ngoài phạm vi.
    if semantic_score is not None:
        if semantic_score >= 0.12:
            scores["search"] += 1.2
            signals.append(f"giống catalog {semantic_score:.2f} +1.2 search")
        elif semantic_score >= 0.05:
            scores["search"] += 0.5
        elif slots.filled() == 0:
            scores["clarify"] += 0.8
            signals.append(f"giống catalog thấp {semantic_score:.2f}, không khe +0.8 clarify")

    # Tín hiệu Router luật cũ (một phiếu, không phải quyết định cuối).
    route_map = {"search": "search", "qa": "qa", "compare": "compare",
                 "gemini_ood": "ood", "gemini_chitchat": "chitchat",
                 "clarify": "clarify"}
    if router_route in route_map:
        w = 0.8 * max(router_confidence, 0.3)
        scores[route_map[router_route]] += w
        signals.append(f"router cũ={router_route} +{w:.2f}")

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    top, top_score = ranked[0]
    second = ranked[1][1]
    # Ngoài phạm vi rõ ràng thắng cả ngữ cảnh sản phẩm đang xem.
    if scores["ood"] >= 3.0 and not slots.product_type:
        top, top_score = "ood", scores["ood"]
    # v14: nhóm hàng ngoài catalog / hỏi thông tin / hỏi ai làm ra thắng tìm
    # kiếm thường — "có kính cận k" không tìm kính, "bạn bán những sp gì"
    # không trả thẻ sản phẩm ngẫu nhiên, kể cả khi khe loại sản phẩm có mặt.
    if slots.out_of_catalog and not has_image:
        top, top_score = "out_of_catalog", scores["out_of_catalog"]
    elif scores["about"] >= 3.0 and not has_image:
        top, top_score = "about", scores["about"]
    elif scores["info"] >= 3.0 and not has_image \
            and scores["qa"] < 3.0 and scores["ood"] < 3.0 \
            and scores["compare"] < 3.0:
        # Hỏi đánh giá/so sánh/ngoài phạm vi rõ ràng vẫn thắng mẫu info
        # chung chung ("đánh giá thế nào" không phải hỏi thông tin hệ thống).
        top, top_score = "info", scores["info"]
    if len(corrected.split()) <= 2 and not slots.colors and not slots.styles \
            and scores["qa"] == 0 and scores["compare"] == 0 and scores["ood"] == 0:
        scores["clarify"] += 2.0
        signals.append("câu cực ngắn, một từ mơ hồ +2.0 clarify")
        ranked = sorted(scores.items(), key=lambda kv: -kv[1])
        top, top_score = ranked[0]
        second = ranked[1][1]
    # Câu quá ngắn/mơ hồ không khe, không ngữ cảnh -> hỏi lại.
    if top == "qa" and not has_context and not slots.product_type:
        top = "clarify"  # hỏi tiếp nối nhưng chưa có sản phẩm nào để hỏi về
    if top_score < 1.2 or (top == "search" and not slots.product_type
                           and not slots.colors and semantic_score is not None
                           and semantic_score < 0.05):
        top = "clarify"
    confidence = round(min(0.97, 0.45 + 0.11 * top_score
                           + 0.06 * max(top_score - second, 0)), 3) \
        if top != "clarify" else 0.35
    desc = slots.describe()
    # Dòng hiểu ý không được trống/cụt ("Mình hiểu bạn muốn tìm.") — v14:
    # không trích được khe nào thì không hiện dòng này.
    explanation = ""
    if top == "visual":
        explanation = "Mình hiểu bạn muốn tìm mẫu giống ảnh."
    elif top in ("search", "compare", "qa") and desc:
        explanation = (f"Mình hiểu bạn muốn "
                       f"{ {'search': 'tìm', 'compare': 'so sánh chọn', 'qa': 'hỏi đánh giá'}[top] }"
                       f" {desc}.")
    return Analysis(intent=top, confidence=confidence, scores=
                    {k: round(v, 2) for k, v in scores.items()},
                    slots=slots, normalized=norm, corrected=corrected,
                    explanation=explanation, signals=signals)
