import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the engine runs on KIMILM_ENGINE_PORT (scripts/dev.mjs) and Vite proxies /api to it.
const enginePort = process.env.KIMILM_ENGINE_PORT || "8765";

export default defineConfig({
  plugins: [react()],
  base: "./",
  // cssMinify off: Vite's CSS minifier (lightningcss) needs a native add-on that npm sometimes fails to install
  // on Windows; the stylesheet is ~25 KB, so minifying it gains nothing in a desktop app.
  build: { outDir: "dist", emptyOutDir: true, chunkSizeWarningLimit: 2000, cssMinify: false },
  server: {
    port: 5173,
    strictPort: true,
    fs: { allow: [".."] },                    // 2.66.0: the face is drawn by engine/kimilm/faces/face.js
    proxy: { "/api": { target: `http://127.0.0.1:${enginePort}`, changeOrigin: true, ws: true },
             "/appframe": { target: `http://127.0.0.1:${enginePort}`, changeOrigin: false } },   // 2.34.0: apps' frames
  },
});
