"""Hồi quy v13: khóa phần tử giao diện trùng khi cùng sản phẩm xuất hiện
nhiều lần trong lịch sử chat (lỗi Trung báo 16/12:
StreamlitDuplicateElementKey key='big_on_fpi_28296' ở nút "Xem ảnh lớn").

Khóa phải duy nhất theo lượt tin nhắn + vị trí thẻ + hành động; trạng thái
mở ảnh lớn/xem đánh giá/viết đánh giá theo đúng thẻ được bấm.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PID = "fpi_28296"  # đúng sản phẩm trong ảnh chụp lỗi


def test_no_pid_only_widget_keys():
    """Rà tĩnh: không còn khóa widget chỉ theo mã sản phẩm (nguồn lỗi gốc),
    và mọi product_card đều truyền key_scope duy nhất theo ngữ cảnh."""
    src = (ROOT / "app_streamlit.py").read_text(encoding="utf-8")
    assert 'key=f"big_on_{pid}"' not in src
    assert 'key=f"big_off_{pid}"' not in src
    assert 'f"big_img_{pid}"' not in src
    for call in re.findall(r"product_card\((?:[^()]|\([^()]*\))*\)", src, re.S):
        if "def " in call:
            continue
        assert "key_scope=" in call, call[:120]
    # Trích dẫn/bằng chứng expander cũng có khóa theo lượt + vị trí.
    assert 'key=f"cite_{key_scope}_{i}"' in src
    assert 'key=f"ev_exp_{key_prefix}_{_pi}_' in src
    assert 'key=f"ev_more_{key_prefix}_{_pi}_' in src


def _resp(items, citations=()):
    return {"route": "visual", "answer": "Kết quả", "notes": [],
            "items": items, "citations": list(citations),
            "compare": None, "options": []}


def test_long_chat_duplicate_product_no_duplicate_key(tmp_path, monkeypatch):
    """Hội thoại dài: cùng sản phẩm ở nhiều lượt + trùng trong cùng một lượt,
    trích dẫn trùng nhau; bấm xem ảnh lớn và xem đánh giá ở thẻ trùng mã."""
    monkeypatch.setenv("MSA_LLM_MOCK", "1")
    monkeypatch.setenv("MSA_PREWARM", "0")
    monkeypatch.setenv("MSA_USER_REVIEWS_DB", str(tmp_path / "user_reviews.sqlite3"))
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.chdir(ROOT)
    from streamlit.testing.v1 import AppTest

    item = {"product_id": PID, "title": "Kính mát", "score": 0.9, "colors": []}
    cite = {"product_id": PID, "review_id": "r1", "rating": 5,
            "text": "Đeo êm, chất lượng tốt.", "kind": "reference_same_category",
            "source_label": "ViMRHP"}
    history = []
    for turn in range(3):  # gửi ảnh/tìm lại 3 lượt, mỗi lượt sản phẩm trùng 2 thẻ
        history.append({"role": "user", "text": f"tìm loại này {turn}", "image": None})
        history.append({"role": "assistant",
                        "resp": _resp([dict(item), dict(item)], [dict(cite), dict(cite)])})
    at = AppTest.from_file(str(ROOT / "app_streamlit.py"), default_timeout=120)
    at.session_state["chat_history"] = history
    at.session_state["chat_session"] = {}
    at.run()
    assert not at.exception, [str(e.value) for e in at.exception]

    big = [b for b in at.button if b.key and b.key.startswith("big_on_")]
    assert len(big) == 6  # 3 lượt x 2 thẻ trùng mã, khóa đều duy nhất
    assert len({b.key for b in big}) == 6
    # Bấm xem ảnh lớn ở thẻ thứ hai của lượt cuối: chỉ thẻ đó mở.
    big[-1].click().run()
    assert not at.exception, [str(e.value) for e in at.exception]
    opened = [k for k in at.session_state if str(k).startswith("big_img_")
              and at.session_state[k]]
    assert len(opened) == 1 and opened[0].endswith(PID)

    # Bấm xem đánh giá ở một thẻ trùng mã: panel mở, không trùng khóa.
    review_btns = [b for b in at.button
                   if b.key and b.key.startswith("review_btn_")]
    assert review_btns
    review_btns[-1].click().run()
    assert not at.exception, [str(e.value) for e in at.exception]
    # Nút viết đánh giá ở các thẻ trùng mã cũng duy nhất.
    write_btns = [b for b in at.button if b.key and b.key.startswith("write_btn_")]
    assert len({b.key for b in write_btns}) == len(write_btns) >= 6
