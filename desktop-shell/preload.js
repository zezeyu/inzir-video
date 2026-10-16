const { contextBridge, ipcRenderer } = require("electron");

// 预留给渲染进程的安全接口（当前版本仅暴露版本号）。
contextBridge.exposeInMainWorld("inzir", {
  version: "0.1.0",
  platform: process.platform,
  // 外链：系统默认浏览器打开
  shell: {
    openExternal: (url) => ipcRenderer.invoke("shell:open-external", url),
  },
  // S6a：发布账号真登录（走主进程 BrowserWindow + session cookie 判定）
  publish: {
    // 打开平台登录弹窗，用户扫码；resolve {ok, cookieFile?, error?}
    openLogin: (platform) => ipcRenderer.invoke("publish:open-login", platform),
    // 查询某平台是否已有可用登录态；resolve {ok, connected, error?}
    checkLogin: (platform) => ipcRenderer.invoke("publish:check-login", platform),
  },
});
