import { useEffect, useMemo, useRef, useState } from "react";
import {
  Bot, Camera, CheckCircle2, ChevronRight, MessageCircle, Minus, Plus, Search,
  ShieldCheck, ShoppingCart, Sparkles, Star, Truck, RotateCcw, X,
} from "lucide-react";
import ProductArt from "./ProductArt.jsx";
import { CATEGORIES, PRODUCTS, vnd } from "./data.js";
import ChatDrawer from "./ChatDrawer.jsx";
import ProductModal from "./ProductModal.jsx";
import CartDrawer from "./CartDrawer.jsx";

const fold = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
const SORTS = { popular: "Phổ biến", priceAsc: "Giá thấp đến cao", priceDesc: "Giá cao đến thấp", rating: "Đánh giá cao" };
const CART_KEY = "msa-store-cart";

const sampleTarget = (p) => ({ id: `sample-${p.id}`, sampleId: p.id, name: p.name, art: p.art, tint: p.tint, real: false });


function Stars({ value }) {
  return (
    <div className="flex items-center gap-0.5" role="img" aria-label={`${value} trên 5 sao`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star
          key={i}
          size={14}
          aria-hidden="true"
          className={i <= Math.round(value) ? "fill-gold-400 text-gold-400" : "fill-slate-200 text-slate-200"}
        />
      ))}
    </div>
  );
}

function Logo() {
  return (
    <a href="#" className="flex shrink-0 items-center gap-2.5" aria-label="MSA Store – trang chủ">
      <span className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-brand-700 text-lg font-extrabold text-white">
        M
        <Sparkles size={12} className="absolute -right-1 -top-1 fill-gold-300 text-gold-300" aria-hidden="true" />
      </span>
      <span className="leading-tight">
        <span className="block text-lg font-extrabold tracking-tight text-brand-900">MSA Store</span>
        <span className="hidden text-[11px] font-medium text-slate-500 sm:block">Mua sắm cùng trợ lý AI</span>
      </span>
    </a>
  );
}

function SearchBar({ value, onChange, onCamera }) {
  return (
    <form className="relative w-full" role="search" onSubmit={(e) => { e.preventDefault(); document.getElementById("products-title")?.scrollIntoView({ behavior: "smooth" }); }}>
      <label htmlFor="q" className="sr-only">Tìm sản phẩm</label>
      <Search size={18} className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-slate-400" aria-hidden="true" />
      <input
        id="q"
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="Tìm giày, áo, túi… hoặc mô tả bằng lời"
        className="h-12 w-full rounded-full border border-slate-200 bg-slate-50 pl-11 pr-24 text-sm outline-none transition focus:border-brand-600 focus:bg-white focus:ring-4 focus:ring-brand-100"
      />
      {value && (
        <button
          type="button"
          onClick={() => onChange("")}
          aria-label="Xóa từ khóa"
          className="absolute right-12 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full text-slate-400 transition hover:bg-slate-200 hover:text-slate-700"
        >
          <X size={16} aria-hidden="true" />
        </button>
      )}
      <button
        type="button"
        onClick={onCamera}
        aria-label="Tìm bằng ảnh"
        title="Tìm bằng ảnh"
        className="absolute right-1.5 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full bg-brand-700 text-white transition hover:bg-brand-800"
      >
        <Camera size={18} aria-hidden="true" />
      </button>
    </form>
  );
}

