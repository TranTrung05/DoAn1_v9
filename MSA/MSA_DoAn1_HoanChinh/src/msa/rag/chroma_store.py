# repo: src/msa/rag/chroma_store.py
"""ChromaDB lưu vector đánh giá cho hỏi đáp (theo kiến trúc slide MSA).

- Mỗi đánh giá là một document trong collection "msa_reviews", metadata product_id/review_id/rating.
- Embedding: hàm băm tất định cục bộ (hashing, 256 chiều) — chạy offline, không tải model,
  không gửi dữ liệu ra ngoài. Khi có dữ liệu thật + model e5, thay embedding function là xong,
  giao diện ChromaReviewQA không đổi.
- Fallback rõ ràng: chromadb chưa cài hoặc collection rỗng → ChromaUnavailable với thông điệp
  tiếng Việt; tầng API/UI báo "thiếu dữ liệu" thay vì lỗi 500.
- ChromaReviewQA.answer(question, product_id) cùng hợp đồng QAProto của API:
  {answer, citations, retrieval_score, refused}; chỉ trả lời từ đánh giá đã tìm, dẫn nguồn,
  không có đánh giá liên quan → từ chối "chưa đủ thông tin", không bịa.
"""
from __future__ import annotations

import hashlib
import math
import re
from pathlib import Path
from typing import Any, Iterable

from ..textnorm import normalize as _vn_normalize

DIM = 256
# v2: embedding chuẩn hoá không dấu (v1 có dấu nên câu không dấu truy hồi kém).
DEFAULT_COLLECTION = "msa_reviews_v2"

# Cổng ngoài phạm vi: chủ đề không liên quan mua sắm/đánh giá -> từ chối lịch sự,
# không trả lời bừa bằng trích đánh giá (điểm truy hồi ngoài phạm vi đo được
# 0,10-0,17 chồng lấn câu đúng chủ đề nên chỉ ngưỡng điểm là chưa đủ).
OOD_PHRASES = ["thoi tiet", "co phieu", "chung khoan", "gia vang", "ty gia", "bitcoin",
               "bong da", "tin tuc", "lich thi", "diem thi", "nau an", "cong thuc nau",
               "dich sang", "viet code", "lap trinh", "suc khoe", "benh vien", "uong thuoc",
               "xem phim", "nghe nhac", "choi game", "ban ten la gi", "may gio roi",
               "hom nay an gi", "du bao", "xo so", "ca do"]
# Từ khoá thuộc phạm vi sản phẩm/đánh giá (không dấu). Câu hỏi phải chạm ít nhất
# một từ khoá này mới trả lời từ đánh giá.
DOMAIN_KEYWORDS = ["chat luong", "chat lieu", "ben", "em", "thoai mai", "mem", "nhe",
                   "dang mua", "dang tien", "gia", "re", "dat", "mau", "size", "vua",
                   "rong", "giong hinh", "dung mo ta", "giao hang", "ship", "dong goi",
                   "doi tra", "bao hanh", "tot", "dep", "hai long", "ung y", "san pham",
                   "giay", "dep", "ao", "quan", "mu", "non", "tui", "vay", "dam", "kinh",
                   "that lung", "mua", "mac", "di bo", "chay bo", "the thao", "vai",
                   "duong may", "hoan thien", "loi", "hong", "rach", "dau chan", "om chan",
                   "thoang", "gia cong", "form", "kieu dang", "phoi do", "di lam", "di hoc",
                   "di choi", "mua he", "mua dong", "tham hut", "co gian", "khong gian"]
REFUSAL_MSG = ("Mình chỉ trả lời được từ đánh giá của sản phẩm này (chất lượng, độ bền, "
               "thoải mái, đúng mô tả, đáng tiền). Câu hỏi này nằm ngoài phạm vi đánh giá "
               "nên mình chưa đủ thông tin để trả lời — bạn hỏi về sản phẩm giúp mình nhé.")


def _norm(text: str) -> str:
    return _vn_normalize(text or "", expand_teencode=False)


