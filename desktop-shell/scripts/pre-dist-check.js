#!/usr/bin/env node
/**
 * D-5 打包前置检查（云端 Linux 可执行部分）：
 * 验证 electron-builder 配置无误、构建输入齐备。
 * `npm run dist` 真出 macOS 包这一步留给 Mac 真机，不在云端硬试。
 */
const fs = require("fs");
const path = require("path");

const SHELL = path.join(__dirname, "..");
const WEB = path.join(SHELL, "..", "desktop-web");
const pkg = JSON.parse(fs.readFileSync(path.join(SHELL, "package.json"), "utf8"));

const fails = [];
const check = (name, ok, detail = "") => {
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${detail ? " — " + detail : ""}`);
  if (!ok) fails.push(name);
};

// 1. build 配置段存在且 JSON 合法
const build = pkg.build || {};
check("package.json 含 build 配置段", !!pkg.build);

// 2. 必填字段
check("appId", typeof build.appId === "string" && build.appId.length > 0, build.appId);
check("productName=引知智影", build.productName === "引知智影", build.productName);
check("directories.output=release", build.directories && build.directories.output === "release");
check("main 入口", pkg.main === "main.js" && fs.existsSync(path.join(SHELL, "main.js")));
check("preload.js 存在", fs.existsSync(path.join(SHELL, "preload.js")));

// 3. files 包含的源存在
const files = build.files || [];
check("files 含 main.js/preload.js", files.includes("main.js") && files.includes("preload.js"));
check("files 含接口版本检查", files.includes("apiCompat.js") && fs.existsSync(path.join(SHELL, "apiCompat.js")));
check("files 含 desktop-web/dist", files.some((f) => f.includes("desktop-web/dist")));

// 4. mac 打包目标
check("mac.target=dmg", build.mac && Array.isArray(build.mac.target) && build.mac.target.includes("dmg"));
check("mac.category", !!(build.mac && build.mac.category), build.mac && build.mac.category);

// 5. 前端构建产物存在（npm run build 已跑过）
const distIndex = path.join(WEB, "dist", "index.html");
check("desktop-web/dist/index.html 存在", fs.existsSync(distIndex));
if (fs.existsSync(distIndex)) {
  const html = fs.readFileSync(distIndex, "utf8");
  check("dist/index.html 引用相对路径资源（file:// 可用）",
    !html.includes('src="/assets/') && !html.includes('href="/assets/'));
}

// 6. electron-builder 可加载（依赖已安装）
try {
  require.resolve("electron-builder", { paths: [SHELL] });
  check("electron-builder 依赖已安装", true);
} catch {
  check("electron-builder 依赖已安装", false);
}

// 7. main.js 加载路径与 file:// 兜底
const mainJs = fs.readFileSync(path.join(SHELL, "main.js"), "utf8");
check("main.js 引用 desktop-web/dist/index.html", mainJs.includes(path.join("desktop-web", "dist", "index.html")) ||
  mainJs.includes("desktop-web\", \"dist\", \"index.html\""));

// 8. scripts.dist
check('scripts.dist = "electron-builder"', pkg.scripts && pkg.scripts.dist === "electron-builder");

// 9. P0 签名/公证配置（2026-10-13）
check("mac.hardenedRuntime", build.mac && build.mac.hardenedRuntime === true);
check("mac.entitlements 存在", build.mac && build.mac.entitlements &&
  fs.existsSync(path.join(SHELL, build.mac.entitlements)), build.mac && build.mac.entitlements);
const teamId = build.mac && build.mac.notarize && build.mac.notarize.teamId;
check("mac.notarize.teamId 已填（非占位符）", typeof teamId === "string" && teamId !== "TEAM_ID_PLACEHOLDER", teamId);
check("SIGNING.md 存在", fs.existsSync(path.join(SHELL, "SIGNING.md")));

console.log(fails.length ? `\n${fails.length} 项未通过：${fails.join(", ")}` : "\n全部通过：配置无误，构建前置检查通过。");
console.log("下一步（Mac 真机）：cd desktop-shell && npm run dist  →  出 .dmg，装到 /Applications 冒烟。");
process.exit(fails.length ? 1 : 0);
