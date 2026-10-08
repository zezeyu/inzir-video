/**
 * 引知智影桌面壳（Electron 主进程）。
 *
 * 启动流程：
 * 1. 拉起本地接口层 `python -m client_api.main`（127.0.0.1:8765）；
 * 2. 轮询 /api/health 直到就绪；
 * 3. 打开窗口加载 desktop-web 构建产物（dist/index.html）。
 *
 * 开发模式：INZIR_DEV=1 时改为加载 vite dev（http://127.0.0.1:5173）。
 * 自动更新：electron-updater 骨架（仅打包后生效，更新源待配置）。
 */
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");
const { app, BrowserWindow } = require("electron");

const API_HEALTH = "http://127.0.0.1:8765/api/health";
const REPO_ROOT = path.join(__dirname, "..");
const DIST_INDEX = path.join(REPO_ROOT, "desktop-web", "dist", "index.html");

let apiProc = null;
let mainWin = null;

function findPython() {
  if (process.env.INZIR_PYTHON && fs.existsSync(process.env.INZIR_PYTHON)) {
    return process.env.INZIR_PYTHON;
  }
  const venvPy = path.join(REPO_ROOT, ".venv", "bin", "python");
  if (fs.existsSync(venvPy)) return venvPy;
  const venvPyWin = path.join(REPO_ROOT, ".venv", "Scripts", "python.exe");
  if (fs.existsSync(venvPyWin)) return venvPyWin;
  return "python3";
}

async function startApi() {
  // 端口上已有健康服务（例如开发实例）就直接复用，不重复拉起撞端口
  try {
    const res = await fetch(API_HEALTH);
    if (res.ok) {
      console.log("[shell] reusing existing client_api on :8765");
      return;
    }
  } catch {
    /* 没有现成服务，正常拉起 */
  }
  const python = findPython();
  console.log(`[shell] starting client_api with ${python}`);
  apiProc = spawn(python, ["-m", "client_api.main"], {
    cwd: REPO_ROOT,
    stdio: "ignore",
    windowsHide: true,
  });
  apiProc.on("error", (err) => {
    console.error("[shell] failed to start client_api:", err.message);
  });
  apiProc.on("exit", (code) => {
    console.log(`[shell] client_api exited with code ${code}`);
    apiProc = null;
  });
}

async function waitForApi(timeoutMs = 60000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(API_HEALTH);
      if (res.ok) return true;
    } catch {
      /* 还没起来，继续等 */
    }
    await new Promise((r) => setTimeout(r, 500));
  }
  return false;
}

function createWindow() {
  mainWin = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 1024,
    minHeight: 680,
    title: "引知智影",
    backgroundColor: "#F6F8FB",
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  if (process.env.INZIR_DEV === "1") {
    mainWin.loadURL("http://127.0.0.1:5173");
    mainWin.webContents.openDevTools({ mode: "detach" });
  } else if (fs.existsSync(DIST_INDEX)) {
    mainWin.loadFile(DIST_INDEX);
  } else {
    mainWin.loadURL(
      "data:text/html,<h2 style='font-family:sans-serif'>找不到界面文件，请先在 desktop-web 里跑 npm run build</h2>",
    );
  }

  mainWin.on("closed", () => {
    mainWin = null;
  });
}

function setupAutoUpdate() {
  // 自动更新骨架：仅在打包后的应用里生效；更新源（publish）待后续配置。
  if (!app.isPackaged) return;
  try {
    const { autoUpdater } = require("electron-updater");
    autoUpdater.on("error", (err) =>
      console.error("[shell] auto-update error:", err.message),
    );
    autoUpdater.checkForUpdatesAndNotify().catch((err) => {
      console.error("[shell] update check failed:", err.message);
    });
  } catch (err) {
    console.error("[shell] auto-updater unavailable:", err.message);
  }
}

app.whenReady().then(async () => {
  await startApi();
  const ok = await waitForApi();
  if (!ok) {
    console.error("[shell] client_api did not become ready in time");
  }
  createWindow();
  setupAutoUpdate();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  // 点红叉/关窗口就彻底退出：macOS 默认关窗口不退出应用，会导致接口进程
  // 残留，下次 npm start 复用老进程（"拉了新代码却跑着旧后端"）。桌面工具
  // 不需要常驻行为，关窗口即退出最符合预期。
  app.quit();
});

app.on("before-quit", () => {
  if (apiProc) {
    try {
      apiProc.kill();
    } catch {
      /* 忽略 */
    }
    apiProc = null;
  }
});
