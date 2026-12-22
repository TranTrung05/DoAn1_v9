import { useEffect, useRef, useState } from "react";
import { Bot, Check, Loader2, PackageCheck, PackageX, ShieldCheck, ShoppingBag, ShoppingCart, Star, Truck, X, RotateCcw } from "lucide-react";
import ProductArt from "./ProductArt.jsx";
import { PRODUCTS, STORE_POLICY, stockLabel, vnd } from "./data.js";
import { mediaUrl, product as fetchProduct } from "./api.js";

const TONE = {
  green: "bg-emerald-50 text-emerald-800 ring-emerald-200",
  amber: "bg-amber-50 text-amber-800 ring-amber-200",
  red: "bg-red-50 text-red-800 ring-red-200",
  slate: "bg-slate-100 text-slate-700 ring-slate-200",
};

// Chuẩn hoá một SP thật từ API /products/{id} về dạng hiển thị.
function fromApi(d) {
  const s = d.specs || {};
  const img = mediaUrl(d.image_paths?.[0]) || s.image_urls?.[0] || null;
  const desc = d.description ||
    [s.articleType && `Loại: ${s.articleType}`, s.usage && `công dụng: ${s.usage}`, s.season && `mùa: ${s.season}`]
      .filter(Boolean).join(", ") || null;
  return {
    id: d.product_id, real: true, name: d.title, price: d.price, image: img, desc,
    rating: d.rating, reviews: d.rating_count, stock: null,
    sizes: d.sizes?.length ? d.sizes : null,
    specs: [
      ["Thương hiệu", d.brand], ["Danh mục", d.category], ["Giới tính", d.gender],
      ["Màu", (d.colors || []).join(", ")], ["Năm", s.year && Math.round(s.year)],
      ["Mã sản phẩm", d.product_id], ["Nguồn dữ liệu", d.source], ["Giấy phép", d.license],
    ].filter(([, v]) => v),
    reviewList: d.reviews || [],
  };
}

function fromSample(p) {
  return { ...p, id: `sample-${p.id}`, sampleId: p.id, real: false, image: null, reviewList: [] };
}

export function tagOf(item) {
  return item.real
    ? { id: item.id, name: item.name, image: item.image, real: true }
    : { id: item.id, sampleId: item.sampleId, name: item.name, art: item.art, tint: item.tint, real: false };
}

