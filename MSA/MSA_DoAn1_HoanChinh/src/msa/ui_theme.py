# repo: src/msa/ui_theme.py
"""Kiểu dáng và khối HTML tĩnh cho app_streamlit.py (màu/phông gốc ở .streamlit/config.toml).

Khối tự tạo được nhắm bằng st.container(key=...) -> lớp CSS st-key-<key>.
"""
from __future__ import annotations

import base64
import html
from pathlib import Path

CSS = """
<style>
[data-testid="stMainBlockContainer"] { max-width: 1080px; padding-top: 4.5rem; }
[data-testid="stBottomBlockContainer"] { max-width: 1080px; padding-bottom: 1.5rem; }
[data-testid="stHeader"] { background: #fff; }
button:focus-visible { outline: 3px solid #F783AC !important; outline-offset: 2px; }

/* Thanh bên */
.msa-brand { font-family: Phudu, "Be Vietnam Pro", sans-serif; font-weight: 800; font-size: 2.1rem; line-height: 1; color: #fff; }
.msa-brand small { display: block; margin-top: .45rem; font: 400 .85rem/1.4 "Be Vietnam Pro", sans-serif; color: #C9D1F5; }
[class*="st-key-chat_open_"] button { justify-content: flex-start; text-align: left; }
[class*="st-key-chat_open_"] button > div { justify-content: flex-start; }

/* Màn hình mở đầu */
.msa-hero { scroll-margin-top: 4.5rem; }
.msa-hero h1 { font-family: Phudu, "Be Vietnam Pro", sans-serif; font-size: clamp(2.1rem, 5vw, 3.5rem); font-weight: 800; line-height: 1.08; padding: 0; margin: 0; color: #1F2C6B; text-wrap: balance; }
.msa-hero p { max-width: 62ch; margin: .8rem 0 0; font-size: 1.05rem; line-height: 1.6; color: #4A5588; }

/* Giá treo: thanh ngang, mỗi nhóm hàng là một thẻ có dây và lỗ xỏ */
.st-key-rail { margin-top: 1rem; border-top: 7px solid #1F2C6B; border-radius: 4px; }
[class*="st-key-tag_"] { position: relative; margin-top: 34px; padding: 30px 12px 12px; background: #EEF1FA; border-radius: 26px 26px 10px 10px; transform-origin: 50% -34px; transition: transform .25s ease; }
[class*="st-key-tag_"]::before { content: ""; position: absolute; top: -35px; left: 50%; width: 2px; height: 48px; background: #1F2C6B; }
[class*="st-key-tag_"]::after { content: ""; position: absolute; top: 9px; left: 50%; width: 12px; height: 12px; margin-left: -5px; border-radius: 50%; background: #fff; border: 2px solid #1F2C6B; }
[class*="st-key-tag_"]:hover { transform: rotate(-1.5deg); }
.msa-swatch { display: flex; justify-content: center; gap: 6px; padding: 10px 6px; background: #fff; border-radius: 8px; overflow: hidden; }
.msa-swatch img { width: 60px; height: 80px; object-fit: contain; }
.msa-count { margin-top: .5rem; text-align: center; font-size: .88rem; color: #4A5588; }

/* Câu gợi ý */
[class*="st-key-suggest_"] button { height: 100%; min-height: 3.2rem; }
[class*="st-key-suggest_"] button p { white-space: normal; text-align: left; }

/* Tin nhắn */
[class*="st-key-umsg_"] { scroll-margin-top: 4.5rem; }
[class*="st-key-umsg_"] [data-testid="stChatMessage"] { width: fit-content; max-width: 85%; margin-left: auto; padding: .7rem 1rem; background: #1F2C6B; border-radius: 16px 16px 4px 16px; }
[class*="st-key-umsg_"] [data-testid="stChatMessage"] p { color: #fff; }
[class*="st-key-umsg_"] [data-testid="stChatMessage"] > div:first-child { display: none; }
[class*="st-key-amsg_"] [data-testid="stChatMessage"] { background: transparent; padding: .25rem 0; }

/* Thẻ sản phẩm */
[class*="st-key-pcard_"] { height: 100%; gap: .5rem; background: #fff; }
.msa-pic { display: flex; align-items: center; justify-content: center; height: 176px; background: #EEF1FA; border-radius: 8px; overflow: hidden; }
.msa-pic img { max-width: 100%; height: 100%; object-fit: contain; mix-blend-mode: multiply; }
.msa-pic img.small { height: 120px; }
.msa-pic span { color: #4A5588; font-size: .9rem; }
.msa-name { min-height: 2.8em; font-weight: 600; line-height: 1.4; color: #1B2559; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.msa-facts { font-size: .84rem; line-height: 1.55; color: #4A5588; }

@media (max-width: 640px) {
  [class*="st-key-amsg_"] [data-testid="stChatMessage"] > div:first-child { display: none; }
  [data-testid="stMainBlockContainer"] { padding-left: 1rem; padding-right: 1rem; }
  .st-key-rail [data-testid="stHorizontalBlock"] { flex-wrap: nowrap; overflow-x: auto; }
  .st-key-rail [data-testid="stColumn"] { min-width: 230px; }
}
@media (prefers-reduced-motion: reduce) {
  [class*="st-key-tag_"] { transition: none; }
  [class*="st-key-tag_"]:hover { transform: none; }
}
</style>
"""

