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
const { app, BrowserWindow, dialog, ipcMain, session, shell } = require("electron");
const { isCompatibleHealth } = require("./apiCompat");

const API_HEALTH = "http://127.0.0.1:8765/api/health";
const REPO_ROOT = path.join(__dirname, "..");
const DIST_INDEX = path.join(REPO_ROOT, "desktop-web", "dist", "index.html");

// S6a：各平台创作者登录页 + 登录态判定 cookie
const PUBLISH_LOGIN_PAGES = {
  xiaohongshu: {
    url: "https://creator.xiaohongshu.com/login",
    // 小红书登录态：a1 / web_session 等
    loginCookieNames: ["a1", "web_session"],
    domain: ".xiaohongshu.com",
    // 创作者中心右上角昵称
    nicknameJs: `(() => {
      const els = document.querySelectorAll('.user-name, .nickname, [class*="userName"], [class*="nickName"]');
      for (const el of els) { const t = el.textContent.trim(); if (t) return t; }
      return "";
    })()`,
  },
  douyin: {
    url: "https://creator.douyin.com/",
    loginCookieNames: ["sessionid", "sessionid_ss"],
    domain: ".douyin.com",
    nicknameJs: `(() => {
      const els = document.querySelectorAll('[data-e2e="user-name"], .semi-avatar + div, [class*="nickname"], [class*="user-name"]');
      for (const el of els) { const t = el.textContent.trim(); if (t && t.length < 30) return t; }
      return "";
    })()`,
  },
  kuaishou: {
    url: "https://cp.kuaishou.com/",
    loginCookieNames: ["kuaishou.api_st", "did"],
    domain: ".kuaishou.com",
    nicknameJs: `(() => {
      const els = document.querySelectorAll('.user-name, .nickname, [class*="userName"]');
      for (const el of els) { const t = el.textContent.trim(); if (t) return t; }
      return "";
    })()`,
  },
};


// cookie 存应用数据目录，格式照抄 sau 的 Playwright storage_state
function getPublishCookieDir() {
  const dir = path.join(app.getPath("userData"), "publish_cookies");
  if (!fs.existsSync(dir)) fs.mkdirSync(dir, { recursive: true });
  return dir;
}

