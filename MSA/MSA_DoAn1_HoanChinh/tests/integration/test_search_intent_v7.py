"""Test hồi quy v7 (16/12/2026): lỗi thật Trung báo trên trình duyệt —
gõ "tôi muốn chọn mẫu áo trắng có cổ" chatbot báo không tìm thấy dù catalog
có áo trắng. Nguyên nhân: từ ý định ("tôi/muốn/chọn/mẫu") và kiểu dáng
("có cổ") bị tính như từ khoá sản phẩm hiếm/lạ trong độ phủ IDF.
"""
from __future__ import annotations

from msa.api.text_search import TextSearcher, clean_search_query, parse_filters_vi
from msa.chatbot import ChatTools, Chatbot
from msa.demo_data import demo_catalog


def _searcher(tmp_path):
    return TextSearcher(demo_catalog(), cache_dir=tmp_path / "cache_v7")


def test_clean_search_query_strips_intent_and_soft_style():
    # v11: "có cổ" là khe thuộc tính riêng (parse_attributes), không còn
    # từ khoá mềm "shirt polo so mi" chung chung.
    assert clean_search_query("tôi muốn chọn mẫu áo trắng có cổ") == (
        "ao trang", "")
    assert clean_search_query("toi muon chon mau ao trang co co") == (
        "ao trang", "")
    assert clean_search_query("có mẫu váy hoa nào không")[0] == "vay hoa"
    assert clean_search_query("tìm giúp mình đôi giày đen")[0] == "giay den"
    assert clean_search_query("cho mình xem mẫu áo sơ mi trắng")[0] == "ao so mi trang"
    # Câu rác không bị làm sạch thành truy vấn hợp lệ
    assert "xyzabc" in clean_search_query("xyzabc không tồn tại")[0]


def test_natural_language_search_variants(tmp_path):
    ts = _searcher(tmp_path)
    for q in ("tôi muốn chọn mẫu áo trắng có cổ",
              "mình muốn mua áo trắng có cổ",
              "toi muon chon mau ao trang co co",
              "cho mình xem mẫu áo sơ mi trắng",
              "áo trắng cổ tròn tay dài"):
        items, _ = ts.search_with_notes(q, k=5, filters=parse_filters_vi(q))
        assert items, f"câu tự nhiên phải ra kết quả: {q}"
        assert items[0]["product_id"] == "demo_ao_01", q
    for q in ("tìm giúp mình đôi giày đen", "tim giup minh doi giay den"):
        items, _ = ts.search_with_notes(q, k=5, filters=parse_filters_vi(q))
        assert items and items[0]["product_id"] == "demo_giay_01", q


def test_relaxation_ladder_and_garbage_still_rejected(tmp_path):
    ts = _searcher(tmp_path)
    # Thuộc tính lạ catalog không có dữ liệu: nới lỏng kèm ghi chú, không báo trống
    items, notes = ts.search_with_notes(
        "áo trắng thêu rồng", k=5, filters=parse_filters_vi("áo trắng thêu rồng"))
    assert items and any("gần nhất" in n for n in notes)
    # Câu rác không từ neo sản phẩm vẫn bị loại như v5
    items, notes = ts.search_with_notes("xyzabc không tồn tại", k=5)
    assert items == [] and notes
    items, _ = ts.search_with_notes("Thời tiết hôm nay thế nào?", k=5)
    assert items == []


def test_chatbot_original_reported_sentence(tmp_path):
    ts = _searcher(tmp_path)
    bot = Chatbot(ChatTools(
        search_text=lambda q: ts.search_with_notes(q, k=9, filters=parse_filters_vi(q)),
        visual=lambda b: {"items": [], "no_match": True},
        qa=lambda q, pid: {"answer": "ok", "citations": []},
        product=lambda pid: {"product_id": pid, "title": pid, "reviews": []}))
    r = bot.handle("tôi muốn chọn mẫu áo trắng có cổ", session={})
    assert r["route"] == "search" and r["items"], r
    assert r["items"][0]["product_id"] == "demo_ao_01"
    r = bot.handle("Thời tiết hôm nay thế nào?", session={})
    assert r["route"] == "ood" and not r["items"]
