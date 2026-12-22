import { useEffect, useState } from "react";
import { Minus, Plus, ShoppingBag, ShoppingCart, Trash2, X } from "lucide-react";
import Drawer from "./Drawer.jsx";
import ProductArt from "./ProductArt.jsx";
import { vnd } from "./data.js";

function Thumb({ it }) {
  if (it.art) return <ProductArt kind={it.art} tint={it.tint} className="h-20 w-20 shrink-0 rounded-xl" />;
  return (
    <div className="flex h-20 w-20 shrink-0 items-center justify-center overflow-hidden rounded-xl bg-white ring-1 ring-slate-200">
      {it.image ? <img src={it.image} alt="" className="h-full w-full object-contain p-1" /> : <ShoppingBag size={24} className="text-slate-300" aria-hidden="true" />}
    </div>
  );
}

export default function CartDrawer({ open, onClose, cart, setQty, clear, onView }) {
  const [confirmClear, setConfirmClear] = useState(false);
  const [notice, setNotice] = useState(null);
  const items = Object.values(cart);
  const count = items.reduce((a, it) => a + it.qty, 0);
  const priced = items.filter((it) => it.price);
  const subtotal = priced.reduce((a, it) => a + it.price * it.qty, 0);
  const unpriced = items.length - priced.length;

  useEffect(() => {
    if (!open) {
      setConfirmClear(false);
      setNotice(null);
      return;
    }
    const onKey = (e) => e.key === "Escape" && !document.getElementById("product-modal") && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onClose]);

  return (
    <Drawer open={open} onClose={onClose} label="Giỏ hàng">
      <header className="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-3">
        <span className="flex h-10 w-10 items-center justify-center rounded-full bg-brand-50 text-brand-700"><ShoppingCart size={20} aria-hidden="true" /></span>
        <div className="leading-tight">
          <h2 className="font-bold text-slate-900">Giỏ hàng</h2>
          <p className="text-xs text-slate-500">{count ? `${count} sản phẩm` : "Chưa có sản phẩm"}</p>
        </div>
        <button onClick={onClose} aria-label="Đóng giỏ hàng" className="ml-auto flex h-10 w-10 items-center justify-center rounded-full text-slate-600 hover:bg-slate-100">
          <X size={20} aria-hidden="true" />
        </button>
      </header>

      {items.length === 0 ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 px-8 text-center">
          <span className="flex h-20 w-20 items-center justify-center rounded-full bg-brand-50 text-brand-700"><ShoppingBag size={36} aria-hidden="true" /></span>
          <p className="font-bold text-slate-900">Giỏ hàng đang trống</p>
          <p className="text-sm text-slate-500">Thêm sản phẩm bạn thích, hoặc nhờ trợ lý AI gợi ý giúp.</p>
          <button onClick={onClose} className="mt-2 h-11 rounded-full bg-brand-700 px-6 text-sm font-semibold text-white transition hover:bg-brand-800">Tiếp tục mua sắm</button>
        </div>
      ) : (
        <>
          <ul className="min-h-0 flex-1 space-y-3 overflow-y-auto overscroll-contain p-4">
            {items.map((it) => {
              const atMax = it.max != null && it.qty >= it.max;
              return (
                <li key={it.key} className="flex gap-3 rounded-2xl bg-white p-3 ring-1 ring-slate-200 transition hover:ring-brand-200">
                  <button onClick={() => onView(it)} aria-label={`Xem chi tiết ${it.name}`} className="shrink-0 rounded-xl transition hover:opacity-90">
                    <Thumb it={it} />
                  </button>
                  <div className="flex min-w-0 flex-1 flex-col">
                    <div className="flex items-start gap-2">
                      <p className="line-clamp-2 flex-1 text-sm font-semibold leading-snug text-slate-900">{it.name}</p>
                      <button onClick={() => setQty(it.key, 0)} aria-label={`Xóa ${it.name} khỏi giỏ`} className="-mr-1 -mt-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-400 transition hover:bg-red-50 hover:text-red-600">
                        <Trash2 size={16} aria-hidden="true" />
                      </button>
                    </div>
                    <p className="text-xs text-slate-500">{it.price ? `${vnd(it.price)} / sản phẩm` : "Chưa có giá trong dữ liệu"}</p>
                    <div className="mt-auto flex items-center justify-between gap-2 pt-2">
                      <div className="flex items-center rounded-full ring-1 ring-slate-200" role="group" aria-label={`Số lượng ${it.name}`}>
                        <button onClick={() => setQty(it.key, it.qty - 1)} aria-label="Giảm số lượng" className="flex h-9 w-9 items-center justify-center rounded-full text-slate-700 hover:bg-slate-100">
                          {it.qty === 1 ? <Trash2 size={14} aria-hidden="true" /> : <Minus size={14} aria-hidden="true" />}
                        </button>
                        <span className="w-8 text-center text-sm font-bold tabular-nums" aria-live="polite">{it.qty}</span>
                        <button onClick={() => setQty(it.key, it.qty + 1)} disabled={atMax} aria-label="Tăng số lượng" title={atMax ? `Chỉ còn ${it.max} sản phẩm` : undefined} className="flex h-9 w-9 items-center justify-center rounded-full text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-35">
                          <Plus size={14} aria-hidden="true" />
                        </button>
                      </div>
                      <span className="text-sm font-extrabold tabular-nums text-brand-800">{it.price ? vnd(it.price * it.qty) : "—"}</span>
                    </div>
                    {atMax && <p className="mt-1 text-[11px] font-medium text-amber-700">Đã đạt số lượng còn trong kho ({it.max}).</p>}
                  </div>
                </li>
              );
            })}
            <li className="flex justify-end">
              {confirmClear ? (
                <span className="flex items-center gap-2 text-xs">
                  <span className="text-slate-600">Xóa toàn bộ giỏ hàng?</span>
                  <button onClick={() => { clear(); setConfirmClear(false); }} className="h-8 rounded-full bg-red-600 px-3 font-semibold text-white hover:bg-red-700">Xóa</button>
                  <button onClick={() => setConfirmClear(false)} className="h-8 rounded-full px-3 font-semibold text-slate-600 ring-1 ring-slate-200 hover:bg-slate-50">Hủy</button>
                </span>
              ) : (
                <button onClick={() => setConfirmClear(true)} className="h-8 rounded-full px-3 text-xs font-semibold text-slate-500 hover:bg-slate-100 hover:text-red-600">Xóa tất cả</button>
              )}
            </li>
          </ul>

          <footer className="space-y-3 border-t border-slate-200 bg-white p-4">
            <dl className="space-y-1.5 text-sm">
              <div className="flex justify-between"><dt className="text-slate-600">Tạm tính</dt><dd className="font-semibold tabular-nums">{vnd(subtotal)}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Phí vận chuyển</dt><dd className="text-slate-500">Tính khi thanh toán</dd></div>
              <div className="flex items-baseline justify-between border-t border-dashed border-slate-200 pt-2">
                <dt className="font-bold text-slate-900">Tổng cộng</dt>
                <dd className="text-xl font-extrabold tabular-nums text-brand-800">{vnd(subtotal)}</dd>
              </div>
            </dl>
            {unpriced > 0 && <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-600">{unpriced} sản phẩm từ kho dữ liệu chưa có giá nên chưa được tính vào tổng.</p>}
            {notice && <p className="rounded-lg bg-gold-100 px-3 py-2 text-xs text-gold-700" role="status">{notice}</p>}
            <button
              onClick={() => setNotice("Bản trình diễn chưa hỗ trợ thanh toán. Giỏ hàng vẫn được lưu trên trình duyệt này.")}
              className="h-12 w-full rounded-xl bg-brand-700 text-sm font-bold text-white transition hover:bg-brand-800"
            >
              Thanh toán · {vnd(subtotal)}
            </button>
          </footer>
        </>
      )}
    </Drawer>
  );
}
