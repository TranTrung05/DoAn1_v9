"""Hồi quy v15: lỗi thật 16/12 23:18 — hỏi tiếp "thế còn trang sức thì
sao" bị hiểu thành "tìm trắng" và trả áo thun trắng.

Nguyên nhân: "trang sức" bỏ dấu tách thành màu "trắng"; nhóm trang sức
chưa được nhận diện nguyên cụm; khung hỏi tiếp "thế còn X thì sao" chưa
được hiểu là chuyển nhóm hàng. Catalog CÓ trang sức thật (nhẫn/vòng/bông
tai ViMRHP) nên phải tìm đúng nhóm, không báo ngoài catalog. Đồng hồ và
nhóm ngoài catalog phổ biến khác thì nói rõ chưa có.
"""
from __future__ import annotations

from msa.api.text_search import clean_search_query, parse_filters_vi
from msa.chatbot import ChatTools, Chatbot
from msa.nlu import analyze

CTX = {"last_results": ["a", "b", "c"], "current_product_id": "a"}


def test_jewelry_compound_not_white_color():
    for text in ("thế còn trang sức thì sao", "trang suc thi sao",
                 "có trang sức không"):
        a = analyze(text, session=CTX)
        assert a.intent == "search", (text, a.scores)
        assert a.slots.subtype == "trang sức"
        assert a.slots.colors == []  # "trang" trong trang sức không phải trắng
        assert "trang sức" in a.explanation
    # Màu trắng thật vẫn đúng.
    a = analyze("áo trắng")
    assert a.intent == "search" and a.slots.colors == ["trắng"]
    # Truy vấn lõi/bộ lọc cũng không biến trang sức thành màu trắng.
    core, _ = clean_search_query("thế còn trang sức thì sao")
    assert core == "trang suc"
    f = parse_filters_vi("thế còn trang sức thì sao")
    assert f.colors == [] and f.product_type == "accessory"
    assert parse_filters_vi("áo trắng").colors == ["white"]


def test_followup_switch_category_and_out_of_catalog():
    bot = Chatbot(ChatTools(
        search_text=lambda q: ([{"product_id": "j1",
                                 "title": "Vòng tay trang sức"}], []),
        visual=lambda b, t="": {"items": []},
        qa=lambda q, pid: {"answer": "ok", "citations": []},
        product=lambda pid: {"product_id": pid, "title": "SP", "reviews": []}))
    r = bot.handle("thế còn trang sức thì sao", session=dict(CTX))
    assert r["route"] == "search" and r["items"]
    for text, label in (("thế còn đồng hồ thì sao", "đồng hồ"),
                        ("còn đồng hồ không", "đồng hồ"),
                        ("đồ gia dụng có không", "đồ gia dụng"),
                        ("điện thoại thì sao", "điện thoại")):
        r = bot.handle(text, session=dict(CTX))
        assert r["route"] == "out_of_catalog" and not r["items"], text
        assert label in r["answer"]
    # Ca cũ vẫn đúng.
    assert analyze("có kính cận k").intent == "out_of_catalog"
    assert analyze("tôi muốn mua sản phẩm chăm sóc da").intent == "out_of_catalog"
    assert analyze("thế còn áo len thì sao", session=CTX).intent == "search"
