// Dữ liệu mẫu của MSA Store (minh hoạ giao diện, không phải catalog thật).
export const CATEGORIES = ["Tất cả", "Giày dép", "Quần áo", "Mũ nón", "Phụ kiện"];

// Chính sách chung của cửa hàng demo (khớp các cam kết trên banner).
export const STORE_POLICY = {
  returns: "Đổi trả miễn phí trong 30 ngày nếu sản phẩm còn tem, chưa qua sử dụng.",
  shipping: "Giao nhanh 2 giờ nội thành, 2–4 ngày toàn quốc.",
};

// 8 sản phẩm mẫu. query: câu tìm kiếm tiếng Việt dùng khi hỏi API "tìm mẫu tương tự".
export const PRODUCTS = [
  {
    id: 1, name: "Giày sneaker trắng Urban Run", category: "Giày dép", price: 890000, oldPrice: 1150000, rating: 4.8, reviews: 312,
    art: "sneaker", tint: "#e0f2f1", tag: "Bán chạy", stock: 24, query: "giày sneaker trắng",
    desc: "Sneaker cổ thấp màu trắng, đế cao su êm, phù hợp đi bộ hằng ngày và phối đồ đơn giản.",
    sizes: ["36", "37", "38", "39", "40", "41", "42", "43"], warranty: "Bảo hành keo đế 6 tháng.",
    specs: [["Chất liệu", "Da tổng hợp, lót vải lưới"], ["Đế", "Cao su đúc, dày 3 cm"], ["Màu", "Trắng phối xanh ngọc"], ["Trọng lượng", "≈ 320 g/chiếc (size 40)"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 2, name: "Áo thun cotton basic Oversize", category: "Quần áo", price: 249000, rating: 4.6, reviews: 528,
    art: "tshirt", tint: "#fef3c7", stock: 120, query: "áo thun trắng basic",
    desc: "Áo thun form rộng, vải cotton dày dặn, thấm hút tốt, không xù sau nhiều lần giặt.",
    sizes: ["S", "M", "L", "XL"], warranty: "Đổi size miễn phí trong 30 ngày.",
    specs: [["Chất liệu", "100% cotton 250 gsm"], ["Form", "Oversize, vai rơi"], ["Màu", "Trắng"], ["Giặt", "Máy, nước dưới 40°C"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 3, name: "Áo khoác denim Classic Wash", category: "Quần áo", price: 690000, rating: 4.7, reviews: 146,
    art: "jacket", tint: "#e0e7ff", tag: "Mới", stock: 8, query: "áo khoác jean xanh",
    desc: "Áo khoác jean wash xanh cổ điển, cúc kim loại, hai túi ngực, mặc được quanh năm.",
    sizes: ["S", "M", "L", "XL"], warranty: "Bảo hành đường may, cúc 3 tháng.",
    specs: [["Chất liệu", "Denim cotton 12 oz"], ["Form", "Regular"], ["Màu", "Xanh wash"], ["Túi", "2 túi ngực, 2 túi hông"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 4, name: "Mũ lưỡi trai kaki Everyday", category: "Mũ nón", price: 189000, rating: 4.5, reviews: 97,
    art: "cap", tint: "#ccfbf1", stock: 56, query: "mũ lưỡi trai",
    desc: "Mũ lưỡi trai vải kaki, khoá điều chỉnh phía sau, lưỡi cong che nắng tốt.",
    sizes: ["Một cỡ (vòng đầu 54–60 cm)"], warranty: "Đổi trả 30 ngày nếu lỗi sản xuất.",
    specs: [["Chất liệu", "Kaki cotton"], ["Vòng đầu", "54–60 cm, khoá kim loại"], ["Màu", "Xanh rêu"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 5, name: "Túi xách da mini Saddle", category: "Phụ kiện", price: 1290000, oldPrice: 1490000, rating: 4.9, reviews: 84,
    art: "handbag", tint: "#ffedd5", stock: 3, query: "túi xách da nữ màu nâu",
    desc: "Túi xách dáng yên ngựa, da bò thật, quai cầm và dây đeo chéo tháo rời.",
    sizes: ["22 × 16 × 8 cm"], warranty: "Bảo hành khoá kéo, quai 12 tháng.",
    specs: [["Chất liệu", "Da bò thật"], ["Kích thước", "22 × 16 × 8 cm"], ["Màu", "Nâu cognac"], ["Ngăn", "1 ngăn chính, 1 ngăn khoá kéo"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 6, name: "Kính mát gọng vuông UV400", category: "Phụ kiện", price: 359000, rating: 4.4, reviews: 203,
    art: "sunglasses", tint: "#f1f5f9", stock: 0, query: "kính mát đen",
    desc: "Kính mát gọng vuông, tròng chống tia UV400, kèm hộp cứng và khăn lau.",
    sizes: ["Gọng 140 mm"], warranty: "Bảo hành gọng 6 tháng.",
    specs: [["Tròng", "Polycarbonate, UV400"], ["Gọng", "Nhựa acetate, rộng 140 mm"], ["Màu", "Đen"], ["Phụ kiện", "Hộp cứng, khăn lau"], ["Xuất xứ", "Trung Quốc"]],
  },
  {
    id: 7, name: "Balo canvas chống nước Trek", category: "Phụ kiện", price: 549000, rating: 4.7, reviews: 265,
    art: "backpack", tint: "#dcfce7", stock: 31, query: "balo",
    desc: "Balo canvas phủ chống nước, ngăn laptop 15.6 inch, quai đeo đệm êm.",
    sizes: ["45 × 30 × 14 cm (22 L)"], warranty: "Bảo hành khoá kéo 12 tháng.",
    specs: [["Chất liệu", "Canvas phủ PU chống nước"], ["Dung tích", "22 L"], ["Ngăn laptop", "Tối đa 15.6 inch"], ["Màu", "Xanh ngọc"], ["Xuất xứ", "Việt Nam"]],
  },
  {
    id: 8, name: "Giày chạy bộ AirFlex đen", category: "Giày dép", price: 1090000, rating: 4.6, reviews: 177,
    art: "runner", tint: "#e2e8f0", tag: "Mới", stock: 15, query: "giày thể thao đen",
    desc: "Giày chạy bộ thân dệt thoáng khí, đế foam đàn hồi, đế ngoài chống trơn.",
    sizes: ["38", "39", "40", "41", "42", "43", "44"], warranty: "Bảo hành keo đế 6 tháng.",
    specs: [["Chất liệu", "Vải dệt knit"], ["Đế", "Foam EVA + cao su"], ["Màu", "Đen phối xanh"], ["Trọng lượng", "≈ 260 g/chiếc (size 41)"], ["Xuất xứ", "Việt Nam"]],
  },
];

// Định dạng tiền VNĐ: 1.250.000đ
export const vnd = (n) => `${Math.round(n).toLocaleString("vi-VN")}đ`;

export function stockLabel(stock) {
  if (stock == null) return { text: "Chưa có dữ liệu tồn kho", tone: "slate" };
  if (stock <= 0) return { text: "Tạm hết hàng", tone: "red" };
  if (stock <= 5) return { text: `Sắp hết – còn ${stock} sản phẩm`, tone: "amber" };
  return { text: `Còn hàng (${stock} sản phẩm)`, tone: "green" };
}
