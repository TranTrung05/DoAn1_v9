import { useEffect, useRef, useState } from "react";
import {
  Bot, Check, ChevronDown, Database, Eye, FileText, ImagePlus, Loader2, MessageSquareQuote,
  Send, ShieldCheck, ShoppingBag, ShoppingCart, Tag, UploadCloud, X, Cpu,
} from "lucide-react";
import ProductArt from "./ProductArt.jsx";
import Drawer from "./Drawer.jsx";
import { PRODUCTS, STORE_POLICY, stockLabel, vnd } from "./data.js";
import { chat, health, mediaUrl, searchImage, ROUTE_LABEL, SOURCE_LABEL } from "./api.js";

const QUICK_REPLIES = ["Tìm sản phẩm giống ảnh này", "So sánh 2 mẫu bán chạy nhất", "Tư vấn dưới 2 triệu"];
// Gợi ý khi đang có thẻ ngữ cảnh sản phẩm.
const PRODUCT_CHIPS = [
  { label: "Có những size nào?", intent: "size" },
  { label: "Chính sách bảo hành thế nào?", intent: "warranty" },
  { label: "Tìm mẫu tương tự", intent: "similar" },
];
// Câu gửi API (kèm product_id) khi bấm chip: router MSA hiểu các câu này là hỏi đáp về SP.
const API_PHRASE = { size: "sản phẩm này có những size nào?", warranty: "chính sách bảo hành thế nào?" };

const fold = (s) => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/đ/g, "d");
function detectIntent(t) {
  const s = fold(t);
  if (/tuong tu|giong|mau khac|tim mau/.test(s)) return "similar";
  if (/size|kich thuoc|kich co|so do|vua chan|co nao/.test(s)) return "size";
  if (/bao hanh|doi tra|tra hang|doi hang|hoan tien/.test(s)) return "warranty";
  if (/con hang|ton kho|het hang/.test(s)) return "stock";
  if (/chat lieu|lam bang|vai gi|\bda\b/.test(s)) return "material";
  if (/\bgia\b|bao nhieu tien|giam gia/.test(s)) return "price";
  return null;
}

// Trả lời về SP mẫu (không có trong catalog MSA) từ chính dữ liệu mẫu, kèm nguồn.
function sampleAnswer(p, intent) {
  const num = String(p.id).padStart(2, "0");
  const spec = (k) => p.specs.find(([a]) => a === k)?.[1];
  const specSrc = (detail) => ({ kind: "spec", title: `Thông số kỹ thuật SP #${num} – ${p.name}`, detail });
  const st = stockLabel(p.stock);
  const stockSrc = { kind: "stock", title: `Cập nhật tồn kho: ${st.text}`, detail: "Dữ liệu mẫu của cửa hàng trình diễn." };
  const material = spec("Chất liệu") || spec("Tròng");
  const answers = {
    size: { text: `${p.name} có ${p.sizes.length > 1 ? "các size" : "kích thước"}: ${p.sizes.join(", ")}. Tình trạng: ${st.text.toLowerCase()}.`, sources: [specSrc(`Size/kích thước: ${p.sizes.join(", ")}`), stockSrc] },
    warranty: { text: `${p.warranty} Ngoài ra: ${STORE_POLICY.returns.charAt(0).toLowerCase()}${STORE_POLICY.returns.slice(1)}`, sources: [specSrc(`Bảo hành: ${p.warranty}`), { kind: "spec", title: "Chính sách đổi trả của cửa hàng", detail: STORE_POLICY.returns }] },
    stock: { text: `${p.name}: ${st.text.toLowerCase()}.`, sources: [stockSrc] },
    material: { text: `Chất liệu: ${material}. ${p.desc}`, sources: [specSrc(`Chất liệu: ${material}`)] },
    price: { text: `Giá hiện tại ${vnd(p.price)}${p.oldPrice ? ` (giá gốc ${vnd(p.oldPrice)})` : ""}. ${st.text}.`, sources: [specSrc(`Giá niêm yết: ${vnd(p.price)}`), stockSrc] },
  };
  const a = answers[intent] || {
    text: "Với sản phẩm này mình trả lời được về size, chất liệu, giá, tồn kho, bảo hành – đổi trả, hoặc tìm mẫu tương tự trong kho. Bạn muốn hỏi điều nào?",
    sources: [],
  };
  return { role: "bot", sample: true, route: "qa", source: "sample", text: a.text, sources: a.sources };
}
const STEPS = {
  image: ["Đang phân tích hình ảnh…", "Đang truy xuất kho sản phẩm…", "Đang xếp hạng độ tương đồng…"],
  text: ["Đang hiểu câu hỏi…", "Đang truy xuất kho sản phẩm…", "Đang soạn câu trả lời có căn cứ…"],
};
const MAX_IMAGE_MB = 5;

