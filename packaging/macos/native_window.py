#!/usr/bin/env python3
"""引知智影 原生窗口（macOS）。

用系统自带 WebKit 显示产品界面：客户看到的是一个原生 Mac 窗口
（标题"引知智影"、Dock 显示产品图标），完全不经过浏览器。
启动时先秒开品牌启动页，服务就绪后再进入产品界面；
窗口关闭即退出软件（同时关掉后台服务）。
"""
import os
import subprocess
import sys
import threading
import time
import urllib.request

APP_TITLE = "引知智影"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8501"
ICON = sys.argv[2] if len(sys.argv) > 2 else ""
SERVER_PATTERN = "引知智影.app/Contents/Resources/webui/Main.py"

SPLASH_HTML = """
<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<style>
  html, body { height: 100%; margin: 0; }
  body {
    display: flex; flex-direction: column; align-items: center; justify-content: center;
    background: linear-gradient(160deg, #F4F6FB 0%, #EAF1FF 100%);
    font-family: -apple-system, "PingFang SC", sans-serif; color: #1E2430;
    -webkit-user-select: none; cursor: default;
  }
  .logo { font-size: 34px; font-weight: 700; letter-spacing: 2px; }
  .sub { margin-top: 10px; color: #6B7280; font-size: 15px; }
  .bar { margin-top: 28px; width: 220px; height: 6px; border-radius: 3px; background: #DCE6FA; overflow: hidden; }
  .bar i { display: block; height: 100%; width: 40%; border-radius: 3px; background: #2563EB;
           animation: slide 1.1s ease-in-out infinite; }
  @keyframes slide { 0% { margin-left: -40%; } 100% { margin-left: 100%; } }
</style>
</head>
<body>
  <div class="logo">引知智影</div>
  <div class="sub" id="msg">正在启动，马上就好…</div>
  <div class="bar"><i></i></div>
</body>
</html>
"""


def wait_for_server(url: str, timeout: int = 120) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except Exception:
            time.sleep(1)
    return False


def stop_server() -> None:
    """只关掉本 App 的服务（按路径精确匹配，不碰其他程序）。"""
    try:
        subprocess.run(["pkill", "-f", SERVER_PATTERN], check=False)
    except Exception:
        pass


def log(msg: str) -> None:
    print(f"[native_window] {msg}", flush=True)


JS_ERROR_HOOK = (
    "(() => { if (!window.__errs) { window.__errs = []; "
    "window.addEventListener('error', e => window.__errs.push("
    "String(e.message) + ' @' + String(e.filename) + ':' + e.lineno)); "
    "window.addEventListener('unhandledrejection', e => window.__errs.push("
    "'promise: ' + String(e.reason))); } return 'ok'; })()"
)


def _start_debug_server(get_window, port: int = 8519) -> None:
    """调试口（仅本地、仅显式开启时）：/eval?js=... 执行页面 JS，/errors 看报错。"""
    import json
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.urlparse(self.path)
            params = urllib.parse.parse_qs(q.query)
            if q.path == "/eval":
                js = params.get("js", ["1"])[0]
                try:
                    out = get_window().evaluate_js(js)
                    body = json.dumps({"result": out}, ensure_ascii=False, default=str)
                except Exception as exc:  # noqa: BLE001
                    body = json.dumps({"error": str(exc)}, ensure_ascii=False)
            elif q.path == "/errors":
                try:
                    out = get_window().evaluate_js(
                        "JSON.stringify(window.__errs || [])"
                    )
                except Exception as exc:  # noqa: BLE001
                    out = f'["<eval failed: {exc}>"]'
                body = json.dumps({"errors": out}, ensure_ascii=False)
            else:
                body = json.dumps({"ok": True})
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    srv = HTTPServer(("127.0.0.1", port), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log(f"调试口已开启 http://127.0.0.1:{port}")


def main() -> int:
    log(f"启动 url={URL}")
    # 菜单栏应用名取自进程名：在 AppKit 初始化前先把进程名定成产品名
    # （晚于 NSApplication 初始化设置就不生效），兜底旧包里二进制还叫
    # python3 的情况
    try:
        from Foundation import NSProcessInfo

        NSProcessInfo.processInfo().setProcessName_(APP_TITLE)
    except Exception:
        pass
    try:
        import webview
    except Exception:
        import traceback

        traceback.print_exc()
        return 2  # 窗口组件不可用时由调用方回退浏览器

    # 让产品以自己的身份出现：Dock 显示产品图标并前置窗口
    try:
        import AppKit

        app = AppKit.NSApplication.sharedApplication()
        app.setActivationPolicy_(AppKit.NSApplicationActivationPolicyRegular)
        if ICON and os.path.exists(ICON):
            img = AppKit.NSImage.alloc().initWithContentsOfFile_(ICON)
            if img is not None:
                app.setApplicationIconImage_(img)
        app.activateIgnoringOtherApps_(True)
        # 防止 macOS 打盹（App Nap）把界面和长连接冻住
        try:
            from Foundation import NSProcessInfo, NSActivityUserInitiated

            NSProcessInfo.processInfo().beginActivityWithOptions_reason_(
                NSActivityUserInitiated, "保持界面与连接流畅"
            )
        except Exception:
            pass
        log("AppKit 身份设置完成")
    except Exception:
        import traceback

        traceback.print_exc()
        log("AppKit 身份设置失败（继续）")

    log("秒开启动页")
    window = webview.create_window(
        APP_TITLE,
        html=SPLASH_HTML,
        width=1440,
        height=900,
        min_size=(1100, 700),
    )

    def _boot() -> None:
        if wait_for_server(URL):
            log("服务就绪，进入产品界面")
            try:
                window.load_url(URL)
            except Exception:
                log("切换产品界面失败")
        else:
            log("等待服务就绪超时")
            try:
                window.evaluate_js(
                    "document.getElementById('msg').textContent="
                    "'启动超时，请把日志发给售后。'"
                )
            except Exception:
                pass

    threading.Thread(target=_boot, daemon=True).start()

    debug = os.environ.get("INZIR_WEBVIEW_DEBUG") == "2"  # =2 才开右键检查器
    if os.environ.get("INZIR_WEBVIEW_DEBUG"):
        _start_debug_server(lambda: window)

        def _hook_loop() -> None:
            while True:
                try:
                    window.evaluate_js(JS_ERROR_HOOK)
                except Exception:
                    pass
                time.sleep(2)

        threading.Thread(target=_hook_loop, daemon=True).start()
    try:
        webview.start(debug=debug)
        log("GUI 循环结束（窗口关闭）")
    except Exception:
        import traceback

        traceback.print_exc()
        log("窗口异常退出")
        stop_server()
        return 3
    stop_server()  # 关窗即退出软件
    log("服务已停止，退出")
    return 0


if __name__ == "__main__":
    sys.exit(main())
