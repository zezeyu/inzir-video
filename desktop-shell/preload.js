const { contextBridge } = require("electron");

// 预留给渲染进程的安全接口（当前版本仅暴露版本号）。
contextBridge.exposeInMainWorld("inzir", {
  version: "0.1.0",
  platform: process.platform,
});
