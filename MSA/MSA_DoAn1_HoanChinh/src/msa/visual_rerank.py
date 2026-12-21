# repo: src/msa/visual_rerank.py
"""Xếp hạng lại kết quả tìm ảnh bằng thuộc tính (v12).

Lỗi thật Trung báo 16/12 22:52: gửi ảnh áo henley DÀI TAY màu xanh rêu,
hỏi "tìm loại áo này", kết quả đầu là polo NGẮN tay và áo thun ngắn tay.
Nguyên nhân: DINOv2-S so embedding toàn cục — giống dáng người/nền/màu
hơn là thuộc tính loại áo, độ dài tay, cổ henley. Đo catalog thật:
0 sản phẩm henley, 0 tiêu đề "long sleeve" — catalog không có đúng loại
henley dài tay, nên hệ thống phải (a) ưu tiên ứng viên cùng thuộc tính
trong khả năng thật và (b) ghi chú rõ đây là gợi ý gần nhất, khác điểm
nào, không trình bày như khớp loại.

Tín hiệu dùng được và kiểm chứng được (không bịa khả năng nhận diện):
1. Chữ kèm ảnh: khách mô tả thêm ("áo dài tay màu xanh rêu") thì trích
   thuộc tính/màu bằng chính lớp NLU/text_search như tìm chữ.
2. Độ dài tay suy từ ảnh: tỉ lệ điểm ảnh màu da ở hai vùng tay hai bên
   thân. Đo trên 240 ảnh catalog có nhãn suy luận theo loại (16/12):
   dài tay (Sweaters/Jackets/Kurtas/Sweatshirts) trung vị da vùng tay
   0,038; ngắn tay (Tshirts) trung vị 0,160. Ngưỡng bảo thủ: < 0,07 ->
   nghiêng dài tay, > 0,12 -> nghiêng ngắn tay, ở giữa = không kết luận.
   Đây là tín hiệu yếu, chỉ dùng cộng/trừ điểm xếp hạng, không lọc cứng,
   và ghi rõ mức bằng chứng. Ảnh không có người/vùng tay không rõ thì
   tín hiệu tự tắt (vùng da gần 0 ở cả hai bên kèm ít da toàn ảnh).
3. Màu chủ đạo vùng thân áo so với họ màu của ứng viên trong catalog.
4. Bằng chứng thuộc tính ứng viên hai mức explicit/inferred sẵn có
   (msa.api.text_search.product_attributes).

Giới hạn: chưa có model nhận diện thuộc tính (cổ henley, chất liệu) nên
không khẳng định nhận ra henley; muốn chắc cần gán nhãn thuộc tính cho
catalog hoặc model thuộc tính riêng — ghi trong docs.
"""
from __future__ import annotations

import numpy as np

from msa.api.text_search import (ATTRIBUTE_LABELS, color_family,
                                 parse_attributes, product_attributes)
from msa.textnorm import normalize

# Trọng số cộng vào điểm giống ảnh (cosine ~0,5–0,95) khi xếp hạng lại.
W_SLEEVE_MATCH = 0.06
W_SLEEVE_MISMATCH = -0.08
W_ATTR_MATCH = 0.04
W_ATTR_MISMATCH = -0.05
W_COLOR_MATCH = 0.03
W_SUBTYPE_MATCH = 0.05

# Họ màu gần nhau (xanh rêu/olive nằm giữa green và grey/brown).
_NEAR_COLORS = {
    "green": {"green", "grey", "brown", "teal"},
    "teal": {"teal", "green", "blue"},
    "grey": {"grey", "green", "black", "white"},
    "brown": {"brown", "green", "beige", "orange"},
    "beige": {"beige", "brown", "white"},
    "blue": {"blue", "teal", "navy"},
    "navy": {"navy", "blue", "black"},
}


def arm_skin_ratio(image) -> float | None:
    """Tỉ lệ da ở hai vùng tay hai bên thân (0–1); None nếu không đo được."""
    try:
        from PIL import Image
        if isinstance(image, (bytes, bytearray)):
            import io
            image = Image.open(io.BytesIO(image))
        a = np.asarray(image.convert("RGB").resize((160, 213)), dtype=float)
    except Exception:  # noqa: BLE001
        return None
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    skin = (r > 95) & (g > 40) & (b > 20) & (r > g) & (r > b) & ((r - g) > 15) & ((r - b) > 20)
    h, w = skin.shape
    if skin.mean() < 0.01:
        return None  # không thấy người/da: tín hiệu tay không đáng tin
    left = skin[int(h * .35):int(h * .95), :int(w * .28)]
    right = skin[int(h * .35):int(h * .95), int(w * .72):]
    return float((left.mean() + right.mean()) / 2.0)


def infer_sleeve_from_image(image) -> tuple[str | None, float | None]:
    """Suy độ dài tay từ ảnh truy vấn: ('long'|'short'|None, tỉ lệ da vùng tay).

    Ngưỡng bảo thủ theo phân phối đo trên catalog (xem docstring module);
    vùng giữa không kết luận để tránh phạt oan."""
    ratio = arm_skin_ratio(image)
    if ratio is None:
        return None, None
    if ratio < 0.07:
        return "long", ratio
    if ratio > 0.12:
        return "short", ratio
    return None, ratio


