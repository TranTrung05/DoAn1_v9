import fs from "node:fs";
import path from "node:path";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

// API FastAPI của MSA (uvicorn msa.api.main:app --port 8000) và thư mục ảnh sản phẩm.
const MSA_API = process.env.MSA_API_URL || "http://127.0.0.1:8000";
const MEDIA_DIR = path.resolve(
  process.env.MSA_MEDIA_DIR || "../MSA/MSA_DoAn1_HoanChinh/runtime/shared_data"
);
const TYPES = { ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp" };

// /media/<đường dẫn ảnh trong item.image> -> file ảnh trong MEDIA_DIR (chỉ ảnh, không ra ngoài thư mục).
function msaMedia() {
  return {
    name: "msa-media",
    configureServer(server) {
      server.middlewares.use("/media", (req, res, next) => {
        const rel = decodeURIComponent((req.url || "").split("?")[0]).replace(/^\/+/, "");
        const file = path.resolve(MEDIA_DIR, rel);
        const type = TYPES[path.extname(file).toLowerCase()];
        if (!type || !file.startsWith(MEDIA_DIR + path.sep) || !fs.existsSync(file)) return next();
        res.setHeader("Content-Type", type);
        res.setHeader("Cache-Control", "public, max-age=3600");
        fs.createReadStream(file).pipe(res);
      });
    },
  };
}

export default defineConfig({
  plugins: [react(), tailwindcss(), msaMedia()],
  server: {
    port: 5173,
    host: "127.0.0.1",
    proxy: {
      "/api": { target: MSA_API, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") },
    },
  },
});