const newSessionId = () => crypto.randomUUID?.() || `s-${Date.now()}-${Math.random().toString(16).slice(2)}`;
const datasetOf = (id) => (String(id).startsWith("fpi_") ? "Fashion Product Images" : String(id).startsWith("shopee_") ? "ViMRHP (Shopee)" : "kho dữ liệu");

// ---------- Hội thoại mẫu (dữ liệu minh hoạ của cửa hàng mẫu) ----------
function sampleCard(id, similarity) {
  const p = PRODUCTS.find((x) => x.id === id);
  return { id: `sample-${p.id}`, sampleId: p.id, name: p.name, price: p.price, art: p.art, tint: p.tint, similarity, rating: p.rating, reviews: p.reviews };
}

const MOCK_CONVERSATION = [
  { role: "divider", text: "Hội thoại mẫu · dữ liệu minh hoạ" },
  { role: "user", art: "sneaker", artTint: "#e0f2f1", text: "Tìm giúp mình đôi giống ảnh này" },
  {
    role: "bot",
    sample: true,
    route: "visual",
    source: "internal",
    text: "Mình tìm thấy 2 mẫu giống ảnh của bạn. Giày sneaker trắng Urban Run khớp nhất về dáng và màu; AirFlex có dáng tương tự nhưng phối màu tối.",
    cards: [sampleCard(1, 0.94), sampleCard(8, 0.71)],
    sources: [
      { kind: "spec", title: "Thông số kỹ thuật SP #01 – Urban Run", detail: "Màu trắng, đế cao su, dáng sneaker cổ thấp." },
      { kind: "stock", title: "Cập nhật tồn kho: Còn hàng", detail: "Dữ liệu mẫu của cửa hàng trình diễn, cập nhật 22/12/2026." },
      { kind: "review", title: "Đánh giá #214 · 5★", detail: "“Đi cả ngày không đau chân, đế mềm.”" },
      { kind: "method", title: "Tìm bằng ảnh", detail: "So khớp đặc trưng ảnh (DINOv2-S + FAISS) theo độ tương đồng cosine." },
    ],
    openSources: true,
  },
];

// ---------- Chuẩn hoá response API ----------
function toCards(r) {
  return (r.items || []).map((it) => ({
    id: it.product_id,
    name: it.title,
    price: it.price,
    image: mediaUrl(it.image),
    similarity: r.route === "visual" && typeof it.score === "number" ? it.score : null,
    meta: [it.sub_category, ...(it.colors || []).slice(0, 2)].filter(Boolean).join(" · "),
  }));
}

