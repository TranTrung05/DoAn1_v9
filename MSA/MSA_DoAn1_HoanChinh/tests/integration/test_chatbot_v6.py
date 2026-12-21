# repo: tests/integration/test_chatbot_v6.py
"""Test chatbot một ô chat v6: định tuyến ngữ cảnh trên công cụ giả lập đúng hợp đồng v5.

Không nạp model/dữ liệu thật: công cụ tiêm vào ghi lại lời gọi để kiểm chứng
core chọn đúng chức năng (ảnh/tìm chữ/hỏi đáp/so sánh/từ chối/hỏi lại) và
nhớ ngữ cảnh hội thoại. Gemini không tham gia (luật + điểm số).
"""
from __future__ import annotations

import pytest

from msa.chatbot import ChatTools, Chatbot

PRODUCTS = {
    "shoe1": {"product_id": "shoe1", "title": "Giày sneaker đen", "reviews": [
        {"review_id": "a1", "rating": 5, "text": "Đi bộ êm chân, bền, chất lượng tốt."},
        {"review_id": "a2", "rating": 5, "text": "Thoải mái, đúng mô tả, đáng tiền."}]},
    "shoe2": {"product_id": "shoe2", "title": "Giày chạy bộ trắng", "reviews": [
        {"review_id": "b1", "rating": 3, "text": "Đi bộ hơi đau chân, nhanh hỏng."},
        {"review_id": "b2", "rating": 4, "text": "Nhẹ nhưng chất lượng thường."}]},
    "shoe3": {"product_id": "shoe3", "title": "Giày vải xám", "reviews": [
        {"review_id": "c1", "rating": 4, "text": "Êm, thoáng, đi bộ ổn."}]},
    "ref1": {"product_id": "ref1", "title": "Áo thun trắng nữ", "reviews": [
        {"review_id": "d1", "rating": 5, "text": "Vải mát, mặc thoải mái.",
         "kind": "reference_same_category", "source": "vimrhp",
         "source_label": "ViMRHP (Shopee)"}]},
}


@pytest.fixture()
def bot():
    calls = {"search": [], "visual": [], "qa": []}

    def search_text(query):
        calls["search"].append(query)
        from msa.textnorm import normalize
        q = normalize(query)
        if "ao thun" in q:
            return [{"product_id": "ref1", "title": "Áo thun trắng nữ", "score": 0.9}], []
        if "xyzabc" in q:
            return [], ["Không có sản phẩm nào khớp."]
        return ([{"product_id": p, "title": PRODUCTS[p]["title"], "score": 0.8}
                 for p in ("shoe1", "shoe2", "shoe3")], [])

    def visual(img):
        calls["visual"].append(img)
        if img == b"white":
            return {"items": [], "no_match": True,
                    "answer": "Ảnh trắng trơn, chưa thấy sản phẩm đủ giống."}
        return {"items": [{"product_id": "shoe1", "title": "Giày sneaker đen", "score": 0.94},
                          {"product_id": "shoe2", "title": "Giày chạy bộ trắng", "score": 0.8}],
                "no_match": False, "answer": ""}

    def qa(question, pid):
        calls["qa"].append((question, pid))
        return {"answer": f"Theo đánh giá, {PRODUCTS[pid]['title']} được khen êm chân.",
                "citations": [{"product_id": pid, "review_id": "a1"}]}

    bot = Chatbot(ChatTools(search_text=search_text, visual=visual, qa=qa,
                            product=lambda pid: PRODUCTS.get(pid),
                            has_reviews=lambda pid: pid in PRODUCTS))
    bot.calls = calls
    return bot


def test_image_attachment_routes_visual(bot):
    s = {}
    r = bot.handle("Tìm giống ảnh này", image=b"jpeg", session=s)
    assert r["route"] == "visual" and len(r["items"]) == 2
    assert s["last_results"] == ["shoe1", "shoe2"]
    assert s["current_product_id"] == "shoe1"


def test_blank_image_refused_by_visual_gate(bot):
    r = bot.handle("", image=b"white", session={})
    assert r["route"] == "visual" and not r["items"] and "trắng" in r["answer"]


def test_search_description_and_no_accent(bot):
    s = {}
    r = bot.handle("Tìm giày sneaker đen đi bộ", session=s)
    assert r["route"] == "search" and len(r["items"]) == 3
    r2 = bot.handle("ao thun trang nu", session={})
    assert r2["route"] == "search" and r2["items"][0]["product_id"] == "ref1"


def test_qa_followup_remembers_product(bot):
    s = {}
    bot.handle("Tìm giày sneaker đen đi bộ", session=s)
    r = bot.handle("Cái thứ 2 chất lượng thế nào, có bền không?", session=s)
    assert r["route"] == "qa" and r["product_id"] == "shoe2"
    assert r["citations"] and s["current_product_id"] == "shoe2"
    # Tiếp nối không nhắc lại tên sản phẩm vẫn hỏi đúng sản phẩm đang nói tới
    r2 = bot.handle("Nó đi bộ có êm chân không?", session=s)
    assert r2["route"] == "qa" and r2["product_id"] == "shoe2"


def test_compare_from_context(bot):
    s = {}
    bot.handle("Tìm giày sneaker đen đi bộ", session=s)
    r = bot.handle("So sánh 3 cái đầu giúp mình", session=s)
    assert r["route"] == "compare" and r["compare"] is not None
    assert len(r["compare"]["products"]) == 3 and r["answer"]


def test_best_without_context_searches_candidates(bot):
    r = bot.handle("Giày đi bộ nhiều, êm chân, bền thì cái nào tốt nhất?", session={})
    assert r["route"] == "compare" and r["compare"] is not None
    assert bot.calls["search"], "phải tự tìm ứng viên theo nhu cầu"


def test_out_of_scope_refused(bot):
    for q in ("Thời tiết hôm nay thế nào?", "Giá cổ phiếu hôm nay bao nhiêu?"):
        r = bot.handle(q, session={})
        assert r["route"] == "ood" and not r["items"] and not r["citations"]


def test_ambiguous_asks_clarification_with_options(bot):
    r = bot.handle("cái này", session={})
    assert r["route"] == "clarify" and r["options"]


def test_greeting_offers_capabilities(bot):
    r = bot.handle("Xin chào", session={})
    assert r["route"] == "chitchat" and r["options"]


def test_reference_reviews_labeled_in_compare(bot):
    s = {"last_results": ["ref1", "shoe1"]}
    r = bot.handle("So sánh hai cái này, cái nào tốt hơn?", session=s)
    assert r["route"] == "compare"
    assert any("tham chiếu" in n for n in r["notes"])
    ref = next(p for p in r["compare"]["products"] if p["product_id"] == "ref1")
    assert ref["confidence"] <= 0.35
