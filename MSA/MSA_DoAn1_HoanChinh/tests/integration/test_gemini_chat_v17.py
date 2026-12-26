"""Trò chuyện Gemini trong ô chat: đúng câu mới chuyển, lỗi thì về câu viết sẵn."""
from __future__ import annotations

import pytest

from msa.chatbot import Chatbot, ChatTools


def make_bot(converse=None, relevance=0.0):
    items = [{"product_id": "p1", "title": "Áo thun"}, {"product_id": "p2", "title": "Áo khoác"}]
    return Chatbot(ChatTools(
        search_text=lambda q: (items, []), visual=lambda b, t="": {"items": items},
        qa=lambda q, p: {"answer": "ok", "citations": [], "source": "gemini"},
        product=lambda p: {"product_id": p, "title": "Áo thun", "reviews": []},
        compare=lambda ps, needs=None: {"products": ps}, relevance=lambda q: relevance,
        converse=converse))


@pytest.mark.parametrize("text", [
    "Xin chào", "Bạn có khoẻ không?", "cảm ơn bạn nhé", "Kể cho mình một câu chuyện cười", "thời tiết hôm nay thế nào?",
    "Phối đồ đi biển thế nào cho đẹp?", "Cách giặt áo trắng không bị ố vàng?",
    "đi đám cưới nên mặc gì cho lịch sự?"])
def test_general_talk_goes_to_gemini(text):
    asked = []
    r = make_bot(lambda t: asked.append(t) or {"answer": "Gemini đáp", "source": "gemini"}).handle(text, session={})
    assert asked == [text] and r["answer"] == "Gemini đáp" and r["source"] == "gemini" and not r["items"]


@pytest.mark.parametrize("text", ["tìm áo thun trắng nữ", "áo khoác nữ ấm cái nào tốt nhất?", "bạn bán những sp gì"])
def test_shopping_never_goes_to_gemini_chat(text):
    def boom(_):
        raise AssertionError("không được gọi Gemini")
    r = make_bot(boom, relevance=0.3).handle(text, session={})
    assert r["route"] in {"search", "compare", "info"} and not r.get("source")


@pytest.mark.parametrize("converse", [lambda t: None, lambda t: 1 / 0])
def test_gemini_failure_keeps_builtin_answer(converse):
    r = make_bot(converse).handle("Xin chào", session={})
    assert "MSA" in r["answer"] and not r.get("source") and r["options"]
    assert any("Gemini" in n for n in r["notes"])


def test_without_gemini_behaviour_unchanged():
    r = make_bot().handle("thời tiết hôm nay thế nào?", session={})
    assert r["route"] == "ood" and "ngoài phạm vi" in r["answer"] and not r["notes"]