def _has_phrase(norm_text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", norm_text) is not None


def question_in_scope(question: str) -> bool:
    """Cổng phạm vi hỏi đáp: chặn chủ đề ngoài mua sắm, yêu cầu từ khoá sản phẩm/đánh giá."""
    q = _norm(question)
    if not q:
        return False
    if any(_has_phrase(q, p) for p in OOD_PHRASES):
        return False
    return any(_has_phrase(q, k) for k in DOMAIN_KEYWORDS)


def rank_reviews(question: str, reviews: list[dict], k: int = 5) -> list[tuple[float, dict]]:
    """Xếp hạng đánh giá theo câu hỏi bằng TF-IDF từ (1-2gram) + n-gram ký tự (3-5),
    chuẩn hoá không dấu hai phía. A/B 16/12/2026 trên 389 ca (40 sản phẩm x 10 câu):
    TF-IDF hit@5 khía cạnh 88,2% so với hash embedding 82,3% — chọn TF-IDF, 0 đồng,
    không tải model. ChromaDB vẫn là kho lưu trữ/truy hồi ứng viên."""
    revs = [r for r in reviews if (r.get("text") or "").strip()]
    if not revs:
        return []
    docs = [_norm(r["text"]) for r in revs]
    q = _norm(question)
    scores = None
    try:
        import numpy as np
        from sklearn.feature_extraction.text import TfidfVectorizer
        total = np.zeros(len(docs))
        for analyzer, ngram, weight in (("word", (1, 2), 1.0), ("char_wb", (3, 5), 0.5)):
            vec = TfidfVectorizer(analyzer=analyzer, ngram_range=ngram, sublinear_tf=True)
            X = vec.fit_transform(docs)
            total += weight * np.asarray((X @ vec.transform([q]).T).todense()).ravel()
        scores = total
    except Exception:  # noqa: BLE001 - thiếu sklearn thì rơi về hash embedding
        qv = hash_embedding(question)
        scores = [sum(a * b for a, b in zip(qv, hash_embedding(r["text"]))) for r in revs]
    order = sorted(range(len(revs)), key=lambda i: -float(scores[i]))
    return [(round(float(scores[i]), 4), revs[i]) for i in order[:k]]


def synthesize_answer(question: str, all_reviews: list[dict],
                      hits: list[tuple[float, dict]]) -> str:
    """Tổng hợp nhiều đánh giá bằng luật khi Gemini mock: đếm tích cực/tiêu cực theo
    khía cạnh trên toàn bộ đánh giá + 2-3 trích dẫn ngắn dễ đọc, thay vì trích nguyên
    văn một đánh giá như trước."""
    from ..review_compare import ASPECTS, _aspect_sentiment, _contains_norm
    revs = [r for r in all_reviews if (r.get("text") or "").strip()]
    ratings = [float(r["rating"]) for r in revs
               if isinstance(r.get("rating"), (int, float)) and 1 <= float(r["rating"]) <= 5]
    parts = []
    if ratings:
        parts.append(f"Dựa trên {len(revs)} đánh giá (trung bình {sum(ratings)/len(ratings):.1f}/5 sao):")
    else:
        parts.append(f"Dựa trên {len(revs)} đánh giá:")
    aspect_lines = []
    for _asp_key, spec in ASPECTS.items():
        kws = [_norm(k) for k in spec["keywords"]]
        pos = neg = mentions = 0
        for r in revs:
            t = _norm(r["text"])
            if any(_contains_norm(t, k) for k in kws):
                mentions += 1
                s = _aspect_sentiment(r["text"], _asp_key)
                if s > 0.05:
                    pos += 1
                elif s < -0.05:
                    neg += 1
        if mentions:
            aspect_lines.append((mentions, f"{spec['label'].lower()} được nhắc {mentions} lần "
                                           f"({pos} tích cực, {neg} tiêu cực)"))
    aspect_lines.sort(reverse=True)
    if aspect_lines:
        parts.append("Khía cạnh nổi bật: " + "; ".join(x[1] for x in aspect_lines[:3]) + ".")
    quotes = []
    for i, (_, r) in enumerate(hits[:3], 1):
        star = f" ({float(r['rating']):.0f} sao)" if isinstance(r.get("rating"), (int, float)) else ""
        quotes.append(f'[{i}] "{r["text"].strip()[:160]}"{star}')
    if quotes:
        parts.append("Đánh giá tiêu biểu: " + " ".join(quotes))
    return " ".join(parts)


class ChromaUnavailable(RuntimeError):
    """ChromaDB chưa sẵn sàng (chưa cài / chưa có dữ liệu) – thông điệp hiển thị cho người dùng."""


def _tokens(text: str) -> list[str]:
    # Không dấu hai phía: "giày êm chân" và "giay em chan" cho cùng vector.
    return re.findall(r"[a-z0-9]+", _norm(text))


def hash_embedding(text: str) -> list[float]:
    """Vector băm tất định: từ đơn + cặp từ kề, chuẩn hoá L2. Đủ cho demo/truy hồi đánh giá ngắn."""
    vec = [0.0] * DIM
    toks = _tokens(text)
    grams = toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]
    for g in grams:
        h = int(hashlib.md5(g.encode("utf-8")).hexdigest(), 16)
        vec[h % DIM] += 1.0 if (h >> 8) % 2 == 0 else -1.0
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


