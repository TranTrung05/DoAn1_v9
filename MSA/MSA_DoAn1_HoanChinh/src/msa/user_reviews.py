# repo: src/msa/user_reviews.py
"""Đánh giá do NGƯỜI DÙNG hệ thống viết (v9): lưu bền SQLite, cập nhật ngay vào core.

Trước v9, đánh giá trong hệ thống là dữ liệu tĩnh nạp sẵn từ nguồn công khai
(ViMRHP + Amazon Reviews 2023): gửi link cho nhóm vào xem/hỏi được nhưng viết
đánh giá thì không lưu, không cập nhật vào so sánh/hỏi đáp. Module này bổ sung
đường ghi cho ra hệ thống đồ án:

- Lưu bền: SQLite (thư viện chuẩn, 0 đồng) tại ``runtime/user_reviews.sqlite3``
  (đổi bằng biến môi trường ``MSA_USER_REVIEWS_DB``). Khởi động lại hệ thống
  không mất. Giới hạn phải nói rõ: dữ liệu nằm trên máy chạy demo; đưa lên
  Streamlit Community Cloud thì ổ đĩa là tạm thời, app khởi động lại có thể
  mất đánh giá đã viết — muốn bền lâu dài trên cloud cần kho ngoài (xem
  docs/USER_REVIEWS.md), module không tự đăng ký dịch vụ ngoài.
- Nhãn trung thực riêng: ``kind="user"``, hiển thị "Đánh giá do người dùng hệ
  thống viết" + tên hiển thị (tùy chọn) + thời gian, phân biệt với đánh giá
  thật nguồn công khai của chính sản phẩm và đánh giá tham chiếu cùng loại.
- Cập nhật ngay: giao diện/core đọc thẳng từ SQLite mỗi lượt (không cache danh
  sách đánh giá), nên đánh giá vừa gửi hiện ngay cho mọi phiên, và điểm so
  sánh 5 tiêu chí / độ tin cậy / hỏi đáp tổng hợp + trích dẫn tính cả đánh giá
  mới mà không cần khởi động lại. Cách tính độ tin cậy khi trộn ba loại bằng
  chứng nằm ở ``msa.review_compare`` và docs/USER_REVIEWS.md.
- Chống spam cơ bản cho link public: sao 1–5, nội dung 10–1000 ký tự, lọc
  rỗng/lặp ký tự/link quá nhiều, trùng nguyên văn trên cùng sản phẩm bị chặn,
  giới hạn tần suất theo phiên, gỡ thẻ HTML khi lưu và thoát ký tự khi hiển
  thị (không chèn được mã hiển thị). Đánh giá xấu ẩn được bằng trạng thái
  ``hidden`` (giao diện quản trị trong sidebar khi đặt ``MSA_REVIEW_ADMIN_CODE``
  hoặc script ``scripts/moderate_user_reviews.py``); ẩn là ẩn khỏi mọi nơi,
  không xóa cứng để còn đối chiếu.
"""
from __future__ import annotations

import hashlib
import html
import os
import re
import sqlite3
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

USER_KIND = "user"
USER_LABEL = "Đánh giá do người dùng hệ thống viết"
USER_SOURCE_LABEL = "Người dùng hệ thống MSA viết trực tiếp"

MIN_TEXT_LEN = 10
MAX_TEXT_LEN = 1000
MAX_AUTHOR_LEN = 40
MAX_LINKS = 1
# Giới hạn tần suất theo phiên: đủ cho thành viên nhóm viết thử vài sản phẩm,
# chặn vòng lặp spam trên link public.
RATE_LIMIT_COUNT = 5
RATE_LIMIT_WINDOW_MINUTES = 10

_TAG_RE = re.compile(r"<[^>]*>")
_LINK_RE = re.compile(r"https?://|www\.", re.IGNORECASE)
_REPEAT_RE = re.compile(r"(.)\1{9,}", re.DOTALL)


class ReviewRejected(ValueError):
    """Đánh giá bị từ chối vì không đạt kiểm tra đầu vào/chống spam.

    Thông điệp tiếng Việt hiển thị thẳng cho người viết."""

    def __init__(self, message: str, code: str = "rejected"):
        super().__init__(message)
        self.code = code