export default function ProductModal({ target, onClose, onAdd, cart, onAskAI }) {
  const [item, setItem] = useState(null);
  const [err, setErr] = useState(null);
  const closeRef = useRef(null);

  useEffect(() => {
    setItem(null);
    setErr(null);
    if (!target) return;
    if (target.sampleId) setItem(fromSample(PRODUCTS.find((p) => p.id === target.sampleId)));
    else fetchProduct(target.id).then((d) => setItem(fromApi(d))).catch((e) => setErr(e.message));
  }, [target]);

  const onCloseRef = useRef(onClose);
  onCloseRef.current = onClose;
  useEffect(() => {
    if (!target) return;
    closeRef.current?.focus();
    const onKey = (e) => e.key === "Escape" && onCloseRef.current();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [target]);

  if (!target) return null;
  const view = item || { name: target.name, image: target.image, art: target.art, tint: target.tint };
  const cartKey = target.sampleId ?? target.id;
  const inCart = !!cart[cartKey];
  const stock = item ? stockLabel(item.stock) : null;
  const soldOut = item && item.stock === 0;

  const own = (item?.reviewList || []).filter((rv) => !String(rv.kind || "").startsWith("reference"));
  const reviews = (own.length ? own : item?.reviewList || []).slice(0, 3);

  return (
    <div id="product-modal" className="fixed inset-0 z-[60] flex items-end justify-center sm:items-center sm:p-6">
      <button aria-label="Đóng chi tiết sản phẩm" tabIndex={-1} onClick={onClose} className="absolute inset-0 cursor-default bg-slate-900/50" />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="pm-title"
        className="animate-chat-in relative flex max-h-[92vh] w-full max-w-4xl flex-col overflow-hidden rounded-t-3xl bg-white shadow-2xl sm:rounded-3xl"
      >
        <button
          ref={closeRef}
          onClick={onClose}
          aria-label="Đóng"
          className="absolute right-3 top-3 z-10 flex h-10 w-10 items-center justify-center rounded-full bg-white/90 text-slate-700 shadow ring-1 ring-slate-200 hover:bg-white"
        >
          <X size={20} aria-hidden="true" />
        </button>

        <div className="grid min-h-0 flex-1 overflow-y-auto md:grid-cols-2">
          {/* Ảnh lớn */}
          <div style={{ background: view.tint || "#f8fafc" }}>
           <div className="md:sticky md:top-0">
            {view.art ? (
              <ProductArt kind={view.art} tint={view.tint} className="aspect-square w-full" />
            ) : (
              <div className="flex aspect-square w-full items-center justify-center bg-slate-50">
                {view.image ? (
                  <img src={view.image} alt={view.name} className="h-full w-full object-contain p-8" />
                ) : (
                  <ShoppingBag size={56} className="text-slate-300" aria-hidden="true" />
                )}
              </div>
            )}
           </div>
          </div>

          {/* Thông tin */}
          <div className="flex flex-col gap-5 p-5 sm:p-7">
            <div>
              {item?.category && <p className="text-xs font-semibold uppercase tracking-wide text-brand-700">{item.category}</p>}
              <h2 id="pm-title" className="mt-1 pr-10 text-2xl font-extrabold leading-tight text-slate-900">{view.name}</h2>
              {item?.rating && (
                <p className="mt-2 flex items-center gap-1.5 text-sm text-slate-600">
                  <Star size={16} className="fill-gold-400 text-gold-400" aria-hidden="true" />
                  <b className="text-slate-900">{item.rating}</b> · {item.reviews ?? 0} đánh giá
                </p>
              )}
            </div>

            {!item && !err && <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 size={16} className="animate-spin" aria-hidden="true" /> Đang tải thông tin sản phẩm…</p>}
            {err && <p className="rounded-xl bg-red-50 px-3 py-2 text-sm text-red-800" role="alert">Không tải được chi tiết: {err}</p>}

            {item && (
              <>
                <div className="flex flex-wrap items-center gap-3">
                  <span className="text-3xl font-extrabold text-brand-800">
                    {item.price ? vnd(item.price) : <span className="text-base font-semibold text-slate-500">Chưa có giá trong dữ liệu</span>}
                  </span>
                  {item.oldPrice && <span className="text-sm text-slate-500 line-through">{vnd(item.oldPrice)}</span>}
                  <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold ring-1 ${TONE[stock.tone]}`}>
                    {soldOut ? <PackageX size={14} aria-hidden="true" /> : <PackageCheck size={14} aria-hidden="true" />} {stock.text}
                  </span>
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900">Mô tả</h3>
                  <p className="mt-1 text-sm leading-relaxed text-slate-600">{item.desc || "Chưa có mô tả trong dữ liệu."}</p>
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900">Kích thước / size</h3>
                  {item.sizes ? (
                    <ul className="mt-2 flex flex-wrap gap-1.5">
                      {item.sizes.map((s) => <li key={s} className="rounded-lg px-2.5 py-1 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">{s}</li>)}
                    </ul>
                  ) : (
                    <p className="mt-1 text-sm text-slate-500">Chưa có dữ liệu size.</p>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-bold text-slate-900">Thông số kỹ thuật</h3>
                  <table className="mt-2 w-full overflow-hidden rounded-xl text-sm ring-1 ring-slate-200">
                    <tbody className="divide-y divide-slate-100">
                      {item.specs.map(([k, v]) => (
                        <tr key={k}>
                          <th scope="row" className="w-36 bg-slate-50 px-3 py-2 text-left text-xs font-medium text-slate-500">{k}</th>
                          <td className="break-words px-3 py-2 text-xs font-medium text-slate-800">{v}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {!item.real ? (
                  <ul className="grid gap-2 text-xs text-slate-600 sm:grid-cols-2">
                    <li className="flex gap-2 rounded-xl bg-slate-50 px-3 py-2"><ShieldCheck size={15} className="shrink-0 text-brand-700" aria-hidden="true" />{item.warranty}</li>
                    <li className="flex gap-2 rounded-xl bg-slate-50 px-3 py-2"><RotateCcw size={15} className="shrink-0 text-brand-700" aria-hidden="true" />{STORE_POLICY.returns}</li>
                    <li className="flex gap-2 rounded-xl bg-slate-50 px-3 py-2 sm:col-span-2"><Truck size={15} className="shrink-0 text-brand-700" aria-hidden="true" />{STORE_POLICY.shipping}</li>
                  </ul>
                ) : (
                  <p className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-600">
                    Sản phẩm từ kho dữ liệu thật của hệ thống MSA: giá, tồn kho và chính sách bảo hành chưa có trong dữ liệu nên không hiển thị.
                  </p>
                )}

                {reviews.length > 0 && (
                  <div>
                    <h3 className="text-sm font-bold text-slate-900">{own.length ? "Đánh giá của người mua sản phẩm này" : "Đánh giá tham chiếu"}</h3>
                    {!own.length && <p className="mt-0.5 text-xs text-slate-500">Sản phẩm chưa có đánh giá riêng; đây là đánh giá thật của sản phẩm cùng loại.</p>}
                    <ul className="mt-2 space-y-2">
                      {reviews.map((rv) => (
                        <li key={rv.review_id} className="rounded-xl bg-slate-50 px-3 py-2 text-xs text-slate-700">
                          <span className="mb-1 flex flex-wrap items-center gap-1 font-semibold text-slate-900">
                            <Star size={12} className="fill-gold-400 text-gold-400" aria-hidden="true" /> {rv.rating}
                            {rv.source_label && <span className="font-normal text-slate-500">· {rv.source_label}</span>}
                          </span>
                          <span className="line-clamp-4 whitespace-pre-line">{rv.text}</span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                {!item.real && <p className="text-[11px] text-slate-500">Thông tin sản phẩm mẫu của cửa hàng trình diễn.</p>}
              </>
            )}
          </div>
        </div>

        {/* Thanh hành động */}
        <div className="grid gap-2 border-t border-slate-100 bg-white p-3 sm:grid-cols-[1.4fr_1fr] sm:p-4">
          <button
            onClick={() => item && onAskAI(tagOf(item))}
            disabled={!item}
            className="flex h-12 items-center justify-center gap-2 rounded-xl bg-gold-400 px-4 text-sm font-bold text-slate-900 shadow-sm transition hover:bg-gold-300 disabled:opacity-50"
          >
            <Bot size={20} aria-hidden="true" /> Hỏi Trợ lý AI về sản phẩm này
          </button>
          <button
            onClick={() => onAdd({ key: cartKey, id: target.id, sampleId: target.sampleId, name: view.name, price: item?.price, art: view.art, tint: view.tint, image: view.image })}
            disabled={soldOut}
            className={`flex h-12 items-center justify-center gap-2 rounded-xl px-4 text-sm font-semibold transition disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400 disabled:ring-0 ${
              inCart ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-brand-700 text-white hover:bg-brand-800"
            }`}
          >
            {inCart ? <Check size={18} aria-hidden="true" /> : <ShoppingCart size={18} aria-hidden="true" />}
            {soldOut ? "Tạm hết hàng" : inCart ? `Thêm nữa · đang có ${cart[cartKey].qty}` : "Thêm vào giỏ"}
          </button>
        </div>
      </div>
    </div>
  );
}