class _HashEmbeddingFunction:
    """Embedding function cho ChromaDB (giao diện chromadb 1.x: __call__/embed_query/get_config)."""

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002 - tên tham số theo ChromaDB
        return [hash_embedding(t) for t in input]

    def embed_query(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return [hash_embedding(t) for t in input]

    def embed_documents(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        return [hash_embedding(t) for t in input]

    @staticmethod
    def name() -> str:
        return "msa_hash_embedding"

    def get_config(self) -> dict:
        return {}

    @staticmethod
    def build_from_config(config: dict) -> "_HashEmbeddingFunction":
        return _HashEmbeddingFunction()


class ChromaReviewStore:
    """Kho vector đánh giá trên ChromaDB (persistent nếu có persist_dir, không thì ephemeral)."""

    def __init__(self, persist_dir: str | Path | None = None, collection_name: str = DEFAULT_COLLECTION):
        try:
            import chromadb
        except ImportError as e:
            raise ChromaUnavailable(
                "ChromaDB chưa được cài. Cài bằng: pip install chromadb "
                "(đã ghi trong requirements của bản clone).") from e
        if persist_dir:
            Path(persist_dir).mkdir(parents=True, exist_ok=True)
            self._client = chromadb.PersistentClient(path=str(persist_dir))
        else:
            self._client = chromadb.EphemeralClient()
        self._col = self._client.get_or_create_collection(
            name=collection_name, embedding_function=_HashEmbeddingFunction(),
            metadata={"hnsw:space": "cosine"})

    def count(self) -> int:
        return self._col.count()

    def ingest_products(self, products: Iterable[dict]) -> int:
        """Nạp đánh giá của các sản phẩm vào ChromaDB. Trả số đánh giá đã nạp."""
        ids, docs, metas = [], [], []
        for p in products:
            for rv in p.get("reviews") or []:
                if rv.get("kind") == "reference_same_category":
                    continue  # tham chiếu trả lời trực tiếp, không nạp bản sao vào Chroma
                text = (rv.get("text") or "").strip()
                if not text:
                    continue
                rid = str(rv.get("review_id"))
                ids.append(f"{p['product_id']}::{rid}")
                docs.append(text)
                metas.append({"product_id": str(p["product_id"]), "review_id": rid,
                              "rating": float(rv["rating"]) if rv.get("rating") is not None else -1.0,
                              "title": str(p.get("title") or ""),
                              "kind": str(rv.get("kind") or "own"),
                              "source": str(rv.get("source") or ""),
                              "source_label": str(rv.get("source_label") or ""),
                              "author": str(rv.get("author") or ""),
                              "created_at": str(rv.get("created_at") or "")})
        for i in range(0, len(ids), 1000):  # ChromaDB giới hạn kích thước một batch
            self._col.upsert(ids=ids[i:i + 1000], documents=docs[i:i + 1000],
                             metadatas=metas[i:i + 1000])
        return len(ids)

    def get_product_reviews(self, product_id: str) -> list[dict]:
        """Toàn bộ đánh giá riêng của một sản phẩm từ ChromaDB (để xếp hạng TF-IDF)."""
        if self._col.count() == 0:
            return []
        res = self._col.get(where={"product_id": str(product_id)},
                            include=["documents", "metadatas"])
        out = []
        for doc, meta in zip(res["documents"], res["metadatas"]):
            out.append({"text": doc, "product_id": meta["product_id"],
                        "review_id": meta["review_id"],
                        "rating": None if meta.get("rating", -1) < 0 else meta["rating"],
                        "kind": meta.get("kind", "own"),
                        "source": meta.get("source") or None,
                        "source_label": meta.get("source_label") or None,
                        "author": meta.get("author") or None,
                        "created_at": meta.get("created_at") or None})
        return out

    def search(self, question: str, product_id: str | None = None, k: int = 5) -> list[dict]:
        """Tìm đánh giá liên quan nhất; lọc theo product_id nếu có. Collection rỗng → []."""
        if self._col.count() == 0:
            return []
        where = {"product_id": str(product_id)} if product_id else None
        res = self._col.query(query_texts=[question], n_results=min(k, self._col.count()),
                              where=where, include=["documents", "metadatas", "distances"])
        out = []
        for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
            out.append({"text": doc, "product_id": meta["product_id"], "review_id": meta["review_id"],
                        "rating": None if meta.get("rating", -1) < 0 else meta["rating"],
                        "kind": meta.get("kind", "own"),
                        "source": meta.get("source") or None,
                        "source_label": meta.get("source_label") or None,
                        "author": meta.get("author") or None,
                        "created_at": meta.get("created_at") or None,
                        "score": round(1.0 - float(dist), 4)})
        return out


class ChromaReviewQA:
    """Hỏi đáp có căn cứ trên ChromaDB, cùng hợp đồng với QAProto của API.

    - Cổng phạm vi: câu ngoài mua sắm/đánh giá (thời tiết, cổ phiếu...) bị từ chối
      lịch sự, không trả lời bừa bằng trích đánh giá.
    - Xếp hạng TF-IDF không dấu (thắng hash embedding trong A/B, xem rank_reviews).
    - Gemini thật (nếu có gateway không mock) soạn từ đánh giá đã tìm; mock/không có
      gateway thì tổng hợp bằng luật nhiều đánh giá + trích dẫn ngắn.
    """

    def __init__(self, store: ChromaReviewStore, gateway=None, k: int = 5,
                 min_score: float = 0.02, extra_reviews_provider=None):
        """extra_reviews_provider(product_id) -> đánh giá bổ sung đọc tươi mỗi
        câu hỏi (v9: đánh giá người dùng vừa viết trong SQLite). Gộp vào ứng
        viên trước xếp hạng/tổng hợp nên hỏi đáp cập nhật ngay, ẩn đánh giá
        cũng có hiệu lực ngay, không phải nạp lại ChromaDB."""
        self.store, self.gateway, self.k, self.min_score = store, gateway, k, min_score
        self.extra_reviews_provider = extra_reviews_provider

    def answer(self, question: str, product_id: str | None = None) -> dict:
        if self.store.count() == 0:
            return {"answer": "Kho đánh giá (ChromaDB) chưa có dữ liệu. Hãy nạp dữ liệu đánh giá "
                              "trước khi hỏi đáp.", "citations": [], "retrieval_score": 0.0,
                    "refused": True, "source": "internal"}
        if not question_in_scope(question):
            return {"answer": REFUSAL_MSG, "citations": [], "retrieval_score": 0.0,
                    "refused": True, "source": "internal"}
        if product_id:
            candidates = self.store.get_product_reviews(product_id)
            if self.extra_reviews_provider is not None:
                try:
                    extra = self.extra_reviews_provider(product_id) or []
                except Exception:  # noqa: BLE001 - kho bổ sung lỗi không sập hỏi đáp
                    extra = []
                seen = {str(c.get("review_id")) for c in candidates}
                candidates = [e for e in extra
                              if str(e.get("review_id")) not in seen] + candidates
        else:
            candidates = self.store.search(question, None, max(self.k * 4, 20))
        if not candidates:
            return {"answer": "Chưa đủ thông tin trong đánh giá để trả lời câu hỏi này.",
                    "citations": [], "retrieval_score": 0.0, "refused": True, "source": "internal"}
        ranked = [(sc, r) for sc, r in rank_reviews(question, candidates, self.k)
                  if sc >= self.min_score]
        if not ranked:
            return {"answer": "Chưa đủ thông tin trong đánh giá để trả lời câu hỏi này.",
                    "citations": [], "retrieval_score": 0.0, "refused": True, "source": "internal"}
        hits = [r for _, r in ranked]
        # Trích dẫn mang nguyên văn + sao + nhãn để giao diện bấm mở xem được
        # ngay trong chat (trước đây chỉ có mã, khách không xem được đánh giá).
        from ..review_view import normalize_review
        citations = [{**normalize_review(h), "field": "review", "chunk_id": h["review_id"]}
                     for h in hits]
        reference_only = all(h.get("kind") == "reference_same_category" for h in hits)
        n_user_candidates = sum(1 for c in candidates if c.get("kind") == "user")
        disclosure = ("Lưu ý: sản phẩm này chưa có đánh giá riêng; câu trả lời dựa trên "
                      "đánh giá tham chiếu cùng loại từ nguồn công khai "
                      f"({hits[0].get('source_label') or hits[0].get('source')}), "
                      "không phải đánh giá của chính sản phẩm. " if reference_only else "")
        if self.gateway is not None and not getattr(self.gateway, "mock", False):
            ctx = "\n".join(f"[C{i}] {h['text']}" for i, h in enumerate(hits, 1))
            res = self.gateway.generate(
                "Bạn là trợ lý mua sắm. Chỉ trả lời dựa trên các đánh giá dưới đây, dẫn nguồn dạng [C1], "
                "không thêm thông tin ngoài đánh giá. Nếu đánh giá không đủ căn cứ, nói rõ chưa đủ thông tin; "
                "nếu chỉ có căn cứ một phần thì tóm tắt phần đó và nói rõ giới hạn. Trả lời tối đa 4 câu.\n"
                + ("Các đánh giá này thuộc sản phẩm CÙNG LOẠI, không phải chính sản phẩm khách hỏi.\n"
                   if reference_only else
                   "Tất cả đánh giá này đều của đúng MỘT sản phẩm khách đang hỏi; các cách gọi như "
                   "'cái này', 'cái đầu tiên', 'cái thứ 2' đều chỉ sản phẩm đó, không phải số thứ tự đánh giá.\n") +
                f"ĐÁNH GIÁ:\n{ctx}\nCÂU HỎI: {question}", temperature=0)
            if res.get("source") != "fallback" and (res.get("answer") or "").strip():
                return {"answer": disclosure + res["answer"].strip(), "citations": citations,
                        "retrieval_score": ranked[0][0], "refused": False,
                        "source": res.get("source", "gemini")}
        if n_user_candidates and not reference_only:
            disclosure += (f"Câu trả lời tính cả {n_user_candidates} đánh giá do "
                           "người dùng hệ thống viết cho chính sản phẩm này. ")
        return {"answer": disclosure + synthesize_answer(question, candidates, ranked),
                "citations": citations, "retrieval_score": ranked[0][0],
                "refused": False, "source": "internal"}