function Header({ query, setQuery, category, setCategory, cartCount, onCamera, onCart, counts }) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/90 backdrop-blur">
      <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-3 px-4 py-3 sm:px-6">
        <Logo />
        <div className="order-3 w-full md:order-2 md:w-auto md:flex-1">
          <SearchBar value={query} onChange={setQuery} onCamera={onCamera} />
        </div>
        <button
          onClick={onCart}
          className="relative order-2 ml-auto flex h-11 w-11 items-center justify-center rounded-full border border-slate-200 text-slate-700 transition hover:border-brand-600 hover:text-brand-700 md:order-3 md:ml-0"
          aria-label={`Giỏ hàng, ${cartCount} sản phẩm`}
        >
          <ShoppingCart size={20} aria-hidden="true" />
          <span key={cartCount} className="animate-pop absolute -right-1 -top-1 flex h-5 min-w-5 items-center justify-center rounded-full bg-gold-400 px-1 text-[11px] font-bold text-slate-900">
            {cartCount}
          </span>
        </button>
      </div>
      <nav aria-label="Danh mục sản phẩm" className="mx-auto max-w-7xl px-4 sm:px-6">
        <ul className="no-scrollbar -mb-px flex gap-1 overflow-x-auto">
          {CATEGORIES.map((c) => (
            <li key={c}>
              <button
                onClick={() => setCategory(c)}
                aria-current={category === c ? "page" : undefined}
                className={`whitespace-nowrap border-b-2 px-3 py-3 text-sm font-semibold transition ${
                  category === c
                    ? "border-brand-700 text-brand-700"
                    : "border-transparent text-slate-500 hover:text-slate-900"
                }`}
              >
                {c}
                <span className={`ml-1.5 rounded-full px-1.5 py-px text-[11px] ${category === c ? "bg-brand-50 text-brand-700" : "bg-slate-100 text-slate-500"}`}>{counts[c]}</span>
              </button>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}

function Hero({ onTry }) {
  const features = [
    { icon: Camera, label: "Tìm bằng ảnh" },
    { icon: MessageCircle, label: "Hỏi bằng tiếng Việt" },
    { icon: ShieldCheck, label: "Trả lời có căn cứ" },
  ];
  return (
    <section className="mx-auto max-w-7xl px-4 pt-6 sm:px-6">
      <div className="relative overflow-hidden rounded-3xl bg-brand-700 px-6 py-10 text-white sm:px-10 lg:py-12">
        <svg className="pointer-events-none absolute inset-0 h-full w-full opacity-[0.12]" aria-hidden="true">
          <defs>
            <pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse">
              <circle cx="2" cy="2" r="1.6" fill="#fff" />
            </pattern>
          </defs>
          <rect width="100%" height="100%" fill="url(#dots)" />
        </svg>
        <div className="relative grid items-center gap-10 lg:grid-cols-[1.2fr_1fr]">
          <div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-white/10 px-3 py-1 text-xs font-semibold text-gold-300 ring-1 ring-white/20">
              <Sparkles size={14} aria-hidden="true" /> Trợ lý mua sắm AI đa phương thức
            </span>
            <h1 className="mt-4 text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl lg:text-5xl">
              Tìm bằng ảnh – Hỏi bằng tiếng Việt – <span className="text-gold-300 sm:whitespace-nowrap">Trả lời có căn cứ</span>
            </h1>
            <p className="mt-4 max-w-xl text-base text-brand-100">
              Chụp một món đồ bạn thích để tìm mẫu giống, hỏi “đi bộ nhiều có êm không?” và nhận câu trả lời kèm trích dẫn từ đánh giá thật của người mua.
            </p>
            <ul className="mt-6 flex flex-wrap gap-2">
              {features.map(({ icon: Icon, label }) => (
                <li key={label} className="flex items-center gap-2 rounded-full bg-white/10 px-3.5 py-2 text-sm font-medium ring-1 ring-white/15">
                  <Icon size={16} className="text-gold-300" aria-hidden="true" /> {label}
                </li>
              ))}
            </ul>
            <button
              onClick={onTry}
              className="mt-8 inline-flex h-12 items-center gap-2 rounded-full bg-gold-400 px-6 text-sm font-bold text-slate-900 shadow-lg shadow-black/10 transition hover:bg-gold-300"
            >
              <Bot size={18} aria-hidden="true" /> Thử ngay trợ lý AI <ChevronRight size={16} aria-hidden="true" />
            </button>
          </div>

          {/* Xem trước một đoạn hội thoại */}
          <div className="hidden rounded-2xl bg-white p-4 text-slate-800 shadow-2xl shadow-black/20 lg:block">
            <div className="flex items-center gap-2 border-b border-slate-100 pb-3">
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-50 text-brand-700"><Bot size={18} aria-hidden="true" /></span>
              <span className="text-sm font-bold">Trợ lý MSA</span>
              <span className="ml-auto flex items-center gap-1 text-xs text-emerald-700"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Trực tuyến</span>
            </div>
            <div className="space-y-3 pt-3 text-sm">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-brand-700 px-3.5 py-2 text-white">Giày đi bộ nhiều, êm chân, cái nào tốt nhất?</p>
              <div className="w-fit max-w-[90%] rounded-2xl rounded-bl-md bg-slate-100 px-3.5 py-2.5">
                <p><b>Urban Run</b> phù hợp nhất: đa số đánh giá khen êm chân khi đi lâu.</p>
                <p className="mt-2 rounded-lg border-l-0 bg-white px-2.5 py-1.5 text-xs text-slate-600">
                  “Đi cả ngày không đau chân, đế mềm.” <span className="font-semibold text-brand-700">[đánh giá #214]</span>
                </p>
              </div>
            </div>
          </div>
        </div>
      </div>

      <ul className="mt-4 grid gap-3 text-sm text-slate-600 sm:grid-cols-3">
        {[
          { icon: Truck, t: "Giao nhanh 2h nội thành" },
          { icon: RotateCcw, t: "Đổi trả miễn phí 30 ngày" },
          { icon: ShieldCheck, t: "Hàng chính hãng, có hoá đơn" },
        ].map(({ icon: Icon, t }) => (
          <li key={t} className="flex items-center gap-3 rounded-2xl bg-white px-4 py-3 ring-1 ring-slate-200">
            <Icon size={18} className="text-brand-700" aria-hidden="true" /> {t}
          </li>
        ))}
      </ul>
    </section>
  );
}

function ProductCard({ p, onAdd, onAsk, onView, qty, setQty }) {
  const soldOut = p.stock === 0;
  return (
    <article className="group flex flex-col overflow-hidden rounded-2xl bg-white ring-1 ring-slate-200 transition duration-300 hover:-translate-y-1 hover:shadow-xl hover:shadow-slate-200/70 hover:ring-brand-200 motion-reduce:transition-none motion-reduce:hover:translate-y-0">
      <button onClick={() => onView(p)} className="relative block overflow-hidden text-left" aria-label={`Xem chi tiết ${p.name}`}>
        <ProductArt kind={p.art} tint={p.tint} className={`aspect-[4/3] transition duration-500 ease-out group-hover:scale-105 motion-reduce:transition-none ${soldOut ? "opacity-60 grayscale-[40%]" : ""}`} />
        {p.tag && (
          <span className={`absolute left-3 top-3 rounded-full px-2.5 py-1 text-[11px] font-bold ${p.tag === "Mới" ? "bg-brand-700 text-white" : "bg-gold-400 text-slate-900"}`}>
            {p.tag}
          </span>
        )}
        {p.stock === 0 && <span className="absolute right-3 top-3 rounded-full bg-slate-900/80 px-2.5 py-1 text-[11px] font-bold text-white">Tạm hết hàng</span>}
      </button>
      <div className="flex flex-1 flex-col p-4">
        <p className="text-xs font-medium text-slate-500">{p.category}</p>
        <h3 className="mt-1 line-clamp-2 min-h-[2.75rem] text-[15px] font-semibold leading-snug text-slate-900">
          <button onClick={() => onView(p)} className="text-left hover:text-brand-700 hover:underline">{p.name}</button>
        </h3>
        <div className="mt-2 flex items-center gap-1.5 text-xs text-slate-500">
          <Stars value={p.rating} />
          <span className="font-semibold text-slate-700">{p.rating}</span>
          <span>({p.reviews})</span>
        </div>
        <div className="mt-3 flex items-baseline gap-2">
          <span className="text-lg font-extrabold text-brand-800">{vnd(p.price)}</span>
          {p.oldPrice && <span className="text-xs text-slate-500 line-through">{vnd(p.oldPrice)}</span>}
        </div>
        <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
          {qty > 0 ? (
            <div className="flex h-11 items-center justify-between rounded-xl bg-brand-50 px-1 ring-1 ring-brand-200" role="group" aria-label={`Số lượng ${p.name} trong giỏ`}>
              <button onClick={() => setQty(p.id, qty - 1)} aria-label="Giảm số lượng" className="flex h-9 w-9 items-center justify-center rounded-lg text-brand-800 hover:bg-white"><Minus size={16} aria-hidden="true" /></button>
              <span className="text-sm font-bold text-brand-900" aria-live="polite">{qty} trong giỏ</span>
              <button onClick={() => onAdd(p)} disabled={p.stock != null && qty >= p.stock} aria-label="Tăng số lượng" className="flex h-9 w-9 items-center justify-center rounded-lg text-brand-800 hover:bg-white disabled:opacity-35"><Plus size={16} aria-hidden="true" /></button>
            </div>
          ) : (
            <button
              onClick={() => onAdd(p)}
              disabled={soldOut}
              className="flex h-11 items-center justify-center gap-1.5 rounded-xl bg-brand-700 text-sm font-semibold text-white transition hover:bg-brand-800 active:scale-[0.98] disabled:cursor-not-allowed disabled:bg-slate-100 disabled:text-slate-400"
            >
              <ShoppingCart size={16} aria-hidden="true" />
              {soldOut ? "Tạm hết hàng" : "Thêm vào giỏ"}
            </button>
          )}
          <button
            onClick={() => onAsk(p)}
            className="flex h-11 items-center gap-1.5 rounded-xl px-3 text-sm font-semibold text-brand-700 ring-1 ring-brand-200 transition hover:bg-brand-50"
          >
            <Sparkles size={16} aria-hidden="true" /> Hỏi AI
          </button>
        </div>
      </div>
    </article>
  );
}

function ChatFab({ onClick, hidden }) {
  if (hidden) return null;
  return (
    <button
      onClick={onClick}
      className="fixed bottom-5 right-5 z-40 flex h-14 items-center gap-2.5 rounded-full bg-brand-700 pl-2 pr-5 text-sm font-bold text-white shadow-xl shadow-brand-900/30 transition hover:bg-brand-800 sm:bottom-6 sm:right-6"
    >
      <span className="relative flex h-10 w-10 items-center justify-center rounded-full bg-gold-400 text-slate-900">
        <span className="animate-ping-soft absolute inset-0 rounded-full bg-gold-400" aria-hidden="true" />
        <Bot size={22} className="relative" aria-hidden="true" />
      </span>
      Trợ lý mua sắm AI
    </button>
  );
}

function Toast({ toast, onAction }) {
  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-24 z-[70] flex justify-center px-4" aria-live="polite">
      {toast && (
        <div key={toast.id} className="animate-chat-in pointer-events-auto flex max-w-md items-center gap-3 rounded-2xl bg-slate-900 py-2.5 pl-4 pr-2 text-sm text-white shadow-xl">
          <CheckCircle2 size={18} className={`shrink-0 ${toast.error ? "text-gold-300" : "text-emerald-400"}`} aria-hidden="true" />
          <span className="line-clamp-2">{toast.text}</span>
          {toast.action && (
            <button onClick={onAction} className="h-9 shrink-0 rounded-xl bg-white/10 px-3 font-semibold text-gold-300 hover:bg-white/20">{toast.action}</button>
          )}
        </div>
      )}
    </div>
  );
}

function loadCart() {
  try {
    return JSON.parse(localStorage.getItem(CART_KEY)) || {};
  } catch {
    return {};
  }
}

export default function App() {
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState("Tất cả");
  const [sort, setSort] = useState("popular");
  const [cart, setCart] = useState(loadCart);
  const [cartOpen, setCartOpen] = useState(false);
  const [chat, setChat] = useState({ open: false, ctx: null, imageMode: false });
  const [detail, setDetail] = useState(null); // SP đang xem trong modal chi tiết
  const [toast, setToast] = useState(null);
  const toastTimer = useRef(null);

  useEffect(() => {
    localStorage.setItem(CART_KEY, JSON.stringify(cart));
  }, [cart]);

  const showToast = (text, opts = {}) => {
    clearTimeout(toastTimer.current);
    setToast({ id: Date.now(), text, ...opts });
    toastTimer.current = setTimeout(() => setToast(null), opts.action ? 4000 : 2600);
  };

  const cartCount = Object.values(cart).reduce((a, it) => a + it.qty, 0);
  const matches = (p) => {
    const q = fold(query.trim());
    return !q || q.split(/\s+/).every((w) => fold(`${p.name} ${p.category} ${p.desc}`).includes(w));
  };
  const counts = useMemo(
    () => Object.fromEntries(CATEGORIES.map((c) => [c, PRODUCTS.filter((p) => (c === "Tất cả" || p.category === c) && matches(p)).length])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [query],
  );
  const products = useMemo(() => {
    const list = PRODUCTS.filter((p) => (category === "Tất cả" || p.category === category) && matches(p));
    const by = {
      priceAsc: (a, b) => a.price - b.price,
      priceDesc: (a, b) => b.price - a.price,
      rating: (a, b) => b.rating - a.rating,
      popular: (a, b) => b.reviews - a.reviews,
    }[sort];
    return [...list].sort(by);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query, category, sort]);

  // Giỏ hàng: khoá = id số (SP mẫu) hoặc product_id (SP thật từ API). SP mẫu bị giới hạn theo tồn kho.
  const addItem = (it) => {
    const p = it.sampleId && PRODUCTS.find((x) => x.id === it.sampleId);
    const max = p ? p.stock : null;
    const cur = cart[it.key]?.qty || 0;
    if (max != null && cur >= max) return showToast(max === 0 ? "Sản phẩm này đang tạm hết hàng." : `Chỉ còn ${max} sản phẩm trong kho.`, { error: true });
    setCart((c) => ({ ...c, [it.key]: { ...it, max, qty: (c[it.key]?.qty || 0) + 1 } }));
    showToast(`Đã thêm “${it.name}” vào giỏ`, { action: "Xem giỏ" });
  };
  const setQty = (key, q) =>
    setCart((c) => {
      const n = { ...c };
      if (q <= 0) delete n[key];
      else n[key] = { ...n[key], qty: Math.min(q, n[key].max ?? 99) };
      return n;
    });
  const add = (p) => addItem({ key: p.id, id: `sample-${p.id}`, sampleId: p.id, name: p.name, price: p.price, art: p.art, tint: p.tint });
  const openChat = (opts = {}) => setChat({ open: true, ctx: null, imageMode: false, ...opts });
  // Mở chat với thẻ ngữ cảnh sản phẩm (nonce để mở lại cùng SP vẫn gắn thẻ).
  const askAI = (tag) => {
    setDetail(null);
    openChat({ ctx: { tag, nonce: Date.now() } });
  };
  const view = (it) => setDetail({ id: it.id, sampleId: it.sampleId, name: it.name, image: it.image, art: it.art, tint: it.tint, real: !it.sampleId });
  const resetFilters = () => {
    setQuery("");
    setCategory("Tất cả");
  };

  return (
    <div className="min-h-screen pb-28">
      <Header
        query={query} setQuery={setQuery}
        category={category} setCategory={setCategory}
        cartCount={cartCount}
        counts={counts}
        onCart={() => setCartOpen(true)}
        onCamera={() => openChat({ imageMode: true })}
      />
      <main>
        <Hero onTry={() => openChat()} />

        <section className="mx-auto max-w-7xl px-4 pt-12 sm:px-6" aria-labelledby="products-title">
          <div className="flex flex-wrap items-end justify-between gap-3">
            <div>
              <h2 id="products-title" className="scroll-mt-48 text-2xl font-extrabold tracking-tight text-slate-900">Gợi ý cho bạn</h2>
              <p className="mt-1 text-sm text-slate-500" aria-live="polite">
                {query.trim() ? <>Kết quả cho “{query.trim()}” · </> : null}
                {category === "Tất cả" ? "Tất cả danh mục" : category} · {products.length} sản phẩm
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-3">
              <label className="flex items-center gap-2 text-sm text-slate-600">
                <span className="hidden sm:inline">Sắp xếp:</span>
                <select
                  value={sort}
                  onChange={(e) => setSort(e.target.value)}
                  aria-label="Sắp xếp sản phẩm"
                  className="h-10 rounded-full border border-slate-200 bg-white px-3 text-sm font-medium text-slate-800 outline-none focus:border-brand-600 focus:ring-4 focus:ring-brand-100"
                >
                  {Object.entries(SORTS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </label>
              <button onClick={() => openChat()} className="flex h-10 items-center gap-1.5 text-sm font-semibold text-brand-700 hover:text-brand-900">
                <Sparkles size={16} aria-hidden="true" /> Nhờ AI chọn giúp
              </button>
            </div>
          </div>

          {products.length ? (
            <div className="mt-6 grid grid-cols-1 gap-4 min-[480px]:grid-cols-2 lg:grid-cols-4 lg:gap-6">
              {products.map((p) => (
                <ProductCard key={p.id} p={p} qty={cart[p.id]?.qty || 0} setQty={setQty} onAdd={add} onView={(prod) => setDetail(sampleTarget(prod))} onAsk={(prod) => askAI(sampleTarget(prod))} />
              ))}
            </div>
          ) : (
            <div className="mt-6 rounded-2xl bg-white p-10 text-center ring-1 ring-slate-200">
              <p className="font-semibold text-slate-900">Không tìm thấy sản phẩm phù hợp{query.trim() ? ` với “${query.trim()}”` : ""}.</p>
              <p className="mt-1 text-sm text-slate-500">Thử từ khóa khác, bỏ bộ lọc, hoặc mô tả món đồ cho trợ lý AI.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                <button onClick={resetFilters} className="inline-flex h-11 items-center rounded-full px-5 text-sm font-semibold text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">Xóa bộ lọc</button>
                <button onClick={() => openChat()} className="inline-flex h-11 items-center gap-2 rounded-full bg-brand-700 px-5 text-sm font-semibold text-white hover:bg-brand-800">
                  <Bot size={18} aria-hidden="true" /> Hỏi trợ lý AI
                </button>
              </div>
            </div>
          )}
        </section>
      </main>

      <footer className="mx-auto mt-16 max-w-7xl px-4 text-xs text-slate-500 sm:px-6">
        © 2026 MSA Store · Bản trình diễn giao diện
      </footer>

      <ChatFab onClick={() => openChat()} hidden={chat.open} />
      <ChatDrawer
        open={chat.open}
        ctx={chat.ctx}
        imageMode={chat.imageMode}
        cart={cart}
        onAdd={addItem}
        onView={view}
        onClose={() => setChat((c) => ({ ...c, open: false, ctx: null, imageMode: false }))}
      />
      <CartDrawer open={cartOpen} onClose={() => setCartOpen(false)} cart={cart} setQty={setQty} clear={() => setCart({})} onView={view} />
      <ProductModal target={detail} cart={cart} onAdd={addItem} onAskAI={askAI} onClose={() => setDetail(null)} />
      <Toast toast={toast} onAction={() => { setToast(null); setChat((c) => ({ ...c, open: false })); setCartOpen(true); }} />
    </div>
  );
}
