# repo: app_streamlit.py
"""Giao diện Streamlit demo MSA: chatbot một ô chat (v14, mặc định; ?ui=tabs = 4 tab cũ theo slide).
Tối ưu đồng thời (v12): cache kết quả dùng chung giữa các phiên (single-flight,
vô hiệu khi có đánh giá mới), giới hạn đồng thời tìm ảnh, ảnh thu nhỏ cho danh
sách, xếp hạng lại tìm ảnh theo thuộc tính (độ dài tay/màu) kèm ghi chú trung thực.
Thanh bên trái là lịch sử trò chuyện bền SQLite (v14, mở lại hỏi tiếp được,
trạng thái hệ thống thu gọn bên dưới); ý định thông tin hệ thống/giới thiệu/
nhóm hàng ngoài catalog (kính cận, chăm sóc da) trả lời trung thực, không
trả sản phẩm khác loại thay thế.
Đánh giá bấm xem được (v8) và VIẾT được (v9): thẻ sản phẩm có nút xem/viết đánh giá,
đánh giá người dùng viết lưu SQLite bền, hiện ngay cho mọi phiên và cập nhật luôn
vào so sánh/hỏi đáp, nhãn riêng phân biệt đánh giá thật nguồn công khai/tham chiếu.

Chạy (từ thư mục này):
  MSA_DEMO_MOCK=1 MSA_LLM_MOCK=1 streamlit run app_streamlit.py     # demo mock, không cần dữ liệu thật
  streamlit run app_streamlit.py                                     # dữ liệu thật nếu đã sinh catalog/index

- Tìm bằng ảnh: chạy ngay trong tiến trình này (một tiến trình duy nhất, không cần API/tunnel);
  model DINOv2-S nạp lười khi bấm tìm lần đầu. Đặt MSA_API_URL nếu muốn gọi API riêng như cũ.
  Chưa có index thì báo rõ chưa sẵn sàng (không giả kết quả). Ảnh chỉ xử lý cục bộ.
- Tìm bằng chữ: TextSearcher hiện có trên catalog.
- Hỏi đáp: ChromaDB lưu vector đánh giá (MSA_QA_BACKEND=chroma theo slide), trả lời dẫn nguồn,
  thiếu căn cứ thì từ chối. Gemini qua LLMGateway, mock khi MSA_LLM_MOCK=1 / không có key.
- So sánh đánh giá: chấm 5 tiêu chí từ đánh giá thật, xếp hạng phù hợp nhất theo nhu cầu
  và tốt nhất tổng thể, kèm trích dẫn bằng chứng.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import streamlit as st  # noqa: E402

st.set_page_config(page_title="MSA – Trợ lý mua sắm đa phương thức", layout="wide",
                   page_icon=":material/checkroom:")
from msa import ui_theme  # noqa: E402

st.html(ui_theme.CSS)


def _load_gemini_env() -> None:
    """Đọc riêng các biến GEMINI_* từ MSA_ENV_FILE (mặc định .env cạnh file này).
    Không in giá trị, không ghi đè biến đã đặt, bỏ cặp <...> bao ngoài giá trị."""
    if os.environ.get("MSA_LLM_MOCK") == "1":
        return
    path = Path(os.environ.get("MSA_ENV_FILE") or Path(__file__).resolve().parent / ".env")
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        value = value.strip().strip("\"'")
        if value.startswith("<") and value.endswith(">"):
            value = value[1:-1].strip()
        if sep and key.strip().startswith("GEMINI_") and value:
            os.environ.setdefault(key.strip(), value)


_load_gemini_env()
if st.query_params.get("ui") == "tabs":
    st.title("MSA – Trợ lý mua sắm đa phương thức")


@st.cache_resource
def load_catalog():
    if os.environ.get("MSA_DEMO_MOCK") == "1":
        from msa.demo_data import demo_catalog
        return demo_catalog(), "demo mock (dữ liệu tự soạn, không phải dữ liệu thật)"
    from msa.api.main import _default_catalog
    path, _ = _default_catalog()
    if not Path(path).exists():
        return None, f"chưa có catalog tại {path} — sinh dữ liệu theo README hoặc chạy MSA_DEMO_MOCK=1"
    from msa.real_data import load_full_catalog
    merged, ref_stats = load_full_catalog(path)
    n_own = sum(1 for revs in merged.reviews for r in (revs or [])
                if r.get("kind") != "reference_same_category")
    note = f"dữ liệu thật (+ ViMRHP, {n_own} đánh giá của chính sản phẩm)"
    if ref_stats["products_supplemented"]:
        note += (f"; {ref_stats['products_supplemented']} sản phẩm được bổ sung "
                 f"{ref_stats['reviews_added']} đánh giá tham chiếu cùng loại từ nguồn công khai "
                 "(ViMRHP + Amazon Reviews 2023), có nhãn nguồn rõ ràng")
    return merged, note


def _chroma_dir() -> str:
    """ChromaDB persistent mặc định: nạp 9.317 đánh giá một lần, lần mở sau đọc lại ngay
    (trước đây ephemeral nên mỗi lần khởi động phải nạp lại toàn bộ)."""
    return os.environ.get("MSA_CHROMA_DIR") or str(
        Path(__file__).resolve().parent / "runtime" / "chroma")


@st.cache_resource
def load_gateway():
    """Một LLMGateway chung cho hỏi đáp và trò chuyện: chung giới hạn lượt gọi và cache.
    Câu đã hỏi lấy lại từ cache trên đĩa nên không tốn thêm quota."""
    from msa.llm_gateway import LLMGateway
    from msa.paths import runtime_dir
    return LLMGateway(
        mock=os.environ.get("MSA_LLM_MOCK") == "1" or not os.environ.get("GEMINI_API_KEY"),
        timeout=20, max_retries=1, backoff_max=5,
        cache_path=str(runtime_dir() / "cache" / "llm_cache_app.sqlite"),
        log_path=str(runtime_dir() / "logs" / "llm_calls.jsonl"))


@st.cache_resource
def load_qa(_catalog):
    """Chỉ gọi khi người dùng bấm Hỏi lần đầu (hoặc luồng prewarm nền) — mở trang không chờ Chroma."""
    from msa.rag.chroma_store import ChromaReviewQA, ChromaReviewStore, ChromaUnavailable
    try:
        store = ChromaReviewStore(persist_dir=_chroma_dir())
        _expected = sum(1 for revs in _catalog.reviews for r in (revs or []) if r.get("kind") != "reference_same_category")
        if store.count() < _expected:
            store.ingest_products(_catalog.to_dict("records"))
        gateway = load_gateway()
        # Đánh giá người dùng vừa viết đọc tươi từ SQLite mỗi câu hỏi (v9):
        # hỏi đáp cập nhật ngay, ẩn đánh giá cũng có hiệu lực ngay.
        return (ChromaReviewQA(store, gateway=gateway,
                               extra_reviews_provider=lambda pid: _user_store().list_reviews(str(pid))),
                f"ChromaDB: {store.count()} đánh giá")
    except ChromaUnavailable as e:
        return None, str(e)


# --- Lịch sử trò chuyện bền (v14) -------------------------------------------
# Trước v14 lịch sử chỉ nằm trong session_state: tải lại trang / tunnel rớt /
# máy chủ khởi động lại là mất hết câu cũ. Nay lưu SQLite trên máy chạy demo,
# thanh bên trái là danh sách cuộc trò chuyện mở lại hỏi tiếp được; trạng
# thái hệ thống thu gọn vào mục mở rộng bên dưới. Khách phân biệt bằng mã ẩn
# danh giữ trong địa chỉ trang (tham số khach): đổi trình duyệt/thiết bị mà
# không mang theo địa chỉ này thì là khách mới, không phải tài khoản đăng nhập.
@st.cache_resource
def _history_store():
    from msa.chat_history import ChatHistoryStore
    return ChatHistoryStore()


def _clear_transient_state():
    """Xóa trạng thái mở ảnh/đánh giá của cuộc trò chuyện cũ khi chuyển cuộc:
    khóa theo vị trí tin nhắn nên không xóa sẽ mở nhầm thẻ ở cuộc mới."""
    for _k in list(st.session_state.keys()):
        if _k.startswith(("review_panel_", "review_mode_", "review_shown_",
                          "review_flash_", "big_img_", "ev_shown_")):
            del st.session_state[_k]


def _open_conversation(cid):
    conv = _history_store().get_conversation(st.session_state["chat_owner_id"], cid) \
        if cid else None
    _clear_transient_state()
    if conv:
        st.session_state["chat_conversation_id"] = conv["id"]
        st.session_state["chat_history"] = conv["history"]
        st.session_state["chat_session"] = conv["context"] or {}
        st.query_params["chat"] = conv["id"]
    else:
        st.session_state["chat_conversation_id"] = None
        st.session_state["chat_history"] = []
        st.session_state["chat_session"] = {}
        if "chat" in st.query_params:
            del st.query_params["chat"]


if st.query_params.get("ui") != "tabs":
    import re as _re
    import uuid as _uuid2
    _owner_q = st.query_params.get("khach") or ""
    if not _re.fullmatch(r"[a-f0-9]{16,64}", _owner_q):
        _owner_q = _uuid2.uuid4().hex
        st.query_params["khach"] = _owner_q
    st.session_state["chat_owner_id"] = _owner_q
    if "chat_history" not in st.session_state:
        _open_conversation(st.query_params.get("chat"))
    st.sidebar.html(ui_theme.BRAND)
    if st.sidebar.button("Cuộc trò chuyện mới", key="chat_new", width="stretch",
                         type="primary", icon=":material/add:"):
        _open_conversation(None)
        st.rerun()
    _convs = _history_store().list_conversations(_owner_q)
    if not _convs:
        st.sidebar.caption("Nhắn câu đầu tiên, cuộc trò chuyện sẽ được lưu ở đây.")
    for _conv in _convs:
        _active = _conv["id"] == st.session_state.get("chat_conversation_id")
        _c_open, _c_del = st.sidebar.columns([5, 1])
        _label = _conv["title"] or "Cuộc trò chuyện"
        if _c_open.button(_label, key=f"chat_open_{_conv['id']}", width="stretch",
                          type="secondary" if _active else "tertiary",
                          help=f"{_conv['n_messages'] // 2} lượt hỏi–đáp"):
            _open_conversation(_conv["id"])
            st.rerun()
        if _c_del.button("", key=f"chat_del_{_conv['id']}", type="tertiary",
                         icon=":material/delete:", help="Xóa cuộc trò chuyện này"):
            _history_store().delete_conversation(_owner_q, _conv["id"])
            if _active:
                _open_conversation(None)
            st.rerun()

catalog, catalog_note = load_catalog()
_status = st.sidebar.expander("Trạng thái hệ thống", expanded=False)
_status.caption("Lịch sử lưu trên máy chạy demo theo mã khách trong địa chỉ trang; "
                "đổi trình duyệt mà không dùng địa chỉ này thì không thấy lịch sử cũ.")
_status.write(catalog_note)
if catalog is None:
    st.error("Chưa có dữ liệu sản phẩm. " + catalog_note)
    st.stop()
_status.write(f"Sản phẩm: {len(catalog)}")
if "price" in catalog and catalog.price.isna().all():
    _status.caption("Catalog hiện chưa có dữ liệu giá/size — hệ thống không bịa giá; "
                       "nhập điều kiện giá sẽ được bỏ qua kèm ghi chú và trả sản phẩm gần nhất.")
_status.write("Hỏi đáp: sẵn sàng (ChromaDB nạp khi hỏi lần đầu)")
_status.write("Gemini: " + ("mock (không gọi mạng)" if os.environ.get("MSA_LLM_MOCK") == "1"
                               or not os.environ.get("GEMINI_API_KEY") else "thật qua LLMGateway"))
from msa.paths import visual_index_dir  # noqa: E402
_idx_cfg = visual_index_dir() / "config.json"
if _idx_cfg.exists():
    import json as _json
    _n = _json.loads(_idx_cfg.read_text(encoding="utf-8")).get("n_items")
    _status.write(f"Tìm bằng ảnh: sẵn sàng (index DINOv2-S/FAISS {_n} sản phẩm)")
else:
    _status.write("Tìm bằng ảnh: chưa có index DINOv2-S/FAISS")
_status.caption("Cách dùng: nhắn trong ô chat, hệ thống tự chọn chức năng theo ngữ cảnh. "
                   "Lần đầu tìm bằng ảnh máy cần nạp model nên chậm hơn các lần sau.")



# Sản phẩm có đánh giá thật (ViMRHP) xếp trước — mặc định hỏi đáp/so sánh phải là
# sản phẩm có đánh giá, nếu không hệ thống luôn báo thiếu căn cứ (lỗi UX đã gặp).
@st.cache_resource
def _derived(_catalog):
    """Dữ liệu dẫn xuất tính một lần cho cả phiên (trước đây tính lại mỗi rerun).
    Phân biệt đánh giá riêng của sản phẩm và đánh giá tham chiếu cùng loại."""
    own, ref = {}, {}
    for pid, revs in zip(_catalog.product_id, _catalog.reviews):
        revs = revs or []
        own[pid] = sum(1 for r in revs if r.get("kind") != "reference_same_category")
        ref[pid] = sum(1 for r in revs if r.get("kind") == "reference_same_category")
    own_ids = sorted((p for p in own if own[p] > 0), key=lambda p: -own[p])
    ref_ids = [p for p in _catalog.product_id if own[p] == 0 and ref[p] > 0]
    titles = {r.product_id: r.title for r in _catalog.itertuples()}
    # Mặc định hỏi đáp/so sánh: giày có đánh giá thật khớp nhu cầu mẫu
    # "đi bộ nhiều, êm chân, bền" (trước đây là nhẫn titan nhiều đánh giá nhất,
    # so sánh nhẫn theo tiêu chí êm chân trông rất kỳ khi demo).
    from msa.textnorm import normalize as _vn
    walk_kw = ["the thao", "sneaker", "chay", "di bo", "em chan", "giay vai", "giay luoi"]
    ptype = {r.product_id: r.product_type for r in _catalog.itertuples()}
    footwear = [p for p in own_ids if ptype.get(p) == "footwear"]
    heel_kw = ["cao got", "guoc", "got nhon"]
    footwear.sort(key=lambda p: (-(sum(k in _vn(titles[p] or "", expand_teencode=False)
                                       for k in walk_kw)
                                   - 2 * sum(k in _vn(titles[p] or "", expand_teencode=False)
                                             for k in heel_kw)), -own[p]))
    default_ids = footwear[:3] if len(footwear) >= 3 else own_ids[:3]
    return (own_ids + ref_ids, own_ids, titles, own, ref, default_ids)


reviewed_ids, own_reviewed_ids, titles, own_count, ref_count, default_ids = _derived(catalog)


@st.cache_resource
def _user_store():
    """Kho đánh giá người dùng viết (SQLite bền trong runtime/, v9)."""
    from msa.user_reviews import UserReviewStore
    return UserReviewStore()


@st.cache_resource
def _shared_cache():
    """Cache kết quả dùng chung mọi phiên (v12): tìm chữ/hỏi đáp/so sánh/
    tìm ảnh lặp lại không tính lại; single-flight chống 40 người hỏi cùng
    câu cùng giây dồn CPU. Khóa hỏi đáp/so sánh kèm version kho đánh giá
    nên có đánh giá mới là mục cũ tự hết hiệu lực."""
    from msa.perf_cache import SharedCache
    return SharedCache(max_entries=512, ttl_seconds=600)


@st.cache_resource
def _visual_gate():
    """Giới hạn tìm ảnh đồng thời (v12): model DINOv2 nặng CPU nhất, để
    20 người gửi ảnh cùng lúc tự do sẽ làm chậm mọi chức năng khác.
    Tối đa 2 lượt suy luận cùng lúc, lượt khác xếp hàng chờ có thông báo."""
    import threading
    return threading.BoundedSemaphore(2)


user_store = _user_store()
# Đọc tươi mỗi lượt chạy trang (không cache số đếm): đánh giá vừa gửi ở phiên
# khác hiện ngay trong phiên này.
user_count = user_store.counts_by_product()
if "review_session_key" not in st.session_state:
    import uuid as _uuid
    st.session_state["review_session_key"] = _uuid.uuid4().hex
_status.write(f"Đánh giá người dùng đã viết: {sum(user_count.values())} "
                 "(lưu bền trên máy chạy demo)")
_status.caption("Thẻ sản phẩm có nút \"Viết đánh giá\": gửi xong hiện ngay cho "
                   "mọi người cùng xem và cập nhật luôn vào so sánh/hỏi đáp.")
_cache_stats = _shared_cache().stats()
_status.caption(f"Cache dùng chung giữa các phiên: {_cache_stats['entries']} mục, "
                   f"tỉ lệ trúng {_cache_stats['hit_rate'] if _cache_stats['hit_rate'] is not None else '—'} "
                   "(nhiều người hỏi cùng câu không tính lại).")
# Quản trị đánh giá người dùng (v9): chỉ hiện khi đặt MSA_REVIEW_ADMIN_CODE.
# Ẩn là ẩn khỏi danh sách/so sánh/hỏi đáp ngay, không xóa cứng.
if os.environ.get("MSA_REVIEW_ADMIN_CODE"):
    with st.sidebar.expander("Quản trị đánh giá người dùng", key="review_admin_expander"):
        _code = st.text_input("Mã quản trị", type="password", key="review_admin_code")
        if _code == os.environ["MSA_REVIEW_ADMIN_CODE"]:
            for _rv in _user_store().list_recent(limit=20):
                st.caption(f"{_rv['rating']}★ · {_rv['product_id']} · "
                           f"{_rv.get('author') or 'ẩn danh'} · {_rv['status']}")
                st.caption((_rv["text"] or "")[:160])
                if _rv["status"] == "visible":
                    if st.button("Ẩn đánh giá này", key=f"hide_{_rv['review_id']}"):
                        _user_store().hide_review(_rv["review_id"])
                        st.rerun()
                elif st.button("Hiện lại đánh giá này", key=f"unhide_{_rv['review_id']}"):
                    _user_store().unhide_review(_rv["review_id"])
                    st.rerun()
        elif _code:
            st.caption("Mã quản trị chưa đúng.")
# Sản phẩm chỉ có đánh giá người dùng viết cũng vào danh sách chọn hỏi đáp/so sánh.
reviewed_ids = reviewed_ids + [p for p in user_count
                               if p in titles and p not in reviewed_ids]
rev_count = {p: own_count.get(p, 0) + ref_count.get(p, 0) + user_count.get(p, 0)
             for p in titles}


def _filter_by_name(ids, query, keep=(), limit=200):
    """Lọc danh sách chọn theo tên, không dấu, giới hạn 200 để điện thoại không nặng.
    Sản phẩm mặc định (keep) luôn ở trong danh sách."""
    from msa.textnorm import normalize as _vn
    q = _vn(query or "", expand_teencode=False)
    if not q:
        base = list(ids[:limit])
    else:
        base = [p for p in ids if q in _vn(titles.get(p, ""), expand_teencode=False)][:limit]
    for p in keep:
        if p in titles and p not in base:
            base.insert(0, p)
    return base


def _label(p):
    parts = []
    if own_count.get(p, 0):
        parts.append(f"{own_count[p]} đánh giá thật")
    if user_count.get(p, 0):
        parts.append(f"{user_count[p]} đánh giá người dùng viết")
    if ref_count.get(p, 0) and not own_count.get(p, 0):
        parts.append(f"{ref_count[p]} đánh giá tham chiếu cùng loại")
    return f"{titles[p]} ({p}, {'; '.join(parts) if parts else 'chưa có đánh giá'})"


# --- Ảnh sản phẩm -----------------------------------------------------------
# FPI: ảnh thật local. Ưu tiên bản nét fpi_images_hires (rộng 480 px, tải từ
# Marqo/KAGL bằng scripts/fetch_hires_images.py); ảnh gốc fpi_images chỉ
# 60x80 px, hiển thị 150 px bị phóng 2,5 lần nên mờ (lỗi Trung báo 16/12).
# ViMRHP: URL ảnh Shopee trong specs["image_urls"] (CDN, 480x480, đủ nét).
# Không có cả hai -> khung giữ chỗ "Chưa có ảnh", không để trống trơn.
_SHARED_DIR = Path(os.environ.get("MSA_SHARED_DATA")
                   or Path(__file__).resolve().parent / "runtime" / "shared_data")


_LOCAL_IMAGES = None
_HIRES_IMAGES = None


def _local_image_names() -> set:
    global _LOCAL_IMAGES
    if _LOCAL_IMAGES is None:
        d = _SHARED_DIR / "fpi_images"
        _LOCAL_IMAGES = set(os.listdir(d)) if d.is_dir() else set()
    return _LOCAL_IMAGES


def _hires_image_names() -> set:
    global _HIRES_IMAGES
    if _HIRES_IMAGES is None:
        d = _SHARED_DIR / "fpi_images_hires"
        _HIRES_IMAGES = set(os.listdir(d)) if d.is_dir() else set()
    return _HIRES_IMAGES


def _image_source(row):
    # Ảnh dự phòng local cho sản phẩm mặc định demo (CDN Shopee lỗi vẫn có ảnh).
    fallback = _SHARED_DIR / "default_images" / f"{row.get('product_id')}.jpg"
    if fallback.exists():
        return str(fallback)
    paths = row.get("image_paths")
    if paths is not None:
        names = _local_image_names()
        for rel in list(paths):
            if rel:
                name = Path(rel).name
                if name in _hires_image_names():
                    return str(_SHARED_DIR / "fpi_images_hires" / name)
                if name in names:
                    return str(_SHARED_DIR / "fpi_images" / name)
                p = Path(rel)
                if p.is_absolute() and p.exists():
                    return str(p)
    specs = row.get("specs") or {}
    if isinstance(specs, dict):
        for url in specs.get("image_urls") or []:
            if isinstance(url, str) and url.startswith("http"):
                return url
    return None


@st.cache_resource
def _image_map(_catalog):
    return {r["product_id"]: _image_source(r) for r in _catalog.to_dict("records")}


image_by_id = _image_map(catalog)
n_with_image = sum(1 for v in image_by_id.values() if v)
_status.write(f"Ảnh sản phẩm: {n_with_image}/{len(catalog)} có ảnh "
                 f"(FPI: {len(_hires_image_names())} ảnh nét 480 px, còn lại 60×80 px; "
                 "ViMRHP qua CDN Shopee)")


def _thumb_source(src):
    """Ảnh thu nhỏ rộng 300 px cho danh sách thẻ (v12): bản nét 480 px tải
    cho 9 thẻ x nhiều phiên là tốn băng thông tunnel; thu nhỏ sinh một lần
    vào runtime/thumbs rồi dùng chung. Ảnh URL CDN giữ nguyên."""
    if not src or str(src).startswith("http"):
        return src
    try:
        src_p = Path(src)
        thumb = Path(__file__).resolve().parent / "runtime" / "thumbs" / src_p.name
        if not thumb.exists():
            from PIL import Image
            thumb.parent.mkdir(parents=True, exist_ok=True)
            with Image.open(src_p) as im:
                im.convert("RGB").resize((300, int(300 * im.height / max(im.width, 1)))).save(
                    thumb, quality=82)
        return str(thumb)
    except Exception:  # noqa: BLE001 - thu nhỏ lỗi thì dùng ảnh gốc
        return src


def product_card(container, pid, title=None, lines=(), key_scope="card"):
    """Thẻ sản phẩm: ảnh (hoặc khung giữ chỗ) + tên + dòng thông tin phụ.

    key_scope phải duy nhất theo lượt tin nhắn + vị trí thẻ (v13): cùng một
    sản phẩm xuất hiện nhiều lần trong lịch sử chat (tìm lại, gửi ảnh hai
    lần, so sánh) mà khóa chỉ theo mã sản phẩm thì Streamlit báo
    DuplicateElementKey và sập cả trang (lỗi Trung báo 16/12). Trạng thái
    mở ảnh lớn cũng theo key_scope nên bấm thẻ nào mở đúng thẻ đó."""
    with container:
        src = image_by_id.get(pid)
        if src:
            # Ảnh gốc nhỏ 60x80 (chưa có bản nét): hiển thị 90 px thay vì
            # 150 px để đỡ mờ; ảnh nét hiển thị bản thu nhỏ 300 px, bấm nút
            # mới tải bản lớn 480 px (trước đây expander vẫn gửi cả hai bản
            # xuống trình duyệt mỗi lượt vẽ lại lịch sử chat).
            _lowres = "fpi_images" in str(src) and "fpi_images_hires" not in str(src)
            st.html(ui_theme.picture(src if _lowres else _thumb_source(src),
                                     title or titles.get(pid, pid), small=_lowres))
            if not _lowres:
                _big_key = f"big_img_{key_scope}_{pid}"
                if st.session_state.get(_big_key):
                    st.image(src, width=480)
                    if st.button("Thu nhỏ ảnh", key=f"big_off_{key_scope}_{pid}"):
                        st.session_state[_big_key] = False
                        st.rerun()
                elif st.button("Xem ảnh lớn", key=f"big_on_{key_scope}_{pid}",
                               type="tertiary", icon=":material/zoom_in:"):
                    st.session_state[_big_key] = True
                    st.rerun()
        else:
            st.html(ui_theme.picture(None))
        st.html(ui_theme.facts(title or titles.get(pid, pid), [*lines, f"Mã: {pid}"]))


# --- Xem đánh giá (v8) -------------------------------------------------------
# Trước v8 trích dẫn/bằng chứng chỉ là chữ tĩnh, thẻ sản phẩm không xem được
# đánh giá. Nay: mọi trích dẫn và bằng chứng bấm mở nguyên văn, thẻ sản phẩm có
# nút "Xem đánh giá" mở danh sách ngay trong chat (hiện dần 5/lần). Trạng thái
# mở/xem thêm nằm trong session_state nên lịch sử hội thoại không mất khi rerun.
@st.cache_resource
def _reviews_by_id(_catalog):
    return {pid: (revs or []) for pid, revs in zip(_catalog.product_id, _catalog.reviews)}


reviews_by_id = _reviews_by_id(catalog)


def all_reviews(pid):
    """Toàn bộ đánh giá của sản phẩm: người dùng viết (mới nhất, đọc tươi từ
    SQLite) + catalog (thật nguồn công khai hoặc tham chiếu cùng loại)."""
    from msa.user_reviews import merge_user_reviews
    return merge_user_reviews(reviews_by_id.get(pid, []),
                              user_store.list_reviews(str(pid)))


def _review_record(rv, pid=None):
    """Chuẩn hoá một đánh giá/trích dẫn/bằng chứng; thiếu nguyên văn (lịch sử cũ)
    thì tra lại trong catalog theo product_id + review_id."""
    from msa.review_view import normalize_review
    rec = normalize_review(rv, product_id=pid or rv.get("product_id"))
    if not rec["text"] and rec["product_id"]:
        rid = str(rv.get("review_id") or rv.get("chunk_id") or "")
        for full in all_reviews(rec["product_id"]):
            if str(full.get("review_id")) == rid:
                rec = normalize_review(full, product_id=rec["product_id"])
                break
    return rec


def _escape_md(text):
    """Thoát ký tự markdown/HTML trong nội dung người dùng viết: hiển thị chữ
    thuần, không chèn được mã hiển thị qua đánh giá."""
    import html as _html
    t = _html.escape(text or "")
    for ch in "\\`*_{}[]()#+-.!|<>":
        t = t.replace(ch, "\\" + ch)
    return t.replace("\n", "  \n")


def _render_review_record(rec):
    with st.container(border=True):
        st.markdown(f"**{rec['stars']}** · {rec['label']}")
        st.markdown(_escape_md(rec["text"]) or "(đánh giá không có nội dung chữ)")
        _meta = []
        if rec.get("author"):
            _meta.append(f"Người viết: {rec['author']}")
        if rec.get("created_at"):
            try:
                from datetime import datetime, timedelta, timezone
                _dt = datetime.fromisoformat(str(rec["created_at"])).astimezone(
                    timezone(timedelta(hours=7)))
                _meta.append("Viết lúc " + _dt.strftime("%H:%M %d/%m/%Y"))
            except ValueError:
                pass
        if rec.get("source_label") or rec.get("source"):
            _meta.append(f"Nguồn: {rec.get('source_label') or rec['source']}")
        if rec.get("license"):
            _meta.append(str(rec["license"]))
        if rec.get("review_id"):
            _meta.append(f"Mã đánh giá: {rec['review_id']}")
        if _meta:
            st.caption(" · ".join(_meta))


def _render_citations(citations, key_scope="citations"):
    """Trích dẫn hỏi đáp: mỗi nguồn là một mục bấm mở xem nguyên văn + sao + nhãn."""
    if not citations:
        return
    st.caption("Nguồn đánh giá — bấm từng mục để xem nguyên văn:")
    for i, c in enumerate(citations, 1):
        rec = _review_record(c)
        _who = titles.get(rec["product_id"], rec["product_id"] or "")
        with st.expander(f"[{i}] {rec['stars']} · {rec['label']} · {_who}",
                         key=f"cite_{key_scope}_{i}"):
            _render_review_record(rec)


def _review_button(container, pid, panel_key, slot):
    """Nút xem + nút viết đánh giá trên thẻ sản phẩm (v9: viết được ở mọi thẻ,
    kể cả sản phẩm chưa có đánh giá nào — người viết đầu tiên)."""
    n_own, n_ref, n_user = (own_count.get(pid, 0), ref_count.get(pid, 0),
                            user_count.get(pid, 0))
    with container:
        if n_own or n_user:
            label = f"Xem {n_own + n_user} đánh giá"
            if n_user:
                label += f" ({n_user} người dùng viết)"
        elif n_ref:
            label = f"Xem {n_ref} đánh giá tham chiếu"
        else:
            label = None
        if label and st.button(label, key=f"review_btn_{panel_key}_{slot}_{pid}",
                               width="stretch"):
            st.session_state[f"review_panel_{panel_key}"] = pid
            st.session_state[f"review_mode_{panel_key}"] = "view"
            st.session_state[f"review_shown_{panel_key}_{pid}"] = 5
        if st.button("Viết đánh giá", key=f"write_btn_{panel_key}_{slot}_{pid}",
                     width="stretch", type="tertiary", icon=":material/edit:"):
            st.session_state[f"review_panel_{panel_key}"] = pid
            st.session_state[f"review_mode_{panel_key}"] = "write"
            st.session_state[f"review_shown_{panel_key}_{pid}"] = 5


def _render_write_form(panel_key, pid):
    """Biểu mẫu viết đánh giá: sao + nội dung + tên hiển thị tùy chọn.

    Gửi xong lưu SQLite bền, hiện ngay đầu danh sách cho mọi phiên và cập nhật
    luôn vào so sánh/hỏi đáp. Chống spam ở tầng kho (msa.user_reviews)."""
    from msa.user_reviews import ReviewRejected
    st.markdown(f"**Viết đánh giá: {titles[pid]}** ({pid})")
    st.caption("Đánh giá của bạn hiện ngay cho mọi người cùng xem với nhãn "
               "\"đánh giá do người dùng hệ thống viết\", và được tính luôn vào "
               "điểm so sánh/hỏi đáp của sản phẩm này.")
    with st.form(key=f"write_form_{panel_key}_{pid}"):
        author = st.text_input("Tên hiển thị (tùy chọn)", max_chars=40,
                               key=f"write_author_{panel_key}_{pid}",
                               placeholder="vd: Trung, thành viên nhóm 2…")
        rating = st.radio("Số sao", [5, 4, 3, 2, 1], horizontal=True,
                          format_func=lambda v: "★" * v + f" ({v}/5)",
                          key=f"write_rating_{panel_key}_{pid}")
        text = st.text_area("Cảm nhận của bạn về sản phẩm", max_chars=1000,
                            key=f"write_text_{panel_key}_{pid}",
                            placeholder="vd: Giày đi bộ êm chân, chất lượng tốt, "
                                        "dùng mấy tuần vẫn bền, đúng mô tả…")
        submitted = st.form_submit_button("Gửi đánh giá", width="stretch")
    if submitted:
        try:
            user_store.add_review(pid, rating, text, author=author,
                                  session_key=st.session_state["review_session_key"])
        except ReviewRejected as e:
            st.error(str(e))
        else:
            st.session_state[f"review_mode_{panel_key}"] = "view"
            st.session_state[f"review_shown_{panel_key}_{pid}"] = 5
            st.session_state[f"review_flash_{panel_key}"] = (
                "Đã gửi đánh giá — hiện ngay ở đầu danh sách dưới đây cho mọi "
                "người cùng xem, và đã tính vào so sánh/hỏi đáp của sản phẩm.")
            st.rerun()


def _render_review_panel(panel_key):
    """Danh sách đánh giá của sản phẩm đang mở (hiện dần 5/lần) + viết đánh giá,
    ngay trong chat; trạng thái trong session_state nên lịch sử không mất."""
    pid = st.session_state.get(f"review_panel_{panel_key}")
    if not pid or pid not in titles:
        return
    from msa.review_view import paginate_reviews
    mode = st.session_state.get(f"review_mode_{panel_key}", "view")
    flash = st.session_state.pop(f"review_flash_{panel_key}", None)
    if flash:
        st.success(flash)
    if mode == "write":
        _render_write_form(panel_key, pid)
    shown_key = f"review_shown_{panel_key}_{pid}"
    page = paginate_reviews(all_reviews(pid),
                            shown=st.session_state.get(shown_key, 5),
                            product_id=pid, title=titles.get(pid))
    summ = page["summary"]
    st.markdown(f"**Đánh giá: {titles[pid]}** ({pid})")
    if summ["reference_only"]:
        st.caption("Sản phẩm này chưa có đánh giá riêng. Dưới đây là đánh giá tham chiếu "
                   "cùng loại từ nguồn công khai"
                   + (f" ({'; '.join(summ['sources'])})" if summ["sources"] else "")
                   + ", không phải đánh giá của chính sản phẩm. "
                   "Bạn viết đánh giá đầu tiên cho sản phẩm này nhé.")
    elif summ.get("n_user"):
        st.caption(f"Gồm {summ['n_user']} đánh giá do người dùng hệ thống viết cho "
                   "chính sản phẩm này"
                   + (f", {summ['n_own']} đánh giá thật nguồn công khai" if summ["n_own"] else "")
                   + (f" và {summ['n_reference']} đánh giá tham chiếu cùng loại "
                      "(không phải của chính sản phẩm)" if summ["n_reference"] else "")
                   + ".")
    if summ["total"] == 0:
        st.caption("Chưa có đánh giá nào cho sản phẩm này.")
    _dist = " · ".join(f"{s}★: {n}" for s, n in summ["distribution"].items() if n)
    if summ["total"]:
        st.caption(f"{summ['total']} đánh giá"
                   + (f" · trung bình {summ['mean_rating']}/5 sao" if summ["mean_rating"] else "")
                   + (f" · {_dist}" if _dist else "")
                   + f" · đang hiện {page['shown']}/{page['total']}")
    for rec in page["items"]:
        _render_review_record(rec)
    _c1, _c2, _c3 = st.columns(3)
    if page["remaining"]:
        if _c1.button(f"Xem thêm đánh giá (còn {page['remaining']})",
                      key=f"review_more_{panel_key}_{pid}", width="stretch"):
            st.session_state[shown_key] = page["shown"] + 5
            st.rerun()
    if mode != "write":
        if _c2.button("Viết đánh giá cho sản phẩm này",
                      key=f"write_open_{panel_key}_{pid}", width="stretch"):
            st.session_state[f"review_mode_{panel_key}"] = "write"
            st.rerun()
    if _c3.button("Đóng phần đánh giá", key=f"review_close_{panel_key}_{pid}",
                  width="stretch"):
        st.session_state.pop(f"review_panel_{panel_key}", None)
        st.rerun()


def _render_evidence(products, key_prefix):
    """Bằng chứng so sánh: bấm từng tiêu chí xem các đánh giá đứng sau điểm đó."""
    for _pi, p in enumerate(products):
        st.markdown(f"**Bằng chứng đánh giá: {p['title']}**")
        if p.get("insufficient"):
            st.write(p.get("note") or "Chưa có đánh giá — chưa đủ căn cứ.")
            continue
        if p.get("note"):
            st.caption(p["note"])
        for asp_key, asp in p["aspects"].items():
            ev = asp.get("evidence") or []
            if not ev:
                st.caption(f"{asp['label']}: chưa có đánh giá nhắc tới tiêu chí này.")
                continue
            shown_key = f"ev_shown_{key_prefix}_{_pi}_{p['product_id']}_{asp_key}"
            shown = st.session_state.get(shown_key, 5)
            with st.expander(f"{asp['label']}: {asp['score']} điểm "
                             f"({asp['n_mentions']} lần nhắc) — bấm xem bằng chứng",
                             key=f"ev_exp_{key_prefix}_{_pi}_{p['product_id']}_{asp_key}"):
                for rec in ev[:shown]:
                    _render_review_record(_review_record(rec, pid=p["product_id"]))
                if shown < len(ev):
                    if st.button(f"Xem thêm bằng chứng (còn {len(ev) - shown})",
                                 key=f"ev_more_{key_prefix}_{_pi}_{p['product_id']}_{asp_key}"):
                        st.session_state[shown_key] = shown + 5
                        st.rerun()
                if asp["n_mentions"] > len(ev):
                    st.caption(f"Đang hiện {min(shown, len(ev))}/{len(ev)} bằng chứng tiêu biểu "
                               f"trong {asp['n_mentions']} lần nhắc; bấm nút xem đánh giá "
                               "trên thẻ sản phẩm để xem toàn bộ.")


def render_cards(items, score_label="Điểm", key_prefix="cards"):
    """Lưới thẻ sản phẩm 3 cột (hẹp kiểu điện thoại vẫn đọc được), mỗi thẻ có
    nút xem đánh giá mở danh sách ngay dưới lưới."""
    for start in range(0, len(items), 3):
        cols = st.columns(3)
        for slot, (col, item) in enumerate(zip(cols, items[start:start + 3]), start):
            lines = []
            if item.get("score") is not None:
                lines.append(f"{score_label}: {float(item['score']):.2f}".replace(".", ","))
            if item.get("colors"):
                lines.append("Màu: " + ", ".join(item["colors"]))
            pid_ = item["product_id"]
            if not (own_count.get(pid_, 0) or user_count.get(pid_, 0) or ref_count.get(pid_, 0)):
                lines.append("Chưa có đánh giá")
            card = col.container(border=True, key=f"pcard_{key_prefix}_{slot}")
            product_card(card, item["product_id"], item.get("title"), lines,
                         key_scope=f"{key_prefix}_{slot}")
            _review_button(card, item["product_id"], key_prefix, slot)
    _render_review_panel(key_prefix)


@st.cache_resource
def load_text_searcher(_catalog):
    from msa.api.text_search import TextSearcher
    return TextSearcher(_catalog)


@st.cache_resource
def load_visual_searcher():
    """DINOv2-S + FAISS nạp lười trong cùng tiến trình Streamlit (không cần API riêng).
    Lần đầu nạp model chậm; các lần sau dùng lại bản đã cache."""
    from msa.paths import visual_index_dir
    from msa.search.visual import VisualSearcher
    return VisualSearcher.load(visual_index_dir())


def _prewarm():
    """Nạp trước ở luồng nền sau khi trang đã hiện: tìm chữ, hỏi đáp, tìm ảnh.
    Người dùng đọc trang vài giây là các chức năng đã sẵn sàng, không chờ lúc bấm."""
    if os.environ.get("MSA_PREWARM", "1") != "1":
        return
    import threading

    def _run(fn):
        try:
            fn()
        except Exception:  # noqa: BLE001 - prewarm lỗi không được làm sập trang
            pass

    if not st.session_state.get("_prewarm_started"):
        st.session_state["_prewarm_started"] = True
        # Song song từng tài nguyên: bấm chức năng nào chỉ chờ đúng tài nguyên đó,
        # không xếp hàng sau các chức năng khác.
        # Trên cloud (MSA_CLOUD=1) không prewarm tìm ảnh để giữ RAM dưới trần;
        # model chỉ nạp khi khách bấm tìm ảnh lần đầu.
        _jobs = [("text", lambda: load_text_searcher(catalog)),
                 ("qa", lambda: load_qa(catalog))]
        if os.environ.get("MSA_CLOUD") != "1" and os.environ.get("MSA_PREWARM_VISUAL", "1") == "1":
            _jobs.append(("visual", lambda: load_visual_searcher() if _idx_cfg.exists() else None))
        for name, fn in _jobs:
            threading.Thread(target=_run, args=(fn,), daemon=True,
                             name=f"msa-prewarm-{name}").start()


_prewarm()


# ======================================================================
# Giao diện chatbot một ô chat (v6, mặc định). Core định tuyến theo ngữ cảnh:
# ảnh -> tìm ảnh; mô tả -> tìm chữ; hỏi chất lượng -> hỏi đáp grounded;
# so sánh/tốt nhất -> so sánh đánh giá; ngoài phạm vi -> từ chối lịch sự.
# Giao diện 4 tab cũ giữ nguyên bên dưới, mở bằng tham số ?ui=tabs để đối chiếu.
# ======================================================================
if st.query_params.get("ui") != "tabs":
    from msa.chatbot import SUGGESTIONS, ChatTools, Chatbot

    @st.cache_resource
    def _cat_idx(_catalog):
        return _catalog.set_index("product_id", drop=False)

    @st.cache_resource
    def _catalog_info(_catalog):
        """Thông tin ứng viên cho xếp hạng lại tìm ảnh (v12), tính một lần."""
        return {r["product_id"]: {
                    "title": r.get("title"),
                    "article_type": (r.get("specs") or {}).get("articleType")
                    if isinstance(r.get("specs"), dict) else None,
                    "colors": list(r.get("colors") or [])}
                for r in _catalog.to_dict("records")}

    def _chat_product(pid):
        idx = _cat_idx(catalog)
        if pid not in idx.index:
            return None
        r = idx.loc[pid]
        return {"product_id": pid, "title": r.title, "reviews": all_reviews(pid)}

    def _chat_search(query):
        from msa.api.text_search import parse_filters_vi
        from msa.perf_cache import norm_key
        return _shared_cache().get_or_compute(
            norm_key("search", query),
            lambda: load_text_searcher(catalog).search_with_notes(
                query, k=9, filters=parse_filters_vi(query)))

    def _chat_visual(img_bytes, text=""):
        if not _idx_cfg.exists():
            return {"items": [], "no_match": True,
                    "answer": "Tìm bằng ảnh cần index DINOv2-S/FAISS (chưa có trên máy này). "
                              "Hệ thống không giả kết quả khi chưa có index."}
        import hashlib

        from msa.perf_cache import norm_key
        from msa.textnorm import normalize as _vn
        # Cùng ảnh + cùng mô tả kèm theo: dùng chung kết quả giữa các phiên.
        key = norm_key("visual", hashlib.sha256(img_bytes).hexdigest(),
                       _vn(text or ""))
        return _shared_cache().get_or_compute(
            key, lambda: _visual_uncached(img_bytes, text))

    def _visual_uncached(img_bytes, text=""):
        from io import BytesIO

        from PIL import Image

        from msa.visual_rerank import rerank_visual
        img = Image.open(BytesIO(img_bytes)).convert("RGB")
        # Giới hạn 2 lượt suy luận ảnh cùng lúc; chờ quá 25 giây thì báo
        # đông rõ ràng thay vì treo trang và làm chậm chức năng khác.
        if not _visual_gate().acquire(timeout=25):
            return {"items": [], "no_match": True,
                    "answer": "Hệ thống đang đông người tìm bằng ảnh. Bạn chờ "
                              "khoảng nửa phút rồi gửi lại ảnh nhé, hoặc mô tả "
                              "bằng chữ mình tìm ngay."}
        try:
            # Lấy pool 60 ứng viên rồi xếp hạng lại theo thuộc tính (v12):
            # DINOv2 toàn cục giống dáng/nền/màu hơn độ dài tay/loại áo
            # (ca áo henley dài tay trả polo ngắn tay).
            res = load_visual_searcher().query(img, k=60, use_gate=False)
        finally:
            _visual_gate().release()
        if res["no_match"]:
            return {"items": [], "no_match": True, "answer": res.get("answer", "")}
        items, notes = rerank_visual(
            res["items"], _catalog_info(catalog),
            query_text=text or "", query_image=img, k=9)
        items = [{**h, "score": round(float(h["score"]), 4)} for h in items]
        return {"items": items, "no_match": False,
                "answer": res.get("answer", ""), "notes": notes}

    def _chat_qa(question, pid):
        from msa.perf_cache import norm_key
        # Khóa kèm version kho đánh giá: có đánh giá mới là tính lại.
        return _shared_cache().get_or_compute(
            norm_key("qa", pid, question, user_store.version()),
            lambda: _qa_uncached(question, pid))

    def _qa_uncached(question, pid):
        if own_count.get(pid, 0) == 0:
            # Chưa có đánh giá thật nguồn công khai trong ChromaDB: trả lời trực
            # tiếp trên đánh giá người dùng vừa viết + tham chiếu (cập nhật ngay).
            from msa.reference_reviews import answer_from_reviews
            return answer_from_reviews(question, _chat_product(pid))
        qa, qa_note = load_qa(catalog)
        if qa is None:
            return {"answer": qa_note, "citations": []}
        out = qa.answer(question, pid)
        if out.get("source") in ("gemini", "cache"):
            # Prompt đánh số [C1]; danh sách nguồn bên dưới đánh số [1].
            out["answer"] = _re.sub(r"\[[^\[\]]*\]", lambda m: _re.sub(r"\bC(\d+)", r"\1", m.group(0)),
                                    out["answer"])
        return out

    def _chat_converse(text):
        """Trò chuyện chung qua Gemini, dùng prompt + hậu kiểm giá/size/tồn kho của Chiến."""
        from msa.rag.fallback import GeminiFallback
        r = GeminiFallback(load_gateway()).respond(text)
        return None if r.get("error") else {"answer": r["answer"], "source": r["source"]}

    def _user_counts():
        return _shared_cache().get_or_compute(
            ("user_counts", user_store.version()),
            lambda: user_store.counts_by_product())

    def _chat_compare(products, needs=None):
        from msa.perf_cache import norm_key
        from msa.review_compare import compare_reviews
        ids = tuple(p["product_id"] for p in products)
        return _shared_cache().get_or_compute(
            norm_key("compare", ids, needs or "", user_store.version()),
            lambda: compare_reviews(products, needs=needs))

    @st.cache_resource
    def _catalog_info_cached(_catalog):
        """Danh mục thật kèm số lượng cho ý định info (v14): đếm theo nhóm
        hàng của catalog đang chạy, không bịa số."""
        _labels = {"clothing": "quần áo", "footwear": "giày dép",
                   "headwear": "mũ nón", "accessory": "phụ kiện thời trang "
                   "(túi, balo, kính râm, thắt lưng, nhẫn…)"}
        _counts = _catalog.product_type.value_counts()
        return {"total": int(len(_catalog)),
                "categories": [(_labels.get(k, k), int(v))
                               for k, v in _counts.items()]}

    @st.cache_resource
    def _chatbot():
        return Chatbot(ChatTools(
            search_text=_chat_search, visual=_chat_visual, qa=_chat_qa,
            product=_chat_product, compare=_chat_compare,
            has_reviews=lambda pid: bool(own_count.get(pid, 0) or _user_counts().get(pid, 0)),
            relevance=lambda q: _shared_cache().get_or_compute(
                ("relevance", " ".join(q.lower().split())),
                lambda: load_text_searcher(catalog).relevance(q)),
            catalog_info=lambda: _catalog_info_cached(catalog),
            converse=None if load_gateway().mock else _chat_converse))

    def _render_compare(result, msg_idx):
        _panel = f"chat{msg_idx}cmp"
        _cols = st.columns(len(result["products"]))
        for _slot, (_col, _p) in enumerate(zip(_cols, result["products"])):
            _card = _col.container(border=True, key=f"pcard_{_panel}_{_slot}")
            product_card(_card, _p["product_id"], _p["title"], lines=[
                " · ".join(x for x in [
                    f"{_p['n_public_reviews']} đánh giá thật" if _p.get("n_public_reviews") else "",
                    f"{_p['n_user_reviews']} đánh giá người dùng viết" if _p.get("n_user_reviews") else "",
                    f"{_p.get('n_reference_reviews', 0)} đánh giá tham chiếu cùng loại"
                    if _p.get("n_reference_reviews") and not _p.get("n_public_reviews") else "",
                ] if x) or "Chưa có đánh giá",
                f"Điểm tổng: {_p['adjusted_score']}" if _p["adjusted_score"] is not None
                else "Chưa đủ căn cứ chấm điểm",
                f"Điểm phù hợp: {_p['fit_score']}" if _p.get("fit_score") is not None else None,
                f"Tin cậy: {_p['confidence']}",
            ], key_scope=f"chat{msg_idx}cmp_{_slot}")
            _review_button(_card, _p["product_id"], _panel, _slot)
        _render_review_panel(_panel)
        rows = []
        for p in result["products"]:
            row = {"Sản phẩm": f"{p['title']} ({p['product_id']})",
                   "Số đánh giá": p["n_reviews"],
                   "Tích cực %": None if p["positive_ratio"] is None else int(p["positive_ratio"] * 100),
                   "Tin cậy": p["confidence"], "Điểm tổng": p["adjusted_score"],
                   "Điểm phù hợp": p["fit_score"]}
            for asp in p["aspects"].values():
                row[asp["label"]] = (f"{asp['score']} ({asp['n_mentions']} nhắc)"
                                     if asp["score"] is not None else None)
            rows.append(row)
        st.dataframe(rows, width="stretch")
        st.caption("Điểm tiêu chí kèm số lần đánh giá nhắc tới tiêu chí đó. Ô trống = chưa đủ căn cứ.")
        _render_evidence(result["products"], f"chat{msg_idx}")

    def _render_resp(resp, msg_idx):
        st.write(resp["answer"])
        if resp.get("source") in ("gemini", "cache"):
            st.caption("Gemini soạn từ các đánh giá trích dẫn bên dưới." if resp["route"] == "qa"
                       else "Trả lời bởi Gemini, thông tin tham khảo chung.")
        for _note in resp.get("notes") or []:
            st.caption(_note)
        if resp.get("compare"):
            _render_compare(resp["compare"], msg_idx)
        elif resp.get("items"):
            render_cards(resp["items"],
                         score_label="Điểm giống" if resp["route"] == "visual" else "Điểm liên quan",
                         key_prefix=f"chat{msg_idx}")
        _render_citations(resp.get("citations") or [], key_scope=f"chat{msg_idx}")
        options = resp.get("options") or []
        if options:
            _cols = st.columns(len(options))
            for _j, (_col, _opt) in enumerate(zip(_cols, options)):
                if _col.button(_opt["label"], key=f"opt_{msg_idx}_{_j}"):
                    st.session_state["_pending_prompt"] = _opt["value"]
                    st.rerun()

    @st.cache_resource
    def _rail(_catalog):
        return ui_theme.rail_data(_catalog, image_by_id)

    def _render_welcome():
        """Màn hình mở đầu: giá treo 4 nhóm hàng (ảnh + số lượng thật) và câu gợi ý."""
        st.html(ui_theme.HERO)
        with st.container(key="rail"):
            for _col, _t in zip(st.columns(4), _rail(catalog)):
                with _col.container(key=f"tag_{_t['key']}"):
                    _n = f"{_t['count']:,}".replace(",", ".")
                    st.html(_t["html"] + f'<div class="msa-count">{_n} sản phẩm</div>')
                    if st.button(_t["name"], key=f"rail_{_t['key']}", width="stretch"):
                        st.session_state["_pending_prompt"] = _t["query"]
                        st.rerun()
        st.markdown("**Hoặc thử một câu**")
        _pairs = list(enumerate(SUGGESTIONS))
        for _row in (_pairs[:2], _pairs[2:]):
            for _col, (_j, _opt) in zip(st.columns(2), _row):
                if _col.button(_opt["label"], key=f"suggest_{_j}", width="stretch"):
                    st.session_state["_pending_prompt"] = _opt["value"]
                    st.rerun()

    if "chat_history" not in st.session_state:
        st.session_state["chat_history"] = []
        st.session_state["chat_session"] = {}
    for _i, _msg in enumerate(st.session_state["chat_history"]):
        with st.container(key=f"{'umsg' if _msg['role'] == 'user' else 'amsg'}_{_i}"), \
                st.chat_message(_msg["role"], avatar=None if _msg["role"] == "user"
                                else ":material/checkroom:"):
            if _msg.get("image"):
                st.image(_msg["image"], width=220)
            elif _msg.get("image_thumb_b64"):
                # Ảnh thu nhỏ lưu trong lịch sử bền (không lưu ảnh gốc, v14).
                import base64 as _b64
                st.image(_b64.b64decode(_msg["image_thumb_b64"]), width=220)
            if _msg["role"] == "user":
                st.write(_msg["text"])
            else:
                _render_resp(_msg["resp"], _i)
    # Giữ chỗ để xóa ngay khi khách nhắn câu đầu, không để lại phía trên câu trả lời.
    _welcome = st.empty()
    if not st.session_state["chat_history"] and "_pending_prompt" not in st.session_state:
        with _welcome.container():
            _render_welcome()
            st.html(ui_theme.scroll_script(None), unsafe_allow_javascript=True)
    _scroll_to = st.session_state.pop("_scroll_to", None)
    if _scroll_to:
        st.html(ui_theme.scroll_script(_scroll_to), unsafe_allow_javascript=True)

    _prompt = st.chat_input("Mô tả món đồ, hoặc bấm + để gửi ảnh",
                            accept_file=True, file_type=["jpg", "jpeg", "png", "webp"])
    _text, _img = "", None
    if _prompt is not None:
        _text = (_prompt.text or "").strip()
        if _prompt.files:
            _img = _prompt.files[0].getvalue()
    _pending = st.session_state.pop("_pending_prompt", None)
    if _pending == "__sample_image__":
        _sample = Path(__file__).resolve().parent / "04_Khoa" / "eval" / "queries" / "vq_cat_foot_000.jpg"
        if _sample.exists():
            _text, _img = "Tìm sản phẩm giống ảnh này", _sample.read_bytes()
    elif _pending:
        _text = _pending
    if _text or _img:
        _welcome.empty()
        _n_msg = len(st.session_state["chat_history"])
        st.session_state["chat_history"].append(
            {"role": "user", "text": _text or "(gửi ảnh)", "image": _img})
        with st.container(key=f"umsg_{_n_msg}"), st.chat_message("user"):
            if _img:
                st.image(_img, width=220)
            st.write(_text or "(gửi ảnh)")
        with st.container(key=f"amsg_{_n_msg + 1}"), \
                st.chat_message("assistant", avatar=":material/checkroom:"):
            _spin = ("Đang tìm sản phẩm giống ảnh (lần đầu máy nạp model, hơi lâu)…"
                     if _img else "Đang xử lý…")
            with st.spinner(_spin):
                try:
                    _resp = _chatbot().handle(_text, _img, st.session_state["chat_session"])
                except Exception as e:  # noqa: BLE001
                    _resp = {"route": "error", "answer": f"Có lỗi khi xử lý: {e}",
                             "items": [], "citations": [], "compare": None,
                             "options": [], "notes": []}
            _render_resp(_resp, len(st.session_state["chat_history"]))
        st.session_state["chat_history"].append({"role": "assistant", "resp": _resp})
        # Lưu bền lượt hỏi–đáp + ngữ cảnh (v14): tải lại trang, tunnel rớt hay
        # máy chủ khởi động lại vẫn mở lại đúng cuộc trò chuyện từ thanh bên.
        try:
            _owner = st.session_state.get("chat_owner_id")
            _cid = st.session_state.get("chat_conversation_id")
            if _owner and not _cid:
                _cid = _history_store().create_conversation(
                    _owner, title=_text or "Tìm bằng ảnh")
                st.session_state["chat_conversation_id"] = _cid
                st.query_params["chat"] = _cid
            if _owner and _cid:
                _thumb_b64 = None
                if _img:
                    import base64 as _b64
                    from io import BytesIO as _BytesIO

                    from PIL import Image as _Image
                    _im = _Image.open(_BytesIO(_img)).convert("RGB")
                    _im.thumbnail((240, 240))
                    _buf = _BytesIO()
                    _im.save(_buf, format="JPEG", quality=70)
                    _thumb_b64 = _b64.b64encode(_buf.getvalue()).decode()
                _history_store().append_turn(
                    _owner, _cid, _text or "(gửi ảnh)", _resp,
                    context=st.session_state["chat_session"],
                    image_thumb_b64=_thumb_b64)
        except Exception:  # noqa: BLE001 - lưu lịch sử lỗi không được sập chat
            pass
        # Vẽ lại để thanh bên hiện cuộc trò chuyện vừa lưu và cuộn về đầu câu trả lời.
        st.session_state["_scroll_to"] = f"umsg_{_n_msg}"
        st.rerun()
    st.stop()


tab_image, tab_text, tab_qa, tab_compare = st.tabs(
    ["Tìm bằng ảnh", "Tìm bằng chữ", "Hỏi đáp có căn cứ", "So sánh đánh giá"])
with tab_image:
    st.caption("Tải ảnh sản phẩm lên, hoặc bấm nút ảnh mẫu để thử ngay không cần chuẩn bị ảnh.")
    uploaded = st.file_uploader("Tải ảnh sản phẩm", type=["jpg", "jpeg", "png", "webp"],
                                key="tab_image_upload")
    api_url = os.environ.get("MSA_API_URL")
    sample = Path(__file__).resolve().parent / "04_Khoa" / "eval" / "queries" / "vq_cat_foot_000.jpg"
    use_sample = st.button("Dùng ảnh mẫu (giày)", key="image_sample") and sample.exists()
    img_bytes = img_name = None
    if uploaded is not None:
        img_bytes, img_name = uploaded.getvalue(), uploaded.name
    elif use_sample:
        img_bytes, img_name = sample.read_bytes(), sample.name
    if img_bytes:
        st.image(img_bytes, width=240)
        if not _idx_cfg.exists():
            st.warning("Tìm bằng ảnh cần index DINOv2-S/FAISS (chưa có trên máy này). "
                       "Hệ thống không giả kết quả khi chưa có index.")
        elif not api_url:
            # Một tiến trình duy nhất: tìm ngay tại đây, model nạp lười lần đầu.
            try:
                with st.spinner("Đang tìm sản phẩm giống nhất (lần đầu máy nạp model, hơi lâu)..."):
                    from io import BytesIO

                    from PIL import Image
                    searcher = load_visual_searcher()
                    # Áp ngưỡng tau_v + chặn ảnh trắng/nhiễu; không bật cổng phân loại
                    # nhóm hàng (đo được làm giảm top-1).
                    res = searcher.query(Image.open(BytesIO(img_bytes)).convert("RGB"),
                                         k=10, use_gate=False)
                if res["no_match"]:
                    st.warning(res["answer"])
                else:
                    items = [{**h, "score": round(float(h["score"]), 4)} for h in res["items"]]
                    st.success(f"Tìm thấy {len(items)} sản phẩm tương tự nhất.")
                    render_cards(items, score_label="Điểm giống", key_prefix="tab_image")
                    if items:
                        st.session_state["last_image_results"] = [i["product_id"] for i in items]
            except Exception as e:  # noqa: BLE001
                st.error(f"Không tìm được bằng ảnh: {e}")
        else:
            import requests
            try:
                with st.spinner("Đang tìm sản phẩm giống nhất..."):
                    r = requests.post(f"{api_url}/search/image",
                                      files={"file": (img_name, img_bytes)},
                                      data={"k": 10}, timeout=60)
                body = r.json()
                st.success(body.get("answer", ""))
                render_cards(body.get("items", []), score_label="Điểm giống", key_prefix="tab_image_api")
                if body.get("items"):
                    st.session_state["last_image_results"] = [i["product_id"] for i in body["items"]]
            except Exception as e:  # noqa: BLE001
                st.error(f"Không gọi được API tìm ảnh: {e}")

with tab_text:
    query = st.text_input("Mô tả sản phẩm bằng tiếng Việt", value="giày sneaker đen đi bộ",
                          placeholder="giày sneaker đen đi bộ", key="tab_text_query")
    st.caption("Gõ không dấu cũng được (vd: ao thun trang nu). Catalog chưa có giá/size.")
    if st.button("Tìm", key="text_search") and query:
        from msa.api.text_search import parse_filters_vi
        with st.spinner("Đang tìm..."):
            items, notes = load_text_searcher(catalog).search_with_notes(
                query, k=10, filters=parse_filters_vi(query))
        for _note in notes:
            st.info(_note)
        if not items:
            st.info("Không có sản phẩm nào khớp.")
        else:
            render_cards(items, score_label="Điểm liên quan", key_prefix="tab_text")

with tab_qa:
    st.caption("Sản phẩm có đánh giá thật xếp trước. Sản phẩm ghi \"đánh giá tham chiếu cùng loại\" "
               "là đánh giá thật của sản phẩm cùng nhóm hàng từ nguồn công khai, không phải của chính sản phẩm.")
    _qa_filter = st.text_input("Tìm sản phẩm theo tên (không dấu cũng được)", key="qa_filter",
                               placeholder="vd: giay the thao")
    _qa_options = _filter_by_name(reviewed_ids, _qa_filter, keep=default_ids[:1])
    pid = st.selectbox("Sản phẩm (mặc định: giày có đánh giá thật)", _qa_options,
                       index=_qa_options.index(default_ids[0]) if default_ids and default_ids[0] in _qa_options else 0,
                       format_func=_label, key="qa_product")
    if pid:
        _c1, _c2 = st.columns([1, 3])
        product_card(_c1, pid, key_scope="tab_qa_card", lines=[
            " · ".join(x for x in [
                f"{own_count[pid]} đánh giá thật" if own_count.get(pid, 0) else "",
                f"{user_count[pid]} đánh giá người dùng viết" if user_count.get(pid, 0) else "",
                f"{ref_count[pid]} đánh giá tham chiếu cùng loại (nguồn công khai)"
                if ref_count.get(pid, 0) and not own_count.get(pid, 0) else "",
            ] if x) or "Chưa có đánh giá"])
        _review_button(_c1, pid, "tab_qa", 0)
        with _c2:
            _render_review_panel("tab_qa")
    question = st.text_input("Câu hỏi tiếng Việt", value="Sản phẩm này chất lượng thế nào, có đáng mua không?",
                             placeholder="Giày này đi bộ nhiều có êm không?", key="tab_qa_question")
    if st.button("Hỏi", key="qa_ask") and question:
        with st.spinner("Đang tìm đánh giá liên quan (lần đầu máy nạp kho đánh giá)..."):
            if own_count.get(pid, 0) == 0:
                from msa.reference_reviews import answer_from_reviews
                qa, qa_note = True, ""
                r = answer_from_reviews(question, {"product_id": pid,
                                                   "title": titles.get(pid),
                                                   "reviews": all_reviews(pid)})
            else:
                qa, qa_note = load_qa(catalog)
                r = qa.answer(question, pid) if qa is not None else None
        if qa is None:
            st.error(qa_note)
        else:
            st.write(r["answer"])
            _render_citations(r.get("citations") or [], key_scope="tab_qa")

with tab_compare:
    st.caption("Mặc định là 3 sản phẩm giày có đánh giá thật, khớp nhu cầu mẫu. "
               "Sản phẩm chưa có đánh giá sẽ không chấm điểm được.")
    _last = [p for p in st.session_state.get("last_image_results", []) if rev_count.get(p, 0)]
    default = _last[:3] if len(_last) >= 2 else default_ids
    _cmp_filter = st.text_input("Tìm sản phẩm theo tên (không dấu cũng được)", key="cmp_filter",
                                placeholder="vd: sandal, ao thun, mu luoi trai")
    options = _filter_by_name(reviewed_ids + [p for p in titles if not rev_count.get(p, 0)],
                              _cmp_filter, keep=default)
    chosen = st.multiselect("Chọn 2–5 sản phẩm", options, default=[d for d in default if d in options],
                            format_func=_label, max_selections=5, key="tab_compare_products")
    needs = st.text_input("Nhu cầu của bạn (tuỳ chọn)", value="đi bộ nhiều, êm chân, bền",
                          placeholder="đi bộ nhiều, êm chân, bền", key="tab_compare_needs")
    if st.button("So sánh đánh giá", key="compare_reviews"):
        if len(chosen) < 2:
            st.warning("Hãy chọn ít nhất 2 sản phẩm.")
        else:
            from msa.review_compare import compare_reviews
            idx = catalog.set_index("product_id", drop=False)
            products = [{"product_id": p, "title": idx.loc[p].title,
                         "reviews": all_reviews(p)} for p in chosen]
            result = compare_reviews(products, needs=needs or None)
            st.success(result["conclusion"])
            _cols = st.columns(len(result["products"]))
            for _slot, (_col, _p) in enumerate(zip(_cols, result["products"])):
                product_card(_col, _p["product_id"], _p["title"], lines=[
                    " · ".join(x for x in [
                        f"{_p['n_public_reviews']} đánh giá thật" if _p.get("n_public_reviews") else "",
                        f"{_p['n_user_reviews']} đánh giá người dùng viết" if _p.get("n_user_reviews") else "",
                        f"{_p.get('n_reference_reviews', 0)} đánh giá tham chiếu cùng loại"
                        if _p.get("n_reference_reviews") and not _p.get("n_public_reviews") else "",
                    ] if x) or "Chưa có đánh giá",
                    f"Điểm tổng: {_p['adjusted_score']}" if _p["adjusted_score"] is not None
                    else "Chưa đủ căn cứ chấm điểm",
                    f"Điểm phù hợp: {_p['fit_score']}" if _p.get("fit_score") is not None else None,
                ], key_scope=f"tab_compare_{_slot}")
                _review_button(_col, _p["product_id"], "tab_compare", _slot)
            _render_review_panel("tab_compare")
            rows = []
            for p in result["products"]:
                row = {"Sản phẩm": f"{p['title']} ({p['product_id']})",
                       "Số đánh giá": p["n_reviews"],
                       "Tích cực %": None if p["positive_ratio"] is None else int(p["positive_ratio"] * 100),
                       "Tin cậy": p["confidence"], "Điểm tổng": p["adjusted_score"],
                       "Điểm phù hợp": p["fit_score"]}
                for asp in p["aspects"].values():
                    row[asp["label"]] = (f"{asp['score']} ({asp['n_mentions']} nhắc)"
                                         if asp["score"] is not None else None)
                rows.append(row)
            st.dataframe(rows, width="stretch")
            st.caption("Điểm tiêu chí kèm số lần đánh giá nhắc tới tiêu chí đó. Ô trống = chưa có "
                       "đánh giá nhắc tới (chưa đủ căn cứ, hệ thống không bịa điểm).")
            _render_evidence(result["products"], "tab_compare")
