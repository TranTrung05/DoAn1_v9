# repo: src/msa/perf_cache.py
"""Cache kết quả dùng chung giữa các phiên (v12): tối ưu đồng thời 0 đồng.

Đo tải 16/12: một tiến trình Streamlit là nút thắt CPU — 5 người mượt,
20 người bắt đầu chậm, 80 người chờ 5–11,7 giây. Phần lớn lượt chat trong
demo/lớp học lặp lại cùng câu hỏi mẫu ("Tìm giày sneaker đen đi bộ",
"cái nào tốt nhất?") nên cache kết quả dùng chung cho mọi phiên là đòn
bẩy lớn nhất mà không đổi kiến trúc:

- Khóa chuẩn hoá (bỏ dấu, gộp khoảng trắng) nên "áo thun trắng" và
  "ao thun trang" dùng chung một mục.
- Single-flight: 40 người hỏi cùng câu cùng giây chỉ MỘT luồng tính,
  các luồng còn lại chờ rồi dùng chung kết quả (chống stampede).
- TTL + LRU giới hạn số mục để RAM không phình.
- Vô hiệu theo phiên bản dữ liệu: khóa của hỏi đáp/so sánh kèm
  ``version`` của kho đánh giá người dùng; có đánh giá mới viết (hoặc bị
  ẩn) là version tăng, mục cũ tự hết hiệu lực — không bao giờ trả điểm
  cũ sau khi có đánh giá mới.
- Trả bản sao sâu (deepcopy) để phiên này sửa kết quả không làm bẩn
  cache của phiên khác.

Giới hạn nói thẳng: cache nằm trong một tiến trình; chạy nhiều tiến trình
thì mỗi tiến trình một cache (xem docs/CONCURRENCY_PERFORMANCE.md).
"""
from __future__ import annotations

import copy
import threading
import time
from collections import OrderedDict
from typing import Any, Callable

from msa.textnorm import normalize


def norm_key(*parts: Any) -> tuple:
    """Khóa cache chuẩn hoá: chuỗi bỏ dấu/gộp khoảng trắng, còn lại giữ nguyên."""
    out = []
    for p in parts:
        if isinstance(p, str):
            out.append(" ".join(normalize(p).split()))
        elif isinstance(p, (list, tuple)):
            out.append(tuple(norm_key(x)[0] if isinstance(x, str) else x for x in p))
        else:
            out.append(p)
    return tuple(out)


class SharedCache:
    """Cache TTL + LRU + single-flight, an toàn đa luồng."""

    def __init__(self, max_entries: int = 512, ttl_seconds: float = 600.0):
        self.max_entries = max_entries
        self.ttl = ttl_seconds
        self._data: OrderedDict[tuple, tuple[float, Any]] = OrderedDict()
        self._inflight: dict[tuple, threading.Event] = {}
        self._lock = threading.Lock()
        self.hits = 0
        self.misses = 0
        self.waits = 0

    def get_or_compute(self, key: tuple, compute: Callable[[], Any]) -> Any:
        """Lấy từ cache; chưa có thì một luồng tính, luồng khác chờ dùng chung."""
        while True:
            with self._lock:
                now = time.monotonic()
                hit = self._data.get(key)
                if hit is not None and now - hit[0] < self.ttl:
                    self._data.move_to_end(key)
                    self.hits += 1
                    return copy.deepcopy(hit[1])
                event = self._inflight.get(key)
                if event is None:
                    event = threading.Event()
                    self._inflight[key] = event
                    self.misses += 1
                    break  # luồng này tính
                self.waits += 1
            event.wait(timeout=120)
            # Luồng tính xong (hoặc lỗi): vòng lại đọc cache; nếu vẫn chưa có
            # (luồng kia lỗi) thì một luồng chờ sẽ trở thành luồng tính mới.
        try:
            value = compute()
        except BaseException:
            with self._lock:
                self._inflight.pop(key, None)
                event.set()
            raise
        with self._lock:
            self._data[key] = (time.monotonic(), copy.deepcopy(value))
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)
            self._inflight.pop(key, None)
            event.set()
        return value

    def invalidate(self, prefix: tuple | None = None) -> int:
        """Xoá mục theo tiền tố khóa (None = xoá hết). Trả số mục đã xoá."""
        with self._lock:
            if prefix is None:
                n = len(self._data)
                self._data.clear()
                return n
            keys = [k for k in self._data if k[:len(prefix)] == prefix]
            for k in keys:
                del self._data[k]
            return len(keys)

    def stats(self) -> dict:
        with self._lock:
            total = self.hits + self.misses
            return {"entries": len(self._data), "hits": self.hits,
                    "misses": self.misses, "waits": self.waits,
                    "hit_rate": round(self.hits / total, 3) if total else None}