def default_db_path() -> Path:
    """Đường dẫn SQLite mặc định trong runtime/ của dự án (đổi bằng env)."""
    env = os.environ.get("MSA_USER_REVIEWS_DB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[2] / "runtime" / "user_reviews.sqlite3"


def clean_text(text: str | None) -> str:
    """Làm sạch nội dung người viết: gỡ thẻ HTML, gộp khoảng trắng thừa.

    Lưu bản chữ thuần; giao diện còn thoát ký tự markdown khi hiển thị nên
    không chèn được mã hiển thị qua đánh giá."""
    t = html.unescape(_TAG_RE.sub(" ", text or ""))
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def validate_review(rating, text: str | None, author: str | None = None) -> tuple[int, str, str]:
    """Kiểm tra đầu vào; trả (sao, nội dung sạch, tên hiển thị sạch).

    Ném ReviewRejected với thông điệp tiếng Việt khi không đạt."""
    try:
        stars = int(rating)
    except (TypeError, ValueError):
        raise ReviewRejected("Bạn chọn số sao từ 1 đến 5 giúp mình nhé.", "rating") from None
    if isinstance(rating, float) and rating != stars:
        raise ReviewRejected("Số sao phải là số nguyên từ 1 đến 5.", "rating")
    if not 1 <= stars <= 5:
        raise ReviewRejected("Số sao phải từ 1 đến 5.", "rating")
    body = clean_text(text)
    if len(body) < MIN_TEXT_LEN:
        raise ReviewRejected(
            f"Nội dung đánh giá hơi ngắn (tối thiểu {MIN_TEXT_LEN} ký tự) — "
            "bạn viết thêm cảm nhận thật giúp mình nhé.", "too_short")
    if len(body) > MAX_TEXT_LEN:
        raise ReviewRejected(
            f"Nội dung đánh giá tối đa {MAX_TEXT_LEN} ký tự, bạn rút gọn giúp mình nhé.",
            "too_long")
    if _REPEAT_RE.search(body):
        raise ReviewRejected("Nội dung có đoạn lặp ký tự bất thường, bạn viết lại giúp mình nhé.",
                             "repeated_chars")
    if len(_LINK_RE.findall(body)) > MAX_LINKS:
        raise ReviewRejected("Đánh giá không nên chứa nhiều đường link, bạn bỏ bớt giúp mình nhé.",
                             "too_many_links")
    name = clean_text(author)[:MAX_AUTHOR_LEN]
    return stars, body, name


def _text_hash(product_id: str, body: str) -> str:
    norm = re.sub(r"\s+", " ", body.lower()).strip()
    return hashlib.sha256(f"{product_id}\n{norm}".encode("utf-8")).hexdigest()


def _session_hash(session_key: str | None) -> str:
    return hashlib.sha256((session_key or "anonymous").encode("utf-8")).hexdigest()[:32]


class UserReviewStore:
    """Kho đánh giá người dùng trên SQLite. Mở kết nối theo từng thao tác nên
    nhiều phiên Streamlit cùng ghi/đọc được, và mỗi lượt đọc là dữ liệu mới nhất
    (đánh giá vừa gửi hiện ngay cho mọi phiên, không qua cache)."""

    def __init__(self, path: str | Path | None = None,
                 rate_limit_count: int = RATE_LIMIT_COUNT,
                 rate_limit_window_minutes: int = RATE_LIMIT_WINDOW_MINUTES):
        self.path = Path(path) if path else default_db_path()
        self.rate_limit_count = rate_limit_count
        self.rate_limit_window = timedelta(minutes=rate_limit_window_minutes)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            # WAL: nhiều phiên đọc đồng thời trong lúc một phiên ghi (v12).
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            # Bộ đếm phiên bản dữ liệu (v12): tăng mỗi lần thêm/ẩn/hiện đánh
            # giá, làm khóa vô hiệu cache hỏi đáp/so sánh dùng chung.
            conn.execute("CREATE TABLE IF NOT EXISTS user_reviews_meta "
                         "(key TEXT PRIMARY KEY, value INTEGER NOT NULL)")
            conn.execute("INSERT OR IGNORE INTO user_reviews_meta VALUES ('version', 0)")
            conn.execute(
                """CREATE TABLE IF NOT EXISTS user_reviews (
                       id TEXT PRIMARY KEY,
                       product_id TEXT NOT NULL,
                       rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                       text TEXT NOT NULL,
                       author TEXT NOT NULL DEFAULT '',
                       created_at TEXT NOT NULL,
                       status TEXT NOT NULL DEFAULT 'visible'
                           CHECK (status IN ('visible', 'hidden')),
                       session_hash TEXT NOT NULL,
                       text_hash TEXT NOT NULL
                   )""")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_reviews_product "
                         "ON user_reviews(product_id, status, created_at)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_user_reviews_session "
                         "ON user_reviews(session_hash, created_at)")

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        # busy_timeout: phiên ghi chờ thay vì lỗi "database is locked" khi
        # nhiều người gửi đánh giá cùng lúc; synchronous=NORMAL + WAL đủ bền
        # cho demo và ghi nhanh hơn FULL.
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    @staticmethod
    def _bump_version(conn: sqlite3.Connection) -> None:
        conn.execute("UPDATE user_reviews_meta SET value=value+1 WHERE key='version'")

    def version(self) -> int:
        """Phiên bản dữ liệu đánh giá: đổi khi có đánh giá mới/ẩn/hiện.

        Dùng làm thành phần khóa cache hỏi đáp/so sánh: version đổi là mục
        cache cũ tự hết hiệu lực, không trả điểm cũ."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM user_reviews_meta WHERE key='version'").fetchone()
        return int(row[0]) if row else 0

    # ------------------------------------------------------------- ghi
    def add_review(self, product_id: str, rating, text: str | None,
                   author: str | None = None, session_key: str | None = None) -> dict:
        """Thêm một đánh giá; trả bản ghi đã chuẩn hoá (kind='user').

        Chặn: sao/nội dung không đạt, trùng nguyên văn trên cùng sản phẩm,
        vượt giới hạn tần suất của phiên."""
        if not product_id:
            raise ReviewRejected("Chưa rõ đánh giá cho sản phẩm nào.", "product")
        stars, body, name = validate_review(rating, text, author)
        now = datetime.now(timezone.utc)
        shash = _session_hash(session_key)
        thash = _text_hash(str(product_id), body)
        with self._connect() as conn:
            # Giao dịch ghi ngắn + khóa ghi ngay: kiểm tra trùng/giới hạn và
            # chèn là một khối nguyên tử, nhiều phiên ghi cùng lúc không
            # lọt trùng nguyên văn.
            conn.execute("BEGIN IMMEDIATE")
            dup = conn.execute(
                "SELECT 1 FROM user_reviews WHERE product_id=? AND text_hash=? "
                "AND status='visible' LIMIT 1", (str(product_id), thash)).fetchone()
            if dup:
                raise ReviewRejected(
                    "Đánh giá này đã có người viết nguyên văn cho sản phẩm rồi, "
                    "bạn viết cảm nhận của riêng mình nhé.", "duplicate")
            since = (now - self.rate_limit_window).isoformat()
            recent = conn.execute(
                "SELECT COUNT(*) AS n FROM user_reviews WHERE session_hash=? AND created_at>=?",
                (shash, since)).fetchone()["n"]
            if recent >= self.rate_limit_count:
                raise ReviewRejected(
                    f"Bạn viết hơi nhanh (tối đa {self.rate_limit_count} đánh giá trong "
                    f"{int(self.rate_limit_window.total_seconds() // 60)} phút). "
                    "Nghỉ một lát rồi viết tiếp nhé.", "rate_limit")
            rid = f"user::{uuid.uuid4().hex[:16]}"
            conn.execute(
                "INSERT INTO user_reviews (id, product_id, rating, text, author, "
                "created_at, status, session_hash, text_hash) VALUES (?,?,?,?,?,?,?,?,?)",
                (rid, str(product_id), stars, body, name, now.isoformat(),
                 "visible", shash, thash))
            self._bump_version(conn)
        # Trả thẳng bản ghi vừa ghi, không mở thêm kết nối đọc lại (v12:
        # giao dịch ghi càng ngắn càng ít khóa khi nhiều người gửi cùng lúc).
        return {"review_id": rid, "product_id": str(product_id), "rating": stars,
                "text": body, "kind": USER_KIND, "source": "user",
                "source_label": USER_SOURCE_LABEL, "license": None,
                "author": name or None, "created_at": now.isoformat(),
                "status": "visible"}

    # ------------------------------------------------------------- đọc
    @staticmethod
    def _to_dict(row: sqlite3.Row) -> dict:
        """Một dòng SQLite -> dict đánh giá dùng chung với catalog/so sánh/hỏi đáp."""
        return {
            "review_id": row["id"],
            "product_id": row["product_id"],
            "rating": row["rating"],
            "text": row["text"],
            "kind": USER_KIND,
            "source": "user",
            "source_label": USER_SOURCE_LABEL,
            "license": None,
            "author": row["author"] or None,
            "created_at": row["created_at"],
            "status": row["status"],
        }

    def get_review(self, review_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM user_reviews WHERE id=?",
                               (review_id,)).fetchone()
        return self._to_dict(row) if row else None

    def list_reviews(self, product_id: str, include_hidden: bool = False) -> list[dict]:
        """Đánh giá người dùng của một sản phẩm, mới nhất trước."""
        sql = "SELECT * FROM user_reviews WHERE product_id=?"
        if not include_hidden:
            sql += " AND status='visible'"
        sql += " ORDER BY created_at DESC, id DESC"
        with self._connect() as conn:
            rows = conn.execute(sql, (str(product_id),)).fetchall()
        return [self._to_dict(r) for r in rows]

    def list_recent(self, limit: int = 50, include_hidden: bool = True) -> list[dict]:
        """Đánh giá mới nhất toàn hệ thống (cho quản trị ẩn/hiện)."""
        sql = "SELECT * FROM user_reviews"
        if not include_hidden:
            sql += " WHERE status='visible'"
        sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
        with self._connect() as conn:
            rows = conn.execute(sql, (int(limit),)).fetchall()
        return [self._to_dict(r) for r in rows]

    def counts_by_product(self) -> dict[str, int]:
        """Số đánh giá người dùng đang hiển thị theo sản phẩm (đọc tươi mỗi lượt)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT product_id, COUNT(*) AS n FROM user_reviews "
                "WHERE status='visible' GROUP BY product_id").fetchall()
        return {r["product_id"]: r["n"] for r in rows}

    def total_visible(self) -> int:
        with self._connect() as conn:
            return conn.execute(
                "SELECT COUNT(*) AS n FROM user_reviews WHERE status='visible'"
            ).fetchone()["n"]

    # ------------------------------------------------------------- quản trị
    def set_status(self, review_id: str, status: str) -> bool:
        """Ẩn/hiện một đánh giá (ẩn khỏi danh sách, so sánh và hỏi đáp)."""
        if status not in ("visible", "hidden"):
            raise ValueError("status phải là 'visible' hoặc 'hidden'")
        with self._connect() as conn:
            cur = conn.execute("UPDATE user_reviews SET status=? WHERE id=?",
                               (status, review_id))
            if cur.rowcount > 0:
                self._bump_version(conn)
            return cur.rowcount > 0

    def hide_review(self, review_id: str) -> bool:
        return self.set_status(review_id, "hidden")

    def unhide_review(self, review_id: str) -> bool:
        return self.set_status(review_id, "visible")


def merge_user_reviews(catalog_reviews: list[dict] | None,
                       user_reviews: list[dict] | None) -> list[dict]:
    """Danh sách đánh giá đầy đủ của một sản phẩm: người dùng viết (mới nhất)
    trước, rồi đánh giá catalog (thật nguồn công khai hoặc tham chiếu).

    Thứ tự này để đánh giá vừa viết hiện ngay đầu danh sách; chấm điểm/hỏi đáp
    dùng toàn bộ danh sách nên cập nhật tức thì."""
    return list(user_reviews or []) + list(catalog_reviews or [])