def dominant_color_family(image) -> str | None:
    """Họ màu chủ đạo vùng thân (giữa ảnh, bỏ nền trắng và màu da)."""
    try:
        from PIL import Image
        if isinstance(image, (bytes, bytearray)):
            import io
            image = Image.open(io.BytesIO(image))
        a = np.asarray(image.convert("RGB").resize((120, 160)), dtype=float)
    except Exception:  # noqa: BLE001
        return None
    h, w, _ = a.shape
    crop = a[int(h * .25):int(h * .8), int(w * .3):int(w * .7)].reshape(-1, 3)
    r, g, b = crop[:, 0], crop[:, 1], crop[:, 2]
    keep = ~(((r > 235) & (g > 235) & (b > 235))  # nền trắng
             | ((r > 95) & (g > 40) & (b > 20) & (r > g) & ((r - g) > 15)))  # da
    if keep.sum() < 200:
        return None
    med = np.median(crop[keep], axis=0)
    return _rgb_to_family(*med)


def _rgb_to_family(r: float, g: float, b: float) -> str | None:
    mx, mn = max(r, g, b), min(r, g, b)
    if mx < 45:
        return "black"
    if mn > 205:
        return "white"
    if mx - mn < 22:
        return "grey"
    if r >= g >= b:
        return "brown" if r < 150 else ("orange" if g > 110 else "red")
    if g >= r and g >= b:
        return "green" if r > 70 else "teal"
    if b >= r and b >= g:
        return "navy" if b < 110 else "blue"
    if r >= b >= g:
        return "pink" if r > 170 else "purple"
    return None


def rerank_visual(items: list[dict], catalog_info: dict, *,
                  query_text: str = "", query_image=None,
                  k: int = 9) -> tuple[list[dict], list[str]]:
    """Xếp hạng lại ứng viên tìm ảnh: điểm giống ảnh + thuộc tính/màu.

    items: ứng viên từ FAISS (nên lấy pool lớn, vd 60) có product_id/score.
    catalog_info: {pid: {"title", "article_type", "colors"}}.
    Trả (top-k kèm score gốc + rerank_score, ghi chú trung thực)."""
    notes: list[str] = []
    if not items:
        return items, notes
    q_norm = normalize(query_text or "")
    want_attrs = parse_attributes(q_norm)  # thuộc tính khách nêu bằng chữ
    sleeve_img, ratio = (infer_sleeve_from_image(query_image)
                         if query_image is not None else (None, None))
    sleeve_source = None
    if "sleeve" in want_attrs:
        sleeve_source = "chữ bạn mô tả"
    elif sleeve_img:
        want_attrs["sleeve"] = sleeve_img
        sleeve_source = "ảnh (vùng tay ít/hiện da)"
    want_color = None
    from msa.api.text_search import VI_COLOR_N
    for kw in sorted(VI_COLOR_N, key=len, reverse=True):
        if kw in q_norm.split() or f" {kw} " in f" {q_norm} ":
            want_color = VI_COLOR_N[kw]
            break
    if want_color is None and query_image is not None:
        want_color = dominant_color_family(query_image)
    want_henley = "henley" in q_norm

    scored = []
    for it in items:
        info = catalog_info.get(it["product_id"], {})
        attrs = product_attributes(info.get("title") or it.get("title") or "",
                                   info.get("article_type"))
        bonus = 0.0
        matched, mismatched = [], []
        for dim, want in want_attrs.items():
            got = attrs.get(dim)
            if got is None:
                continue
            w_match = W_SLEEVE_MATCH if dim == "sleeve" else W_ATTR_MATCH
            w_mis = W_SLEEVE_MISMATCH if dim == "sleeve" else W_ATTR_MISMATCH
            label = ATTRIBUTE_LABELS[dim][1].get(want, want)
            if got[0] == want:
                bonus += w_match
                matched.append(label)
            else:
                bonus += w_mis
                mismatched.append(label)
        fams = {color_family(c) for c in (info.get("colors") or [])} - {None}
        if want_color and fams:
            if want_color in fams or fams & _NEAR_COLORS.get(want_color, set()):
                bonus += W_COLOR_MATCH
        scored.append({**it, "rerank_score": round(float(it["score"]) + bonus, 4),
                       "_matched": matched, "_mismatched": mismatched,
                       "_attrs": {d: v[0] for d, v in attrs.items()}})
    scored.sort(key=lambda x: -x["rerank_score"])
    top = scored[:k]

    # Ghi chú trung thực: nói rõ hệ thống đang ưu tiên thuộc tính nào và
    # catalog có đúng loại hay chỉ là gợi ý gần nhất.
    if want_attrs.get("sleeve"):
        label = ATTRIBUTE_LABELS["sleeve"][1][want_attrs["sleeve"]]
        notes.append(f"Mình ưu tiên sản phẩm {label} giống ảnh bạn gửi "
                     f"(suy từ {sleeve_source}); điểm giống ảnh vẫn là chính.")
    n_match_sleeve = sum(1 for x in top
                         if x["_attrs"].get("sleeve") == want_attrs.get("sleeve"))
    if want_attrs.get("sleeve") and n_match_sleeve == 0:
        notes.append("Catalog chưa có sản phẩm đúng độ dài tay như ảnh; "
                     "đây là các gợi ý gần nhất về dáng/màu.")
    if want_henley:
        notes.append("Catalog hiện không có áo henley; đây là gợi ý gần nhất "
                     "về dáng và độ dài tay, không phải đúng loại henley.")
    for x in top:
        x.pop("_matched", None)
        x.pop("_mismatched", None)
        x.pop("_attrs", None)
    return top, notes