def scroll_script(target: str | None) -> str:
    """Cuộn tới câu hỏi vừa gửi (target = key của khung tin nhắn) hoặc về đầu trang (None).
    Trang có st.chat_input tự bám xuống cuối nên khách chỉ thấy đuôi kết quả."""
    sel = f".st-key-{target}" if target else ".msa-hero"
    return f"""<script>
(() => {{
  let left = 10;
  const stop = () => {{ left = 0; }};
  ["wheel", "touchstart", "keydown", "mousedown"].forEach(
    e => window.addEventListener(e, stop, {{once: true, passive: true}}));
  const tick = () => {{
    if (left-- <= 0) return;
    const all = document.querySelectorAll("{sel}");
    if (all.length) all[all.length - 1].scrollIntoView({{block: "start"}});
    setTimeout(tick, 200);
  }};
  tick();
}})();
</script>"""


BRAND = '<div class="msa-brand">MSA<small>Trợ lý mua sắm thời trang</small></div>'

HERO = """<div class="msa-hero"><h1>Bạn đang tìm món đồ nào?</h1>
<p>Mô tả bằng lời, gửi ảnh để tìm mẫu giống, hoặc hỏi người mua trước nói gì. Gõ không dấu cũng được.</p></div>"""

# (nhóm trong catalog, tên hiển thị, câu gửi khi bấm, kiểu sản phẩm lấy ảnh minh hoạ)
RAIL = [
    ("footwear", "Giày dép", "Tìm giày", ["Casual Shoes", "Heels", "Sandals"]),
    ("clothing", "Quần áo", "Tìm áo", ["Shirts", "Dresses", "Jeans"]),
    ("headwear", "Mũ nón", "Tìm mũ", ["Caps", "Hat", "Caps"]),
    ("accessory", "Phụ kiện", "Tìm túi xách", ["Handbags", "Sunglasses", "Backpacks"]),
]


def img_src(src: str) -> str:
    """URL giữ nguyên; file trên máy thành data URI để nhúng trong HTML."""
    if str(src).startswith("http"):
        return html.escape(str(src), quote=True)
    p = Path(src)
    mime = "image/png" if p.suffix.lower() == ".png" else "image/jpeg"
    return f"data:{mime};base64," + base64.b64encode(p.read_bytes()).decode()


def picture(src: str | None, title: str = "", small: bool = False) -> str:
    if not src:
        return '<div class="msa-pic"><span>Chưa có ảnh</span></div>'
    try:
        uri = img_src(src)
    except OSError:
        return picture(None)
    cls = ' class="small"' if small else ""
    return (f'<div class="msa-pic"><img{cls} src="{uri}" alt="{html.escape(title or "", quote=True)}" '
            'loading="lazy" referrerpolicy="no-referrer"></div>')


def facts(title: str, lines) -> str:
    body = "<br>".join(html.escape(str(x)) for x in lines if x)
    return f'<div class="msa-name" title="{html.escape(title, quote=True)}">{html.escape(title)}</div><div class="msa-facts">{body}</div>'


def rail_data(catalog, image_by_id) -> list[dict]:
    """Ảnh thật + số lượng thật cho 4 thẻ trên giá treo."""
    out = []
    for ptype, name, query, kinds in RAIL:
        rows = catalog[catalog.product_type == ptype]
        pool: dict[str, list] = {}
        for pid, specs in zip(rows.product_id, rows.specs):
            src = image_by_id.get(pid)
            if src and not str(src).startswith("http"):
                kind = specs.get("articleType") if isinstance(specs, dict) else None
                pool.setdefault(kind, []).append(src)
        pics = [pool[k].pop(0) for k in kinds if pool.get(k)]
        out.append({"key": ptype, "name": name, "query": query, "count": int(len(rows)),
                    "html": '<div class="msa-swatch">' + "".join(
                        f'<img src="{img_src(p)}" alt="">' for p in pics) + "</div>" if pics else ""})
    return out
