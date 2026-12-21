# repo: src/msa/chat_history.py
"""Lịch sử trò chuyện bền cho chatbot MSA (v14): SQLite trên máy chạy demo.

Trước v14 lịch sử chỉ nằm trong ``st.session_state`` của Streamlit: tải lại
trang, tunnel rớt kết nối, máy chủ khởi động lại (như đợt restart v13 tối
16/12) là phiên mới và toàn bộ câu cũ biến mất — Trung báo hỏi tới khoảng
câu thứ 6 thì trang tự làm mới mất hết lịch sử. Module này lưu bền:

- Mỗi khách ẩn danh có mã riêng (giao diện giữ trong địa chỉ trang, tham số
  ``khach``); lịch sử của khách nào chỉ khách đó mở lại được. Đổi trình
  duyệt/thiết bị mà không mang theo địa chỉ có mã thì là khách mới — giới
  hạn phải nói rõ, đây không phải tài khoản đăng nhập.
- Cuộc trò chuyện: tiêu đề lấy từ câu đầu, ngữ cảnh phiên (kết quả vừa tìm,
  sản phẩm đang nói tới) lưu kèm để mở lại hỏi tiếp đúng ngữ cảnh.
- Tin nhắn trợ lý lưu nguyên phản hồi hiển thị (thẻ sản phẩm, bảng so sánh,
  trích dẫn) dạng JSON có giới hạn dung lượng; ảnh khách gửi chỉ lưu ảnh thu
  nhỏ tối đa ~32 KB (không lưu ảnh gốc) để mở lại còn thấy mình đã gửi gì.
- Giới hạn: tối đa 50 cuộc trò chuyện/khách (cũ nhất bị dọn), 200 tin/cuộc.
- Dữ liệu nằm trên máy chạy demo (``runtime/chat_history.sqlite3``, đổi bằng
  ``MSA_CHAT_HISTORY_DB``); lên Streamlit Community Cloud ổ đĩa tạm có thể
  mất khi app khởi động lại, muốn bền lâu dài cần kho ngoài — cùng giới hạn
  với đánh giá người dùng viết (docs/USER_REVIEWS.md).
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

MAX_CONVERSATIONS_PER_OWNER = 50
MAX_MESSAGES_PER_CONVERSATION = 200
MAX_RESP_JSON_BYTES = 256 * 1024
MAX_THUMB_B64_CHARS = 48 * 1024  # ~36 KB ảnh thu nhỏ, không lưu ảnh gốc
TITLE_MAX_LEN = 60


def default_db_path() -> Path:
    env = os.environ.get("MSA_CHAT_HISTORY_DB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "runtime" / "chat_history.sqlite3"


def _owner_hash(owner_id: str) -> str:
    return hashlib.sha256((owner_id or "anonymous").encode("utf-8")).hexdigest()[:32]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _trim_resp(resp: dict) -> dict:
    """Giới hạn dung lượng phản hồi lưu trữ: bằng chứng so sánh dài thì cắt
    còn 2 đoạn tiêu biểu mỗi tiêu chí (giao diện mở lại vẫn xem được, muốn
    đầy đủ bấm nút xem đánh giá trên thẻ để đọc tươi từ kho đánh giá)."""
    try:
        raw = json.dumps(resp, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        raw = json.dumps({"route": resp.get("route", "error"),
                          "answer": str(resp.get("answer", ""))},
                         ensure_ascii=False)
    if len(raw.encode("utf-8")) <= MAX_RESP_JSON_BYTES:
        return json.loads(raw)
    trimmed = json.loads(raw)
    compare = trimmed.get("compare") or {}
    for prod in compare.get("products", []):
        for asp in (prod.get("aspects") or {}).values():
            if asp.get("evidence"):
                asp["evidence"] = asp["evidence"][:2]
    trimmed["citations"] = (trimmed.get("citations") or [])[:5]
    raw = json.dumps(trimmed, ensure_ascii=False, default=str)
    if len(raw.encode("utf-8")) > MAX_RESP_JSON_BYTES:
        trimmed = {"route": trimmed.get("route", "search"),
                   "answer": trimmed.get("answer", ""),
                   "items": (trimmed.get("items") or [])[:9],
                   "notes": trimmed.get("notes") or [],
                   "options": trimmed.get("options") or [],
                   "citations": [], "compare": None}
    return trimmed


class ChatHistoryStore:
    """Kho lịch sử trò chuyện SQLite. Mở kết nối theo từng thao tác, WAL để
    nhiều phiên cùng đọc/ghi không khóa nhau."""

    def __init__(self, path: str | Path | None = None):
        self.path = Path(path) if path else default_db_path()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS conversations (
                       id TEXT PRIMARY KEY,
                       owner_hash TEXT NOT NULL,
                       title TEXT NOT NULL DEFAULT '',
                       context_json TEXT NOT NULL DEFAULT '{}',
                       created_at TEXT NOT NULL,
                       updated_at TEXT NOT NULL
                   )""")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS chat_messages (
                       id INTEGER PRIMARY KEY AUTOINCREMENT,
                       conversation_id TEXT NOT NULL,
                       role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                       text TEXT NOT NULL DEFAULT '',
                       resp_json TEXT,
                       image_thumb_b64 TEXT,
                       created_at TEXT NOT NULL
                   )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_conv_owner "
                         "ON conversations(owner_hash, updated_at DESC)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_msg_conv "
                         "ON chat_messages(conversation_id, id)")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    # ------------------------------------------------------------- cuộc trò chuyện
    def create_conversation(self, owner_id: str, title: str = "") -> str:
        cid = uuid.uuid4().hex
        now = _now()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute(
                "INSERT INTO conversations (id, owner_hash, title, created_at, updated_at) "
                "VALUES (?,?,?,?,?)",
                (cid, _owner_hash(owner_id), (title or "")[:TITLE_MAX_LEN], now, now))
            # Dọn cuộc cũ nhất khi vượt giới hạn/khách.
            rows = conn.execute(
                "SELECT id FROM conversations WHERE owner_hash=? "
                "ORDER BY updated_at DESC", (_owner_hash(owner_id),)).fetchall()
            for row in rows[MAX_CONVERSATIONS_PER_OWNER:]:
                conn.execute("DELETE FROM chat_messages WHERE conversation_id=?",
                             (row["id"],))
                conn.execute("DELETE FROM conversations WHERE id=?", (row["id"],))
        return cid

    def list_conversations(self, owner_id: str, limit: int = 50) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """SELECT c.id, c.title, c.created_at, c.updated_at,
                          (SELECT COUNT(*) FROM chat_messages m
                            WHERE m.conversation_id = c.id) AS n_messages
                   FROM conversations c WHERE c.owner_hash=?
                   ORDER BY c.updated_at DESC LIMIT ?""",
                (_owner_hash(owner_id), int(limit))).fetchall()
        return [dict(r) for r in rows]

    def get_conversation(self, owner_id: str, conversation_id: str) -> dict | None:
        """Cuộc trò chuyện + toàn bộ tin nhắn + ngữ cảnh phiên, chỉ của đúng khách."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM conversations WHERE id=? AND owner_hash=?",
                (conversation_id, _owner_hash(owner_id))).fetchone()
            if row is None:
                return None
            msgs = conn.execute(
                "SELECT role, text, resp_json, image_thumb_b64, created_at "
                "FROM chat_messages WHERE conversation_id=? ORDER BY id",
                (conversation_id,)).fetchall()
        history = []
        for m in msgs:
            if m["role"] == "user":
                history.append({"role": "user", "text": m["text"],
                                "image_thumb_b64": m["image_thumb_b64"]})
            else:
                try:
                    resp = json.loads(m["resp_json"] or "{}")
                except json.JSONDecodeError:
                    resp = {"route": "error", "answer": m["text"]}
                history.append({"role": "assistant", "resp": resp})
        try:
            context = json.loads(row["context_json"] or "{}")
        except json.JSONDecodeError:
            context = {}
        return {"id": row["id"], "title": row["title"],
                "created_at": row["created_at"], "updated_at": row["updated_at"],
                "history": history, "context": context}

    def delete_conversation(self, owner_id: str, conversation_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                "DELETE FROM conversations WHERE id=? AND owner_hash=?",
                (conversation_id, _owner_hash(owner_id)))
            if cur.rowcount:
                conn.execute("DELETE FROM chat_messages WHERE conversation_id=?",
                             (conversation_id,))
            return cur.rowcount > 0

    # ------------------------------------------------------------- tin nhắn
    def append_turn(self, owner_id: str, conversation_id: str,
                    user_text: str, resp: dict, context: dict | None = None,
                    image_thumb_b64: str | None = None) -> bool:
        """Lưu một lượt hỏi–đáp + ngữ cảnh phiên mới nhất. Trả False nếu cuộc
        trò chuyện không thuộc khách này (không ghi chéo lịch sử người khác)."""
        thumb = image_thumb_b64
        if thumb and len(thumb) > MAX_THUMB_B64_CHARS:
            thumb = None  # quá lớn thì không lưu ảnh, giữ chữ + kết quả
        now = _now()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute(
                "SELECT title FROM conversations WHERE id=? AND owner_hash=?",
                (conversation_id, _owner_hash(owner_id))).fetchone()
            if row is None:
                return False
            conn.execute(
                "INSERT INTO chat_messages (conversation_id, role, text, "
                "image_thumb_b64, created_at) VALUES (?,?,?,?,?)",
                (conversation_id, "user", (user_text or "")[:2000], thumb, now))
            conn.execute(
                "INSERT INTO chat_messages (conversation_id, role, text, resp_json, "
                "created_at) VALUES (?,?,?,?,?)",
                (conversation_id, "assistant", str(resp.get("answer", ""))[:2000],
                 json.dumps(_trim_resp(resp), ensure_ascii=False, default=str), now))
            title = row["title"] or (user_text or "Cuộc trò chuyện mới").strip()[:TITLE_MAX_LEN]
            conn.execute(
                "UPDATE conversations SET title=?, context_json=?, updated_at=? WHERE id=?",
                (title, json.dumps(context or {}, ensure_ascii=False, default=str),
                 now, conversation_id))
            # Giới hạn tin/cuộc: dọn tin cũ nhất, giữ ngữ cảnh phiên riêng nên
            # hỏi tiếp vẫn đúng dù tin đầu đã bị dọn.
            conn.execute(
                """DELETE FROM chat_messages WHERE conversation_id=? AND id NOT IN
                   (SELECT id FROM chat_messages WHERE conversation_id=?
                    ORDER BY id DESC LIMIT ?)""",
                (conversation_id, conversation_id, MAX_MESSAGES_PER_CONVERSATION))
        return True