function toSources(r) {
  const out = [];
  for (const c of (r.citations || []).slice(0, 4)) {
    const text = c.text || c.snippet || c.quote || c.content;
    out.push({
      kind: "review",
      title: [c.review_id ? `Đánh giá ${c.review_id}` : "Trích dẫn", c.rating && `${c.rating}★`, c.source_label].filter(Boolean).join(" · "),
      detail: text ? `“${text}”` : c.product_id && `Sản phẩm ${c.product_id}`,
    });
  }
  for (const it of (r.items || []).slice(0, 3)) {
    out.push({
      kind: "spec",
      title: `Sản phẩm ${it.product_id}`,
      detail: `Nguồn ${datasetOf(it.product_id)} · ${[it.sub_category, (it.colors || []).join("/"), it.gender].filter(Boolean).join(", ")}`,
    });
  }
  if (r.items?.length && r.items.every((it) => it.price == null)) {
    out.push({ kind: "stock", title: "Giá và tồn kho: chưa có trong dữ liệu", detail: "Kho dữ liệu hiện chưa có giá, size, tồn kho nên trợ lý không nêu các thông tin này." });
  }
  const method = {
    visual: `Đặc trưng ảnh DINOv2-S + FAISS${r.tau_v ? `, ngưỡng tương đồng τ_v = ${String(r.tau_v).replace(".", ",")}` : ""}.`,
    search: "Tìm theo văn bản trong kho dữ liệu, có lọc thuộc tính (loại, màu, giới tính, giá).",
    qa: "RAG trên đánh giá người mua (ViMRHP), từ chối khi thiếu dữ kiện.",
    compare: "Bảng thuộc tính lấy từ dữ liệu, mô hình chỉ diễn giải.",
    gemini_chitchat: "Gemini trả lời chung, không dùng dữ liệu cửa hàng.",
    gemini_ood: "Câu hỏi ngoài phạm vi cửa hàng, Gemini trả lời chung.",
  }[r.route];
  if (method) out.push({ kind: "method", title: ROUTE_LABEL[r.route] || r.route, detail: method });
  return out;
}

const SOURCE_ICON = { spec: FileText, stock: Database, review: MessageSquareQuote, method: Cpu };

// ---------- Khối hiển thị ----------
function CardThumb({ card, className = "h-16 w-16" }) {
  if (card.art) return <ProductArt kind={card.art} tint={card.tint} className={`${className} shrink-0 rounded-xl`} />;
  return (
    <div className={`${className} flex shrink-0 items-center justify-center overflow-hidden rounded-xl bg-slate-50 ring-1 ring-slate-100`}>
      {card.image ? <img src={card.image} alt="" loading="lazy" className="h-full w-full object-contain p-1" /> : <ShoppingBag size={22} className="text-slate-300" aria-hidden="true" />}
    </div>
  );
}

function ProductMini({ card, onView, onAdd, inCart }) {
  return (
    <div className="rounded-2xl bg-white p-2.5 ring-1 ring-slate-200">
      <div className="flex gap-3">
        <CardThumb card={card} />
        <div className="min-w-0 flex-1">
          <p className="line-clamp-2 text-[13px] font-semibold leading-snug text-slate-900" title={card.name}>{card.name}</p>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="text-[13px] font-bold text-brand-800">
              {card.price ? vnd(card.price) : <span className="font-medium text-slate-500">Chưa có giá</span>}
            </span>
            {card.similarity != null && (
              <span className="rounded-full bg-brand-50 px-2 py-0.5 text-[11px] font-bold text-brand-800 ring-1 ring-brand-200" title="Độ tương đồng hình ảnh">
                Giống {Math.round(card.similarity * 100)}%
              </span>
            )}
          </div>
          {card.meta && <p className="mt-0.5 truncate text-[11px] text-slate-500">{card.meta}</p>}
        </div>
      </div>
      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        <button onClick={() => onView(card)} className="flex h-9 items-center justify-center gap-1 whitespace-nowrap rounded-lg text-xs font-semibold text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50">
          <Eye size={14} aria-hidden="true" /> Xem ngay
        </button>
        <button
          onClick={() => onAdd(card)}
          className={`flex h-9 items-center justify-center gap-1 whitespace-nowrap rounded-lg text-xs font-semibold ${inCart ? "bg-emerald-50 text-emerald-700 ring-1 ring-emerald-200" : "bg-brand-700 text-white hover:bg-brand-800"}`}
        >
          {inCart ? <Check size={14} aria-hidden="true" /> : <ShoppingCart size={14} aria-hidden="true" />}
          {inCart ? "Đã thêm" : "Thêm vào giỏ"}
        </button>
      </div>
    </div>
  );
}

