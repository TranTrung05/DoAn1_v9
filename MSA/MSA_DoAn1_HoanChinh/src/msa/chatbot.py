# repo: src/msa/chatbot.py
"""Chatbot MSA một ô chat (v7): một cửa vào duy nhất, lớp hiểu ngôn ngữ (msa.nlu)
chấm điểm ý định nhiều tín hiệu và trích khe thông tin để định tuyến theo ngữ cảnh.

Kiến trúc: tái dùng Router luật + điểm số của Trung (msa.agent.router, chạy được khi
Gemini mock, không phụ thuộc key thật) và bộ nhớ phiên (msa.agent.session_memory),
bổ sung lớp điều phối nối 4 công cụ v5:
  - có ảnh đính kèm            -> tìm bằng ảnh DINOv2-S/FAISS (ngưỡng τ_v, chặn ảnh trắng/nhiễu)
  - hỏi tìm/mua theo mô tả     -> tìm bằng chữ (không dấu + đồng nghĩa)
  - hỏi chất lượng/đánh giá    -> hỏi đáp grounded kèm trích dẫn, nhớ sản phẩm đang nói tới
  - hỏi so sánh/tốt nhất       -> so sánh đánh giá (nhãn tham chiếu, tin cậy trần 0,35)
  - ngoài phạm vi              -> từ chối lịch sự; mơ hồ -> hỏi lại kèm lựa chọn bấm được

Công cụ được tiêm vào (dependency injection) để UI Streamlit, API và test dùng chung
một core; module này không tự nạp model/dữ liệu nặng.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Any, Callable

from msa.agent.router import Router
from msa.agent.session_memory import resolve_compare_refs, resolve_product_ref
from msa.textnorm import normalize

# Lựa chọn bấm được khi cần làm rõ / gợi ý mở đầu (value = câu gửi lại vào chat)
SUGGESTIONS = [
    {"label": "Tìm giày sneaker đen đi bộ", "value": "Tìm giày sneaker đen đi bộ"},
    {"label": "Tìm áo thun trắng nữ (gõ không dấu)", "value": "ao thun trang nu"},
    {"label": "Giày đi bộ nhiều, êm chân, bền — cái nào tốt nhất?",
     "value": "Giày đi bộ nhiều, êm chân, bền thì cái nào tốt nhất?"},
    {"label": "Gửi ảnh để tìm mẫu giống", "value": "__sample_image__"},
]

CLARIFY_OPTIONS = [
    {"label": "Tìm sản phẩm theo mô tả", "value": "Tìm giày sneaker đen đi bộ"},
    {"label": "So sánh chọn cái tốt nhất", "value": "Giày đi bộ nhiều, êm chân, bền thì cái nào tốt nhất?"},
    {"label": "Gửi ảnh tìm mẫu giống", "value": "__sample_image__"},
]

_BEST_RE = re.compile(
    r"(tot|phu hop|dang mua|nen mua|nen chon|re|ben|em|dep) nhat|chon giup|goi y (cai|doi|mau) (tot|phu hop)"
    r"|nen (mua|chon|lay) (cai|doi|chiec|mau) nao|(cai|doi|chiec|mau) nao (tot|ben|em|dang mua|phu hop)")
_PRICE_RE = re.compile(r"\bgia\b|bao nhieu (tien|dong)|duoi \d|tren \d|\d+\s*(k|nghin|trieu)\b")
_GREET_RE = re.compile(r"^(xin )?chao\b|^hi\b|^hello|^alo\b|cam on|tam biet")

# Lời khuyên thời trang chung (phối đồ, giặt giũ, mặc gì): không có trong dữ liệu
# sản phẩm nên chuyển Gemini. Chỉ dùng khi có công cụ converse.
_ADVICE_RE = re.compile(
    r"\bphoi do\b|\bphoi (mau|voi)\b|\bcach (giat|ui|la|bao quan|phoi|tay)\b"
    r"|\b(nen )?mac gi\b|\bnen mac (mau|do|kieu) (gi|nao)\b")

# Trò chuyện xã giao mà NLU dễ sửa chính tả thành từ thời trang ("khoẻ" -> "khoác").
_SMALLTALK_RE = re.compile(
    r"\b(ban|shop|m|may) (co )?khoe khong\b|^khoe khong\b|\bke (cho \w+ )?(mot |1 )?(cau )?chuyen\b"
    r"|\b(minh|toi|hom nay) (thay )?(buon|vui|met|chan)( qua)?$")


@dataclass
class ChatTools:
    """4 công cụ v5 tiêm vào core chatbot.

    - search_text(query) -> (items, notes) | {"items":..., "notes":...}
    - visual(image_bytes) -> {"items":..., "no_match": bool, "answer": str}
    - qa(question, product_id) -> {"answer":..., "citations":[...], ...}
    - product(product_id) -> dict sản phẩm (title, reviews...) hoặc None
    - compare(products, needs) -> kết quả compare_reviews (mặc định dùng review_compare)
    """
    search_text: Callable[[str], Any]
    visual: Callable[[bytes], dict]
    qa: Callable[[str, str], dict]
    product: Callable[[str], dict | None]
    compare: Callable[[list[dict], str | None], dict] | None = None
    has_reviews: Callable[[str], bool] | None = None  # ưu tiên ứng viên so sánh có đánh giá
    relevance: Callable[[str], float] | None = None  # giống ngữ nghĩa truy vấn–catalog cho NLU
    # v14: thông tin danh mục thật cho ý định info: {"total": int,
    # "categories": [(nhãn, số lượng), ...]} — tiêm từ giao diện theo catalog
    # đang chạy; không có thì trả lời nhóm hàng chung, không bịa số.
    catalog_info: Callable[[], dict] | None = None
    # Trò chuyện chung/ngoài phạm vi qua Gemini: converse(text) -> {"answer", "source"}
    # hoặc None khi Gemini lỗi/hết quota. Không tiêm thì giữ câu trả lời viết sẵn.
    converse: Callable[[str], dict | None] | None = None


class Chatbot:
    """handle(text, image_bytes, session) -> dict trả lời hiển thị trong bong bóng chat.

    session (dict, bị cập nhật tại chỗ): current_product_id, last_results,
    last_query, clarify_count — ngữ cảnh để câu tiếp nối không cần nhắc lại tên.
    """

    def __init__(self, tools: ChatTools, router: Router | None = None):
        self.tools = tools
        self.router = router or Router()
        if tools.compare is None:
            from msa.review_compare import compare_reviews
            tools.compare = lambda products, needs=None: compare_reviews(products, needs=needs)

    # ------------------------------------------------------------------ vào
    def handle(self, text: str | None = None, image: bytes | None = None,
               session: dict | None = None) -> dict:
        t0 = time.perf_counter()
        session = session if session is not None else {}
        text = (text or "").strip()
        norm = normalize(text)
        resp: dict[str, Any] = {"route": "clarify", "answer": "", "items": [],
                                "citations": [], "compare": None, "options": [],
                                "notes": [], "product_id": None, "confidence": 0.0}

        if image:
            self._visual(image, text, session, resp)
        elif not norm:
            resp.update(route="clarify",
                        answer="Bạn nhắn mô tả sản phẩm, hỏi về một sản phẩm, hoặc đính kèm ảnh để mình tìm mẫu giống nhé.",
                        options=SUGGESTIONS)
        elif _GREET_RE.search(norm) and len(norm.split()) <= 8:
            resp.update(route="chitchat", confidence=0.9,
                        answer=("Chào bạn, mình là trợ lý mua sắm MSA. Bạn cứ nhắn tự nhiên: "
                                "mô tả sản phẩm muốn tìm, đính kèm ảnh để tìm mẫu giống, hỏi chất lượng "
                                "một sản phẩm, hoặc nhờ so sánh chọn cái tốt nhất theo nhu cầu."),
                        options=SUGGESTIONS)
            self._converse(text, resp)
        elif self.tools.converse is not None and _SMALLTALK_RE.search(norm):
            resp.update(route="chitchat", confidence=0.8,
                        answer="Mình luôn sẵn sàng giúp bạn chọn đồ. Bạn đang tìm món gì?",
                        options=SUGGESTIONS)
            self._converse(text, resp)
        elif self.tools.converse is not None and _ADVICE_RE.search(norm) \
                and not _BEST_RE.search(norm):
            resp.update(route="advice", confidence=0.8,
                        answer=("Câu này cần lời khuyên chung, mình chưa có trong dữ liệu sản phẩm. "
                                "Bạn mô tả món đồ muốn tìm, mình tìm trong cửa hàng nhé."),
                        options=SUGGESTIONS[:2])
            self._converse(text, resp)
        else:
            self._route_text(text, norm, session, resp)

        resp["latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        return resp

    def _converse(self, text: str, resp: dict) -> bool:
        """Thay câu viết sẵn trong resp bằng câu trả lời Gemini; lỗi thì giữ nguyên."""
        if self.tools.converse is None:
            return False
        try:
            out = self.tools.converse(text)
        except Exception:  # noqa: BLE001 - Gemini hỏng không được sập chat
            out = None
        if not out or not out.get("answer"):
            resp["notes"].append("Gemini đang bận hoặc hết lượt nên mình trả lời theo mẫu có sẵn.")
            return False
        resp.update(answer=out["answer"], source=out.get("source", "gemini"), options=[])
        return True

    # ------------------------------------------------------------- định tuyến
    def _route_text(self, text: str, norm: str, session: dict, resp: dict) -> None:
        """Định tuyến qua lớp hiểu ngôn ngữ (msa.nlu): ý định được chấm điểm
        từ mẫu câu + khe thông tin + ngữ cảnh + giống ngữ nghĩa catalog +
        Router luật cũ (một tín hiệu). Câu vòng vo/thiếu chủ ngữ/không dấu/
        sai chính tả nhẹ vẫn hiểu được; chỉ hỏi lại khi không đủ căn cứ."""
        from msa.nlu import analyze
        rr = self.router.route_obj(text, None, session)
        semantic = None
        if self.tools.relevance is not None:
            try:
                semantic = float(self.tools.relevance(text))
            except Exception:  # noqa: BLE001 - tín hiệu phụ hỏng không được sập chat
                semantic = None
        analysis = analyze(text, session=session, semantic_score=semantic,
                           router_route=rr.route, router_confidence=rr.confidence)
        route = analysis.intent
        # Router cũ thấy là trò chuyện/ngoài phạm vi mà NLU chưa đủ căn cứ:
        # có Gemini thì để Gemini đáp, thay vì hỏi lại "chưa rõ ý bạn".
        if (route == "clarify" or (route == "search" and not analysis.slots.filled())) \
                and self.tools.converse is not None \
                and rr.route in ("gemini_chitchat", "gemini_ood"):
            route = "chitchat" if rr.route == "gemini_chitchat" else "ood"
        resp["confidence"] = analysis.confidence
        resp["nlu"] = {"intent": route, "scores": analysis.scores,
                       "slots": {k: v for k, v in analysis.slots.__dict__.items() if v},
                       "explanation": analysis.explanation,
                       "signals": analysis.signals}
        if analysis.explanation and route in ("search", "compare"):
            resp["notes"].append(analysis.explanation)

        if route == "info":
            self._info(norm, resp)
        elif route == "about":
            resp.update(route="about", answer=(
                "Mình là MSA — trợ lý mua sắm thời trang đa phương thức, sản phẩm "
                "Đồ án 1 của nhóm 5 sinh viên: Trung (nhóm trưởng), Tuấn Đạt, "
                "Chiến, Khoa và Hoàng. Mình giúp tìm sản phẩm thời trang theo mô "
                "tả hoặc ảnh, trả lời chất lượng theo đánh giá thật kèm trích "
                "dẫn, và so sánh chọn sản phẩm phù hợp nhất theo nhu cầu."),
                options=SUGGESTIONS)
        elif route == "out_of_catalog":
            label = analysis.slots.out_of_catalog or "nhóm hàng đó"
            nearest = analysis.slots.nearest_category
            answer = (f"Catalog thời trang của mình hiện chưa có {label} nên mình "
                      "không trả sản phẩm khác loại thay thế. "
                      + (f"Nhóm gần nhất mình có là {nearest} — bạn muốn mình "
                         f"tìm {nearest} không?" if nearest else
                         "Mình có quần áo, giày dép, mũ nón và phụ kiện thời "
                         "trang; bạn mô tả một món trong các nhóm này nhé."))
            resp.update(route="out_of_catalog", answer=answer,
                        options=([{"label": f"Tìm {nearest}",
                                   "value": f"tìm {nearest}"}] + SUGGESTIONS[:2])
                        if nearest else SUGGESTIONS)
        elif route == "search":
            self._search(text, session, resp)
        elif route == "qa":
            self._qa(text, session, resp)
        elif route == "compare":
            self._compare(text, norm, session, resp)
        elif route == "visual":
            resp.update(route="clarify",
                        answer=("Bạn đính kèm ảnh bằng nút kẹp giấy trong ô chat nhé, "
                                "mình tìm sản phẩm giống ảnh nhất cho bạn."),
                        options=CLARIFY_OPTIONS)
            return
        elif route == "chitchat":
            resp.update(route="chitchat",
                        answer=("Chào bạn, mình là trợ lý mua sắm MSA. Bạn cứ nhắn tự nhiên: "
                                "mô tả sản phẩm muốn tìm, đính kèm ảnh để tìm mẫu giống, hỏi chất lượng "
                                "một sản phẩm, hoặc nhờ so sánh chọn cái tốt nhất theo nhu cầu."),
                        options=SUGGESTIONS)
            self._converse(text, resp)
        elif route == "ood":
            # Ngoài phạm vi: từ chối lịch sự, không bịa (kể cả khi Gemini mock).
            resp.update(route="ood",
                        answer=("Câu này ngoài phạm vi mua sắm thời trang của mình rồi. Mình giúp được: "
                                "tìm sản phẩm theo mô tả hoặc ảnh, hỏi chất lượng/đánh giá một sản phẩm, "
                                "và so sánh chọn sản phẩm tốt nhất theo nhu cầu."),
                        options=SUGGESTIONS)
            self._converse(text, resp)
        else:  # clarify: thật sự không đủ căn cứ mới hỏi lại
            session["clarify_count"] = int(session.get("clarify_count", 0)) + 1
            resp.update(route="clarify",
                        answer="Mình chưa rõ ý bạn. Bạn muốn mình làm việc nào dưới đây?",
                        options=CLARIFY_OPTIONS)
            return
        session["clarify_count"] = 0

    def _info(self, norm: str, resp: dict) -> None:
        """Ý định thông tin hệ thống (v14): danh mục thật kèm số lượng, giá,
        cách dùng — không trả thẻ sản phẩm ngẫu nhiên."""
        info = {}
        if self.tools.catalog_info is not None:
            try:
                info = self.tools.catalog_info() or {}
            except Exception:  # noqa: BLE001 - thiếu số thì trả lời chung
                info = {}
        cats = info.get("categories") or []
        total = info.get("total")
        if re.search(r"\bgia\b|bang gia", norm):
            answer = ("Catalog hiện chưa có dữ liệu giá/size nên mình không báo "
                      "giá được và không bịa giá. Bạn mô tả sản phẩm muốn tìm, "
                      "mình trả sản phẩm gần nhất kèm ghi chú nếu bạn nêu điều "
                      "kiện giá.")
        elif re.search(r"cach (dung|su dung)|huong dan|dung (the nao|ra sao|sao)", norm):
            answer = ("Cách dùng: cứ nhắn tự nhiên trong ô chat — mô tả sản phẩm "
                      "(gõ không dấu cũng được), đính kèm ảnh để tìm mẫu giống, "
                      "hỏi chất lượng một sản phẩm để mình trả lời theo đánh "
                      "giá kèm trích dẫn, hoặc nhờ so sánh chọn cái tốt nhất "
                      "theo nhu cầu. Thẻ sản phẩm có nút xem/viết đánh giá.")
        elif cats:
            listing = ", ".join(f"{label} ({n:,})".replace(",", ".")
                                for label, n in cats)
            answer = (f"Mình là trợ lý mua sắm thời trang. Catalog hiện có "
                      f"{total:,} sản phẩm".replace(",", ".")
                      + f" gồm: {listing}. Bạn muốn tìm nhóm nào, cứ mô tả "
                      "loại + màu + đối tượng, ví dụ 'áo thun trắng nữ' hoặc "
                      "'giày sneaker đen đi bộ'.")
        else:
            answer = ("Mình là trợ lý mua sắm thời trang: catalog có quần áo, "
                      "giày dép, mũ nón và phụ kiện thời trang. Bạn muốn tìm "
                      "nhóm nào, cứ mô tả loại + màu + đối tượng nhé.")
        resp.update(route="info", answer=answer, options=SUGGESTIONS)

    # ------------------------------------------------------------- 4 công cụ
    def _visual(self, image: bytes, text: str, session: dict, resp: dict) -> None:
        try:
            out = self.tools.visual(image, text) or {}
        except TypeError:
            out = self.tools.visual(image) or {}
        resp["notes"] = list(resp.get("notes") or []) + list(out.get("notes") or [])
        items = out.get("items") or []
        resp["route"] = "visual"
        resp["confidence"] = 0.95
        if out.get("no_match") or not items:
            resp["answer"] = out.get("answer") or (
                "Mình chưa thấy sản phẩm đủ giống ảnh này trong cửa hàng. "
                "Bạn mô tả bằng chữ (loại, màu, kiểu) giúp mình nhé.")
            resp["options"] = CLARIFY_OPTIONS[:2]
            return
        resp["items"] = items
        resp["answer"] = (f"Mình tìm được {len(items)} sản phẩm giống ảnh nhất. "
                          "Bạn hỏi tiếp 'cái thứ 2 chất lượng thế nào?' hoặc 'so sánh 3 cái đầu' cũng được.")
        session["last_results"] = [i["product_id"] for i in items]
        session["current_product_id"] = items[0]["product_id"]

    def _search(self, text: str, session: dict, resp: dict) -> None:
        out = self.tools.search_text(text)
        if isinstance(out, tuple):
            items, notes = out
        else:
            items, notes = out.get("items") or [], out.get("notes") or []
        resp.update(route="search", items=items,
                    notes=list(resp.get("notes") or []) + list(notes))
        if items:
            resp["answer"] = (f"Có {len(items)} sản phẩm khớp mô tả của bạn. "
                              "Hỏi tiếp về một cái cụ thể, ví dụ 'cái đầu tiên có bền không?', "
                              "hoặc 'cái nào tốt nhất?' để mình so sánh đánh giá.")
            session["last_results"] = [i["product_id"] for i in items]
            session["current_product_id"] = items[0]["product_id"]
            session["last_query"] = text
        else:
            resp["answer"] = ("Mình chưa tìm thấy sản phẩm khớp. Bạn thử mô tả ngắn hơn "
                              "(loại + màu + đối tượng), ví dụ 'áo thun trắng nữ'.")
            resp["options"] = CLARIFY_OPTIONS

    def _qa(self, text: str, session: dict, resp: dict) -> None:
        pid = (resolve_product_ref(text, session)
               or session.get("current_product_id"))
        if not pid:
            # Chưa có sản phẩm trong ngữ cảnh: tìm theo câu hỏi, trả lời về ứng viên đầu
            # và nói rõ đang nói về sản phẩm nào; không tìm thấy thì hỏi lại.
            out = self.tools.search_text(text)
            items = out[0] if isinstance(out, tuple) else (out.get("items") or [])
            if items:
                pid = items[0]["product_id"]
                session["last_results"] = [i["product_id"] for i in items]
            else:
                resp.update(route="clarify",
                            answer=("Bạn đang hỏi về sản phẩm nào ạ? Nhắn tên/mô tả sản phẩm "
                                    "(ví dụ 'giày sneaker đen') hoặc gửi ảnh, mình tìm rồi trả lời theo đánh giá thật."),
                            options=CLARIFY_OPTIONS)
                return
        prod = self.tools.product(pid) or {}
        out = self.tools.qa(text, pid) or {}
        resp.update(route="qa", product_id=pid,
                    answer=out.get("answer") or "Mình chưa có thông tin này trong đánh giá của sản phẩm.",
                    citations=out.get("citations") or [], source=out.get("source"))
        if prod.get("title"):
            resp["notes"].append(f"Đang nói về: {prod['title']} ({pid})")
        if _PRICE_RE.search(normalize(text)):
            resp["notes"].append("Catalog hiện chưa có dữ liệu giá/size nên mình không báo giá được.")
        session["current_product_id"] = pid

    def _compare(self, text: str, norm: str, session: dict, resp: dict) -> None:
        last = list(session.get("last_results") or [])
        ids = resolve_compare_refs(text, session)
        # Hỏi "tốt nhất" kèm nhu cầu cụ thể mà không trỏ vào kết quả cũ
        # ("3 cái đầu", "cái này") -> tìm ứng viên mới theo nhu cầu, không
        # lấy danh sách cũ không liên quan làm ứng viên.
        fresh_need = bool(_BEST_RE.search(norm)) and not re.search(
            r"\d\s*(cai|doi|chiec|mau)|cai (nay|kia|do|dau)|doi (nay|kia|do)|vua (tim|xem)|o tren", norm)
        if len(ids) < 2 and not fresh_need:
            # Ứng viên từ ngữ cảnh: kết quả vừa tìm, ưu tiên đánh giá thật.
            ids = self._rank_candidates(last)[:3]
        if len(ids) < 2:
            # Chưa có ngữ cảnh: tự tìm ứng viên theo nhu cầu, bỏ cụm so sánh
            # ("cái nào tốt nhất") khỏi truy vấn để tìm chữ không bị nhiễu.
            query = re.sub(r"(thi )?(cai|doi|chiec|mau) nao (tot|phu hop|dang mua|ben|em) nhat"
                           r"|so sanh|tot nhat|phu hop nhat|nen (mua|chon) (cai|doi|mau) nao",
                           " ", norm).strip(" ,?")
            out = self.tools.search_text(query or text)
            items = out[0] if isinstance(out, tuple) else (out.get("items") or [])
            found = [i["product_id"] for i in items]
            ids = self._rank_candidates(found)[:3]
            if found:
                session["last_results"] = found
            if len(ids) < 2 and last:
                ids = self._rank_candidates(last)[:3]
        products = [p for p in (self.tools.product(pid) for pid in ids) if p]
        if len(products) < 2:
            resp.update(route="clarify",
                        answer=("Mình cần ít nhất 2 sản phẩm để so sánh. Bạn mô tả nhu cầu "
                                "(ví dụ 'giày đi bộ nhiều êm chân') mình tìm ứng viên rồi so sánh luôn."),
                        options=CLARIFY_OPTIONS)
            return
        result = self.tools.compare(products, text)
        resp.update(route="compare", compare=result,
                    answer=result.get("conclusion") or "Đã so sánh xong các sản phẩm dưới đây.",
                    items=[{"product_id": p["product_id"], "title": p.get("title")}
                           for p in result.get("products", [])])
        if any(p.get("n_reference_reviews") and not p.get("n_own_reviews")
               for p in result.get("products", [])):
            resp["notes"].append(
                "Sản phẩm ghi 'đánh giá tham chiếu cùng loại' là đánh giá thật của sản phẩm "
                "cùng nhóm hàng từ nguồn công khai, không phải của chính sản phẩm; "
                "độ tin cậy của chúng bị giới hạn tối đa 0,35.")
        session["current_product_id"] = ids[0]

    def _rank_candidates(self, ids: list[str]) -> list[str]:
        if not self.tools.has_reviews:
            return list(ids)
        return sorted(ids, key=lambda pid: not self.tools.has_reviews(pid))
