#!/bin/bash
# 引知智影 自包含启动器（销售版）：使用 .app 内置 Python 与 FFmpeg，
# 用户数据写入 ~/Documents/引知智影。不显示终端窗口。
STAGE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # 自动定位 .app 内的 Resources 目录，装到哪里都能用
# 必须以产品名的二进制启动（菜单栏/Dock 显示的就是进程名）；
# 缺失时回退 python3（旧包兼容）。
PYTHON_BIN="$STAGE/runtime/bin/引知智影"
[ -x "$PYTHON_BIN" ] || PYTHON_BIN="$STAGE/runtime/bin/python3"
APP_BIN_DIR="$STAGE/bin"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/inzir-video.log"
DATA_DIR="$HOME/Documents/引知智影"

open_browser() {
  if [ -d "/Applications/Google Chrome.app" ]; then
    open -na "Google Chrome" --args --app="$1"
  else
    open "$1"
  fi
}

mkdir -p "$LOG_DIR" "$DATA_DIR"

# 禁止运行时往包内写 .pyc：任何写入都会破坏代码签名密封，导致 TCC 把
# App 识别为陌生程序（素材封面全变 "Operation not permitted"）。字节码
# 已在打包/同步阶段用包内 runtime 预编译进包，此处只需禁止覆盖。
export PYTHONDONTWRITEBYTECODE=1

# 原生窗口优先（系统 WebKit，不经过浏览器）；窗口组件不可用时回退浏览器
open_window() {
  if "$PYTHON_BIN" "$STAGE/native_window.py" "$1" "$STAGE/applet.icns" >> "$LOG_FILE" 2>&1; then
    return 0
  fi
  open_browser "$1"
}

# 服务已在运行时只打开窗口
EXISTING_URL=$(grep -oE 'http://127\.0\.0\.1:[0-9]+' "$LOG_FILE" 2>/dev/null | tail -1)
if [ -n "$EXISTING_URL" ] && curl -s --max-time 2 "$EXISTING_URL" >/dev/null 2>&1; then
  open_window "$EXISTING_URL"
  exit 0
fi

: > "$LOG_FILE"
cd "$STAGE"
PATH="$APP_BIN_DIR:$PATH" \
PYTHONPATH="$STAGE" \
INZIR_STORAGE_DIR="$DATA_DIR/storage" \
INZIR_CONFIG_FILE="$DATA_DIR/config.toml" \
MPT_WEBUI_HOST=127.0.0.1 \
nohup "$PYTHON_BIN" -m streamlit run "$STAGE/webui/Main.py" \
  --server.address=127.0.0.1 \
  --server.port=8501 \
  --browser.serverAddress=127.0.0.1 \
  --browser.gatherUsageStats=False \
  --client.toolbarMode=minimal \
  --logger.hideWelcomeMessage=True \
  --server.showEmailPrompt=False \
  --server.enableCORS=True \
  --server.enableWebsocketCompression=False \
  --server.headless=True \
  --server.fileWatcherType=none >> "$LOG_FILE" 2>&1 &

for _ in $(seq 1 120); do
  if curl -s --max-time 2 http://127.0.0.1:8501 >/dev/null 2>&1; then
    open_window "http://127.0.0.1:8501"
    exit 0
  fi
  sleep 1
done

osascript -e 'display notification "启动超过 120 秒未就绪，请把日志发给售后。" with title "引知智影"'
exit 1