function SourcesAccordion({ sources, defaultOpen, sample }) {
  const [open, setOpen] = useState(!!defaultOpen);
  if (!sources?.length) return null;
  return (
    <div className="mt-3 overflow-hidden rounded-xl ring-1 ring-brand-200">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        className="flex w-full items-center gap-2 bg-brand-50 px-3 py-2 text-left text-xs font-bold text-brand-900"
      >
        <ShieldCheck size={15} aria-hidden="true" />
        Nguồn dẫn / Căn cứ
        <span className="rounded-full bg-white px-1.5 py-px text-[11px] text-brand-800 ring-1 ring-brand-200">{sources.length}</span>
        <ChevronDown size={16} className={`ml-auto transition ${open ? "rotate-180" : ""}`} aria-hidden="true" />
      </button>
      {open && (
        <ul className="divide-y divide-slate-100 bg-white">
          {sources.map((s, i) => {
            const Icon = SOURCE_ICON[s.kind] || FileText;
            return (
              <li key={i} className="flex gap-2.5 px-3 py-2">
                <Icon size={15} className="mt-0.5 shrink-0 text-brand-700" aria-hidden="true" />
                <div className="min-w-0 text-xs">
                  <p className="font-semibold text-slate-900">{s.title}</p>
                  {s.detail && <p className="mt-0.5 line-clamp-3 text-slate-600">{s.detail}</p>}
                </div>
              </li>
            );
          })}
          {sample && <li className="px-3 py-1.5 text-[11px] text-slate-500">Nguồn trong hội thoại mẫu là dữ liệu minh hoạ.</li>}
        </ul>
      )}
    </div>
  );
}

function BotBubble({ m, onView, onAdd, cart }) {
  const [showAll, setShowAll] = useState(false);
  const cards = m.cards || [];
  const shown = showAll ? cards : cards.slice(0, 3);
  return (
    <div className="animate-chat-in flex gap-2">
      <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-700"><Bot size={16} aria-hidden="true" /></span>
      <div className={`min-w-0 flex-1 rounded-2xl rounded-tl-md px-3.5 py-3 text-sm ring-1 ${m.error ? "bg-red-50 text-red-900 ring-red-200" : "bg-white text-slate-800 ring-slate-200"}`}>
        {(m.route || m.source) && (
          <p className="mb-1.5 flex flex-wrap gap-1.5 text-[11px] font-semibold">
            {m.route && <span className="rounded-full bg-slate-100 px-2 py-0.5 text-slate-600">{ROUTE_LABEL[m.route] || m.route}</span>}
            {m.source && (
              <span className={`rounded-full px-2 py-0.5 ${m.source === "gemini" ? "bg-gold-100 text-gold-700" : "bg-brand-50 text-brand-800"}`}>
                Nguồn: {SOURCE_LABEL[m.source] || m.source}
              </span>
            )}
          </p>
        )}
        <p className="whitespace-pre-line">{m.text}</p>
        {shown.length > 0 && (
          <div className="mt-3 space-y-2">
            {shown.map((c) => <ProductMini key={c.id} card={c} onView={onView} onAdd={onAdd} inCart={!!cart[c.sampleId ?? c.id]} />)}
            {cards.length > 3 && (
              <button onClick={() => setShowAll((s) => !s)} className="w-full rounded-lg py-1.5 text-xs font-semibold text-brand-700 hover:bg-brand-50">
                {showAll ? "Thu gọn" : `Xem thêm ${cards.length - 3} mẫu`}
              </button>
            )}
          </div>
        )}
        <SourcesAccordion sources={m.sources} defaultOpen={m.openSources} sample={m.sample} />
        {m.latency != null && <p className="mt-1.5 text-[10px] text-slate-500">Phản hồi trong {Math.round(m.latency)} ms</p>}
      </div>
    </div>
  );
}

