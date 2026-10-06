import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// 开发期：/api、/media、(/fonts) 反代到本地 admin_api
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/api": { target: "http://127.0.0.1:8010", changeOrigin: true },
      "/media": { target: "http://127.0.0.1:8010", changeOrigin: true },
      "/fonts": { target: "http://127.0.0.1:8010", changeOrigin: true },
    },
  },
  build: {
    // 首屏 chunk gzip ≤ 300KB（DEV 6.1）：路由级懒加载让 antd 组件按页拆分
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ["react", "react-dom", "react-router-dom", "@tanstack/react-query"],
        },
      },
    },
  },
});