let apiProc = null;
let mainWin = null;
class IncompatibleApiError extends Error {}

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
  // 仅复用接口契约相同的进程；旧版本留给用户自行关闭，避免误伤正在运行的任务。
  try {
    const res = await fetch(API_HEALTH, { signal: AbortSignal.timeout(3000) });
    if (res.ok) {
      const body = await res.json().catch(() => null);
      if (!isCompatibleHealth(body)) {
        throw new IncompatibleApiError("本机还有旧版引知智影在运行。请先退出旧版，再重新打开软件。");
      }
      console.log("[shell] reusing compatible client_api on :8765");
      return;
    }
  } catch (err) {
    if (err instanceof IncompatibleApiError) throw err;
    // 没有现成服务，正常拉起。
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
      const res = await fetch(API_HEALTH, { signal: AbortSignal.timeout(3000) });
      if (res.ok) {
        const body = await res.json().catch(() => null);
        if (isCompatibleHealth(body)) return true;
        throw new IncompatibleApiError("本机服务与当前界面版本不一致。请退出旧版引知智影后重试。");
      }
    } catch (err) {
      if (err instanceof IncompatibleApiError) throw err;
      // 还没起来，继续等。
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
  try {
    await startApi();
    const ok = await waitForApi();
    if (!ok) throw new Error("制作服务未能启动，请关闭软件后重试。");
    createWindow();
    setupAutoUpdate();
  } catch (err) {
    console.error("[shell] client_api startup failed:", err);
    dialog.showErrorBox("暂时无法打开引知智影", err instanceof Error ? err.message : "请关闭软件后重试。");
    app.quit();
    return;
  }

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

// ============ S6a：发布账号真登录（IPC） ============
// renderer: window.inzir.publish.openLogin(platform) -> Promise<{ok, nickname?, error?}>
// 登录成功判定 = 指定 domain 下出现登录态 cookie；3 分钟超时关窗。
ipcMain.handle("publish:open-login", async (_event, platform) => {
  const cfg = PUBLISH_LOGIN_PAGES[platform];
  if (!cfg) return { ok: false, error: `未知平台: ${platform}` };

  const partition = `persist:publish-${platform}`;
  const ses = session.fromPartition(partition);

  const loginWin = new BrowserWindow({
    width: 1100,
    height: 800,
    title: `连接${platform}账号 - 扫码登录`,
    webPreferences: {
      session: ses,
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  // 关窗即结束等待，不挂死
  let settled = false;
  const finish = (result) => {
    if (settled) return;
    settled = true;
    try { if (!loginWin.isDestroyed()) loginWin.close(); } catch {}
    return result;
  };
  loginWin.on("closed", () => {
    if (!settled) {
      settled = true;
      // 关窗时若还没判定，按未登录处理（由轮询的 reject 兜底）
    }
  });

  await loginWin.loadURL(cfg.url);

  const deadline = Date.now() + 3 * 60 * 1000;
  try {
    while (Date.now() < deadline) {
      if (loginWin.isDestroyed()) {
        return { ok: false, error: "用户关闭了登录窗口" };
      }
      const cookies = await ses.cookies.get({ domain: cfg.domain });
      const hit = cookies.find(
        (c) => cfg.loginCookieNames.includes(c.name) && c.value,
      );
      if (hit) {
        // 抓到登录态：按 sau 的 Playwright storage_state 格式存盘
        const allCookies = await ses.cookies.get({});
        const storageState = {
          cookies: allCookies.map((c) => ({
            name: c.name,
            value: c.value,
            domain: c.domain,
            path: c.path,
            expires: c.expirationDate ?? -1,
            httpOnly: c.httpOnly,
            secure: c.secure,
            sameSite: c.sameSite === "no_restriction" ? "None"
              : c.sameSite === "lax" ? "Lax"
              : c.sameSite === "strict" ? "Strict" : "Lax",
          })),
          origins: [],
        };
        const cookieFile = path.join(
          getPublishCookieDir(), `${platform}_default.json`,
        );
        fs.writeFileSync(cookieFile, JSON.stringify(storageState, null, 2));
        // 尝试从页面抓昵称（best-effort，失败则空）
        let nickname = "";
        try {
          if (cfg.nicknameJs && !loginWin.isDestroyed()) {
            nickname = String(await loginWin.webContents.executeJavaScript(cfg.nicknameJs, true) || "").trim().slice(0, 30);
          }
        } catch {}
        return finish({ ok: true, cookieFile, nickname });
      }
      await new Promise((r) => setTimeout(r, 1500));
    }
    return finish({ ok: false, error: "3分钟内未完成扫码登录，已关闭窗口" });
  } catch (err) {
    return finish({ ok: false, error: `登录过程异常: ${err.message}` });
  }
});

// renderer 查询某平台是否已有可用登录态（读存盘 cookie 里有没有登录态字段）
ipcMain.handle("publish:check-login", async (_event, platform) => {
  const cfg = PUBLISH_LOGIN_PAGES[platform];
  if (!cfg) return { ok: false, connected: false, error: `未知平台: ${platform}` };
  const cookieFile = path.join(
    getPublishCookieDir(), `${platform}_default.json`,
  );
  if (!fs.existsSync(cookieFile)) {
    return { ok: true, connected: false };
  }
  try {
    const state = JSON.parse(fs.readFileSync(cookieFile, "utf8"));
    const cookies = state.cookies || [];
    const hit = cookies.find(
      (c) => cfg.loginCookieNames.includes(c.name) && c.value,
    );
    return { ok: true, connected: !!hit };
  } catch (err) {
    return { ok: false, connected: false, error: `读取登录态失败: ${err.message}` };
  }
});

// 外链：用系统默认浏览器打开（不当 Electron 新窗口，避免白屏/劫持）
ipcMain.handle("shell:open-external", async (_event, url) => {
  const u = String(url || "").trim();
  if (!/^https?:\/\//i.test(u)) return { ok: false, error: "只允许 http(s) 链接" };
  try {
    await shell.openExternal(u);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: String(err?.message || err) };
  }
});