function Progress({ steps, idx }) {
  return (
    <div className="flex gap-2" role="status" aria-live="polite">
      <span className="mt-1 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-brand-50 text-brand-700"><Bot size={16} aria-hidden="true" /></span>
      <div className="animate-chat-in min-w-0 flex-1 space-y-2">
        <ol className="space-y-1.5 rounded-2xl rounded-tl-md bg-white px-3.5 py-3 text-[13px] ring-1 ring-slate-200">
        {steps.map((s, i) => (
          <li key={s} className={`flex items-center gap-2 ${i > idx ? "text-slate-400" : i === idx ? "font-semibold text-slate-900" : "text-slate-600"}`}>
            {i < idx ? (
              <Check size={15} className="text-emerald-600" aria-hidden="true" />
            ) : i === idx ? (
              <Loader2 size={15} className="animate-spin text-brand-700" aria-hidden="true" />
            ) : (
              <span className="h-[15px] w-[15px] rounded-full border-2 border-slate-200" aria-hidden="true" />
            )}
            {s}
          </li>
        ))}
        </ol>
        {/* Khung xương giả lập câu trả lời đang được soạn */}
        <div className="space-y-2 rounded-2xl bg-white p-3.5 ring-1 ring-slate-200" aria-hidden="true">
          <div className="skeleton h-3 w-11/12 rounded-full" />
          <div className="skeleton h-3 w-8/12 rounded-full" />
          {[0, 1].map((i) => (
            <div key={i} className="flex gap-3 rounded-xl p-2 ring-1 ring-slate-100">
              <div className="skeleton h-14 w-14 shrink-0 rounded-xl" />
              <div className="flex-1 space-y-2 py-1">
                <div className="skeleton h-3 w-10/12 rounded-full" />
                <div className="skeleton h-3 w-5/12 rounded-full" />
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

// ---------- Bảng trượt ----------
export default function ChatDrawer({ open, onClose, ctx, imageMode, onAdd, cart, onView }) {
  const [messages, setMessages] = useState([
    { role: "bot", text: "Xin chào! Mình là trợ lý mua sắm MSA. Gửi ảnh để tìm mẫu giống, hoặc hỏi bằng tiếng Việt nhé." },
    ...MOCK_CONVERSATION,
  ]);
  const [input, setInput] = useState("");
  const [attach, setAttach] = useState(null); // {file, url}
  const [dragging, setDragging] = useState(false);
  const [progress, setProgress] = useState(null); // {steps, idx}
  const [apiState, setApiState] = useState("checking");
  const [tag, setTag] = useState(null); // thẻ ngữ cảnh SP: {id, sampleId?, name, image?, art?, tint?, real}
  const [notice, setNotice] = useState(null);
  const sessionId = useRef(newSessionId());
  const autoSendImage = useRef(false);
  const listRef = useRef(null);
  const fileRef = useRef(null);
  const inputRef = useRef(null);
  const busy = !!progress;

  const push = (...ms) => setMessages((prev) => [...prev, ...ms]);

  // Chạy các bước hiển thị trong lúc chờ API, rồi chèn câu trả lời.
  const run = async (kind, call) => {
    const steps = STEPS[kind];
    setProgress({ steps, idx: 0 });
    const timer = setInterval(() => setProgress((p) => (p && p.idx < steps.length - 1 ? { ...p, idx: p.idx + 1 } : p)), 900);
    try {
      const r = await call();
      if (r.local) return push(r.local);
      setApiState("ok");
      push({
        role: "bot",
        text: r.answer || (r.items?.length ? `Tìm thấy ${r.items.length} sản phẩm.` : "Mình chưa có câu trả lời cho câu này."),
        cards: toCards(r), sources: toSources(r), route: r.route, source: r.source, latency: r.latency_ms, error: !!r.error,
      });
    } catch (e) {
      setApiState("down");
      push({ role: "bot", error: true, text: `Không kết nối được API trợ lý MSA (${e.message}). Kiểm tra API đã chạy ở cổng 8000 chưa.` });
    } finally {
      clearInterval(timer);
      setProgress(null);
    }
  };

  const setImage = (file) => {
    if (!file) return;
    if (!file.type.startsWith("image/")) return setNotice("Chỉ nhận file ảnh (JPG, PNG, WEBP).");
    if (file.size > MAX_IMAGE_MB * 1024 * 1024) return setNotice(`Ảnh tối đa ${MAX_IMAGE_MB} MB.`);
    setNotice(null);
    setAttach((old) => {
      if (old) URL.revokeObjectURL(old.url);
      return { file, url: URL.createObjectURL(file) };
    });
  };

  // Hỏi kèm thẻ ngữ cảnh sản phẩm.
  const askWithTag = (tg, t, intent, fromChip) => {
    const sid = sessionId.current;
    const sample = !tg.real && PRODUCTS.find((p) => p.id === tg.sampleId);
    if (intent === "similar") {
      if (tg.real && tg.image) {
        // Tìm bằng chính ảnh của SP đang xem, bỏ kết quả trùng chính nó.
        return run("image", async () => {
          const blob = await (await fetch(tg.image)).blob();
          const r = await searchImage({ file: new File([blob], "san-pham.jpg", { type: blob.type || "image/jpeg" }), sessionId: sid, k: 7 });
          return { ...r, items: (r.items || []).filter((it) => it.product_id !== tg.id).slice(0, 6) };
        });
      }
      return run("text", () => chat({ message: sample ? `tìm ${sample.query}` : t, sessionId: sid }));
    }
    if (tg.real) return run("text", () => chat({ message: (fromChip && API_PHRASE[intent]) || t, sessionId: sid, productId: tg.id }));
    return run("text", async () => {
      await new Promise((r) => setTimeout(r, 700));
      return { local: sampleAnswer(sample, intent) };
    });
  };

  const send = (text = input, chipIntent) => {
    if (busy) return;
    const t = text.trim();
    if (attach) {
      const a = attach;
      push({ role: "user", text: t || "Tìm sản phẩm giống ảnh này", image: a.url });
      setAttach(null);
      setInput("");
      return run("image", () => searchImage({ file: a.file, sessionId: sessionId.current }));
    }
    if (!t) return;
    setInput("");
    if (tag) {
      push({ role: "user", text: t, tag });
      return askWithTag(tag, t, chipIntent || detectIntent(t), !!chipIntent);
    }
    push({ role: "user", text: t });
    return run("text", () => chat({ message: t, sessionId: sessionId.current }));
  };

  const quick = (c) => {
    if (c.intent) return send(c.label, c.intent);
    if (c.label === QUICK_REPLIES[0]) {
      if (attach) return send(c.label);
      autoSendImage.current = true;
      return fileRef.current?.click();
    }
    send(c.label);
  };

  const addCard = (card) => onAdd({ key: card.sampleId ?? card.id, id: card.id, sampleId: card.sampleId, name: card.name, price: card.price, art: card.art, tint: card.tint, image: card.image });

  useEffect(() => {
    if (attach && autoSendImage.current) {
      autoSendImage.current = false;
      send(QUICK_REPLIES[0]);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attach]);

  useEffect(() => {
    if (!open) return;
    health().then(() => setApiState("ok")).catch(() => setApiState("down"));
    if (ctx?.tag) setTag(ctx.tag);
    if (imageMode) setTimeout(() => fileRef.current?.click(), 150);
    else setTimeout(() => inputRef.current?.focus(), 200);
    // Escape khi modal chi tiết đang mở chỉ đóng modal.
    const onKey = (e) => e.key === "Escape" && !document.getElementById("product-modal") && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, ctx, imageMode]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, progress]);

  const status = {
    ok: { dot: "bg-emerald-400", text: "Đã kết nối API MSA" },
    down: { dot: "bg-red-400", text: "Chưa kết nối được API" },
    checking: { dot: "bg-slate-300", text: "Đang kiểm tra kết nối…" },
  }[apiState];

  const dragProps = {
    onDragOver: (e) => { e.preventDefault(); setDragging(true); },
    onDragLeave: (e) => { if (!e.currentTarget.contains(e.relatedTarget)) setDragging(false); },
    onDrop: (e) => { e.preventDefault(); setDragging(false); setImage(e.dataTransfer.files?.[0]); },
  };

  return (
    <Drawer open={open} onClose={onClose} label="Trợ lý mua sắm AI" {...dragProps}>
        <header className="flex items-center gap-3 bg-brand-700 px-4 py-3 text-white">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/15"><Bot size={22} aria-hidden="true" /></span>
          <div className="leading-tight">
            <p className="font-bold">Trợ lý mua sắm AI</p>
            <p className="flex items-center gap-1.5 text-xs text-brand-100" role="status">
              <span className={`h-2 w-2 rounded-full ${status.dot}`} aria-hidden="true" /> {status.text}
            </p>
          </div>
          <button onClick={onClose} aria-label="Đóng trợ lý" className="ml-auto flex h-10 w-10 items-center justify-center rounded-full hover:bg-white/15">
            <X size={20} aria-hidden="true" />
          </button>
        </header>

        <div ref={listRef} className="min-h-0 flex-1 space-y-4 overflow-y-auto overscroll-contain px-4 py-4">
          {messages.map((m, i) => {
            if (m.role === "divider")
              return (
                <div key={i} className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                  <span className="h-px flex-1 bg-slate-200" /> {m.text} <span className="h-px flex-1 bg-slate-200" />
                </div>
              );
            if (m.role === "user")
              return (
                <div key={i} className="animate-chat-in ml-auto flex w-fit max-w-[85%] flex-col items-end space-y-1.5">
                  {m.tag && (
                    <span className="flex max-w-full items-center gap-1 rounded-full bg-gold-100 px-2 py-0.5 text-[11px] font-semibold text-gold-700 ring-1 ring-gold-300">
                      <Tag size={11} className="shrink-0" aria-hidden="true" /> <span className="truncate">Về: {m.tag.name}</span>
                    </span>
                  )}
                  {m.image && <img src={m.image} alt="Ảnh bạn gửi" className="ml-auto max-h-44 rounded-2xl object-cover ring-1 ring-slate-200" />}
                  {m.art && <ProductArt kind={m.art} tint={m.artTint} className="ml-auto h-32 w-40 rounded-2xl ring-1 ring-slate-200" />}
                  <p className="rounded-2xl rounded-br-md bg-brand-700 px-3.5 py-2 text-sm text-white">{m.text}</p>
                </div>
              );
            return <BotBubble key={i} m={m} onView={onView} onAdd={addCard} cart={cart} />;
          })}
          {progress && <Progress steps={progress.steps} idx={progress.idx} />}
        </div>

        {/* Thanh nhập liệu */}
        <div className="border-t border-slate-200 bg-white">
          <div className="no-scrollbar flex gap-2 overflow-x-auto px-3 pt-3">
            {(tag && !attach ? PRODUCT_CHIPS : QUICK_REPLIES.map((label) => ({ label }))).map((c) => (
              <button key={c.label} onClick={() => quick(c)} disabled={busy} className="shrink-0 rounded-full bg-brand-50 px-3 py-1.5 text-xs font-semibold text-brand-800 ring-1 ring-brand-200 hover:bg-brand-100 disabled:opacity-50">
                {c.label}
              </button>
            ))}
          </div>
          {tag && !attach && (
            <div className="mx-3 mt-3 flex items-center gap-2.5 rounded-xl bg-gold-100/70 p-1.5 ring-1 ring-gold-300">
              <CardThumb card={tag} className="h-10 w-10" />
              <div className="min-w-0 flex-1 text-xs leading-tight">
                <p className="flex items-center gap-1 font-semibold text-gold-700"><Tag size={12} aria-hidden="true" /> Đang hỏi về sản phẩm</p>
                <p className="mt-0.5 truncate font-semibold text-slate-900" title={tag.name}>{tag.name}</p>
              </div>
              <button onClick={() => onView(tag)} className="h-9 shrink-0 rounded-lg px-2 text-xs font-semibold text-brand-700 hover:bg-white/70">Xem</button>
              <button onClick={() => setTag(null)} aria-label="Bỏ ngữ cảnh sản phẩm" className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-slate-600 hover:bg-white/70">
                <X size={16} aria-hidden="true" />
              </button>
            </div>
          )}
          {attach && (
            <div className="mx-3 mt-3 flex items-center gap-3 rounded-xl bg-slate-50 p-2 ring-1 ring-slate-200">
              <img src={attach.url} alt="Ảnh sẽ gửi" className="h-14 w-14 rounded-lg object-cover" />
              <div className="min-w-0 flex-1 text-xs">
                <p className="truncate font-semibold text-slate-800">{attach.file.name}</p>
                <p className="text-slate-500">{(attach.file.size / 1024).toFixed(0)} KB · bấm Gửi để tìm mẫu giống</p>
              </div>
              <button onClick={() => { URL.revokeObjectURL(attach.url); setAttach(null); }} aria-label="Bỏ ảnh đã chọn" className="flex h-9 w-9 items-center justify-center rounded-full text-slate-500 hover:bg-slate-200">
                <X size={16} aria-hidden="true" />
              </button>
            </div>
          )}
          {notice && <p className="mx-3 mt-2 text-xs text-red-700" role="alert">{notice}</p>}
          <form onSubmit={(e) => { e.preventDefault(); send(); }} className="flex items-center gap-2 p-3">
            <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => { setImage(e.target.files?.[0]); e.target.value = ""; }} />
            <button type="button" onClick={() => fileRef.current?.click()} disabled={busy} aria-label="Tải ảnh lên (hoặc kéo thả ảnh vào khung chat)" title="Tải ảnh lên hoặc kéo thả" className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-slate-500 ring-1 ring-slate-200 hover:bg-slate-50 hover:text-brand-700 disabled:opacity-40">
              <ImagePlus size={20} aria-hidden="true" />
            </button>
            <label htmlFor="chat-input" className="sr-only">Nhắn cho trợ lý</label>
            <input
              id="chat-input"
              ref={inputRef}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onPaste={(e) => { const f = [...(e.clipboardData?.files || [])].find((x) => x.type.startsWith("image/")); if (f) { e.preventDefault(); setImage(f); } }}
              placeholder={attach ? "Thêm mô tả (không bắt buộc)…" : tag ? "Hỏi về size, bảo hành, mẫu tương tự…" : "Hỏi bằng tiếng Việt…"}
              className="h-11 min-w-0 flex-1 rounded-full bg-slate-100 px-4 text-sm outline-none focus:bg-white focus:ring-2 focus:ring-brand-200"
            />
            <button type="submit" aria-label="Gửi" disabled={busy || (!input.trim() && !attach)} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-brand-700 text-white hover:bg-brand-800 disabled:opacity-40">
              <Send size={18} aria-hidden="true" />
            </button>
          </form>
        </div>

        {dragging && (
          <div className="pointer-events-none absolute inset-3 z-30 flex flex-col items-center justify-center gap-2 rounded-3xl border-2 border-dashed border-brand-600 bg-brand-50/95 text-brand-800">
            <UploadCloud size={36} aria-hidden="true" />
            <p className="font-bold">Thả ảnh vào đây để tìm mẫu giống</p>
            <p className="text-xs">JPG, PNG, WEBP · tối đa {MAX_IMAGE_MB} MB</p>
          </div>
        )}

    </Drawer>
  );
}
