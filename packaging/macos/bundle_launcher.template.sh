#!/bin/bash
# 引知智影 自包含启动器（销售版）：使用 .app 内置 Python 与 FFmpeg，
# 用户数据写入 ~/Documents/引知智影。不显示终端窗口。
STAGE="@PROJECT_DIR@"
PYTHON_BIN="@PYTHON_BIN@"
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

# 服务已在运行时只打开窗口
EXISTING_URL=$(grep -oE "http://127\.0\.0\.1:[0-9]+" "$LOG_FILE" 2>/dev/null | tail -1)
if [ -n "$EXISTING_URL" ] && curl -s --max-time 2 "$EXISTING_URL" >/dev/null 2>&1; then
  open_browser "$EXISTING_URL"
  exit 0
fi

: > "$LOG_FILE"
cd "$STAGE"
PATH="$APP_BIN_DIR:$PATH" \
PYTHONPATH="$STAGE" \
INZIR_STORAGE_DIR="$DATA_DIR/storage" \
MPT_WEBUI_HOST=127.0.0.1 \
nohup "$PYTHON_BIN" -m streamlit run "$STAGE/webui/Main.py" \
  --server.address=127.0.0.1 \
  --server.port=8501 \
  --browser.serverAddress=127.0.0.1 \
  --browser.gatherUsageStats=False \
  --client.toolbarMode=minimal \
  --logger.hideWelcomeMessage=True \
  --server.showEmailPrompt=False \
  --server.enableCORS=True >> "$LOG_FILE" 2>&1 &

for _ in $(seq 1 120); do
  if curl -s --max-time 2 http://127.0.0.1:8501 >/dev/null 2>&1; then
    open_browser "http://127.0.0.1:8501"
    exit 0
  fi
  sleep 1
done

osascript -e 'display notification "启动超过 120 秒未就绪，请把日志发给售后。" with title "引知智影"'
exit 1
