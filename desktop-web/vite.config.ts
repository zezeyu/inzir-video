import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  // Electron 壳用 file:// 协议加载 dist，资源必须用相对路径，否则 JS/CSS 404 白屏
  base: "./",
  server: {
    port: 5173,
    strictPort: true,
  },
});
