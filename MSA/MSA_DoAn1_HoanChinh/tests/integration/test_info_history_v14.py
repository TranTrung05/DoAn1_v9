"""Hồi quy v14: lỗi hiểu ý Trung báo 16/12 23:12 + lịch sử trò chuyện bền.

- "có kính cận k" / "tôi muốn mua sản phẩm chăm sóc da": nhóm hàng ngoài
  catalog, không trả kính thường/thắt lưng da; "chăm" không bị sửa thành "cam".
- "ai là người làm ra m": giới thiệu trung thực theo README dự án.
- "bạn bán những sp gì": danh mục thật kèm số lượng, không thẻ ngẫu nhiên.
- Lịch sử chỉ nằm trong session_state nên tải lại/restart là mất: nay lưu
  SQLite bền, thanh bên trái là danh sách cuộc trò chuyện mở lại hỏi tiếp.
"""
from __future__ import annotations

from pathlib import Path

from msa.chat_history import ChatHistoryStore
from msa.chatbot import ChatTools, Chatbot
from msa.nlu import analyze

ROOT = Path(__file__).resolve().parents[2]


def _bot():
    return Chatbot(ChatTools(
        search_text=lambda q: ([{"product_id": "p1", "title": "Thắt lưng da"}], []),
        visual=lambda b, t="": {"items": []},
        qa=lambda q, pid: {"answer": "ok", "citations": []},
        product=lambda pid: {"product_id": pid, "title": "SP", "reviews": []},
        catalog_info=lambda: {"total": 5021, "categories": [
            ("quần áo", 2381), ("giày dép", 1571), ("phụ kiện thời trang", 776),
            ("mũ nón", 293)]}))


def test_out_of_catalog_not_wrong_products():
    bot = _bot()
    r = bot.handle("có kính cận k", session={})
    assert r["route"] == "out_of_catalog" and not r["items"]
    assert "kính cận" in r["answer"] and "kính râm" in r["answer"]
    r = bot.handle("tôi muốn mua sản phẩm chăm sóc da", session={})
    assert r["route"] == "out_of_catalog" and not r["items"]
    assert "chăm sóc da" in r["answer"]
    # Không còn hiểu sai "cam sọc", dòng hiểu ý không cụt/trống sai chữ.
    a = analyze("tôi muốn mua sản phẩm chăm sóc da")
    assert a.slots.colors == [] and a.slots.styles == []
    assert "cam" not in a.explanation
    # "da" chất liệu vẫn tìm bình thường.
    assert analyze("thắt lưng da nam").intent == "search"
    assert analyze("túi da nữ").intent == "search"
    assert analyze("có kính râm ko").intent == "search"


def test_about_and_info_answers():
    bot = _bot()
    r = bot.handle("ai là người làm ra m", session={})
    assert r["route"] == "about"
    assert "Đồ án 1" in r["answer"] and "Trung (nhóm trưởng)" in r["answer"]
    r = bot.handle("bạn bán những sp gì", session={})
    assert r["route"] == "info" and not r["items"]
    assert "5.021" in r["answer"] and "quần áo (2.381)" in r["answer"]
    assert bot.handle("giá thế nào", session={})["route"] == "info"
    assert "không bịa giá" in bot.handle("giá thế nào", session={})["answer"]
    assert bot.handle("cách dùng sao", session={})["route"] == "info"
    assert bot.handle("shop bán gì vậy", session={})["route"] == "info"
    # Hỏi đánh giá không bị mẫu info nuốt ("đánh giá sao" chứa "giá sao").
    assert analyze("người mua đánh giá sao về cái này?",
                   session={"last_results": ["a"]}).intent == "qa"


