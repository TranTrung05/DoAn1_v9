// Gọi API thật của trợ lý MSA (FastAPI, qua proxy /api của Vite).
// Response theo hợp đồng chung: {route, confidence, source, answer, items[], citations[], latency_ms, request_id}.
const BASE = import.meta.env.VITE_MSA_API || "/api";

async function parse(res) {
  let body = null;
  try {
    body = await res.json();
  } catch {
    /* không phải JSON */
  }
  if (!res.ok && !body?.answer) {
    throw new Error(body?.error?.message || body?.detail || `API trả lỗi ${res.status}`);
  }
  return body;
}

export async function chat({ message, sessionId, productId }) {
  const res = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId, product_id: productId || null }),
  });
  return parse(res);
}

export async function searchImage({ file, sessionId, k = 6 }) {
  const form = new FormData();
  form.append("file", file);
  form.append("k", String(k));
  if (sessionId) form.append("session_id", sessionId);
  const res = await fetch(`${BASE}/search/image`, { method: "POST", body: form });
  return parse(res);
}

export async function health() {
  const res = await fetch(`${BASE}/health`);
  if (!res.ok) throw new Error(`API trả lỗi ${res.status}`);
  return res.json();
}

// Ảnh sản phẩm: item.image là đường dẫn tương đối (fpi_images/123.jpg) hoặc URL đầy đủ.
export function mediaUrl(image) {
  if (!image) return null;
  return /^https?:\/\//.test(image) ? image : `/media/${image}`;
}

export const SOURCE_LABEL = {
  internal: "Dữ liệu cửa hàng",
  cache: "Bộ nhớ đệm",
  gemini: "Gemini",
  fallback: "Dự phòng",
  sample: "Dữ liệu mẫu cửa hàng",
};

export const ROUTE_LABEL = {
  visual: "Tìm bằng ảnh",
  search: "Tìm sản phẩm",
  qa: "Hỏi đáp có căn cứ",
  compare: "So sánh",
  gemini_chitchat: "Trò chuyện",
  gemini_ood: "Ngoài phạm vi",
  clarify: "Cần làm rõ",
};

export async function product(id) {
  const res = await fetch(`${BASE}/products/${encodeURIComponent(id)}`);
  if (!res.ok) throw new Error(res.status === 404 ? "không tìm thấy sản phẩm" : `API trả lỗi ${res.status}`);
  return res.json();
}