def test_history_store_persist_isolate_delete(tmp_path):
    db = tmp_path / "chat_history.sqlite3"
    store = ChatHistoryStore(db)
    cid = store.create_conversation("khach-a", title="Tìm giày")
    resp = {"route": "search", "answer": "Có 9 sản phẩm",
            "items": [{"product_id": "p1", "title": "Giày"}], "notes": [],
            "citations": [], "compare": None, "options": []}
    for i in range(12):  # hơn 10 lượt không mất
        assert store.append_turn("khach-a", cid, f"câu hỏi {i}", resp,
                                 context={"last_results": ["p1"],
                                          "current_product_id": "p1"})
    # Mở lại bằng kho mới (mô phỏng tải lại trang/restart máy chủ).
    reopened = ChatHistoryStore(db).get_conversation("khach-a", cid)
    assert len(reopened["history"]) == 24
    assert reopened["context"]["current_product_id"] == "p1"
    assert reopened["history"][0]["text"] == "câu hỏi 0"
    # Khách khác không đọc/ghi/xóa được lịch sử của khách này.
    assert store.get_conversation("khach-b", cid) is None
    assert not store.append_turn("khach-b", cid, "chen ngang", resp)
    assert not store.delete_conversation("khach-b", cid)
    assert store.list_conversations("khach-b") == []
    # Cuộc mới tách riêng, xóa hoạt động.
    cid2 = store.create_conversation("khach-a", title="Cuộc mới")
    assert {c["id"] for c in store.list_conversations("khach-a")} == {cid, cid2}
    assert store.delete_conversation("khach-a", cid)
    assert store.get_conversation("khach-a", cid) is None
    assert store.get_conversation("khach-a", cid2)["history"] == []


def test_history_sidebar_reload_and_new_chat(tmp_path, monkeypatch):
    """Giao diện: thanh bên là lịch sử; tải lại trang (AppTest mới, cùng mã
    khách + mã cuộc trong địa chỉ) mở lại đúng lịch sử và hỏi tiếp được."""
    monkeypatch.setenv("MSA_LLM_MOCK", "1")
    monkeypatch.setenv("MSA_PREWARM", "0")
    monkeypatch.setenv("MSA_USER_REVIEWS_DB", str(tmp_path / "user_reviews.sqlite3"))
    monkeypatch.setenv("MSA_CHAT_HISTORY_DB", str(tmp_path / "chat_history.sqlite3"))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.chdir(ROOT)
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=120)
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]
    assert any(b.key == "chat_new" for b in at.button)
    owner = at.session_state["chat_owner_id"]
    # Gửi câu hỏi qua ô chat thật.
    at.chat_input[0].set_value("bạn bán những sp gì").run()
    assert not at.exception, [str(e.value) for e in at.exception]
    cid = at.session_state["chat_conversation_id"]
    assert cid and len(at.session_state["chat_history"]) == 2
    assert "5.021" in at.session_state["chat_history"][1]["resp"]["answer"]

    # Tải lại trang: phiên AppTest mới, địa chỉ mang mã khách + mã cuộc.
    at2 = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=120)
    at2.query_params["khach"] = owner
    at2.query_params["chat"] = cid
    at2.run()
    assert not at2.exception, [str(e.value) for e in at2.exception]
    assert len(at2.session_state["chat_history"]) == 2
    assert at2.session_state["chat_history"][0]["text"] == "bạn bán những sp gì"
    # Hỏi tiếp trong cuộc cũ.
    at2.chat_input[0].set_value("ai là người làm ra m").run()
    assert not at2.exception, [str(e.value) for e in at2.exception]
    assert len(at2.session_state["chat_history"]) == 4
    assert at2.session_state["chat_history"][3]["resp"]["route"] == "about"
    # Cuộc trò chuyện mới tách riêng, lịch sử cũ vẫn còn trong danh sách.
    new_btn = [b for b in at2.button if b.key == "chat_new"][0]
    new_btn.click().run()
    assert not at2.exception, [str(e.value) for e in at2.exception]
    assert at2.session_state["chat_history"] == []
    assert any(b.key == f"chat_open_{cid}" for b in at2.button)
    # Xóa cuộc cũ từ thanh bên.
    del_btn = [b for b in at2.button if b.key == f"chat_del_{cid}"][0]
    del_btn.click().run()
    assert not at2.exception, [str(e.value) for e in at2.exception]
    assert not any(b.key == f"chat_open_{cid}" for b in at2.button)
