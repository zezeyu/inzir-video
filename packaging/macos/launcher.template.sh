#!/bin/bash
# 引知智影 macOS 启动器（内部试用版）
# 双击 .app 后由 AppleScript 调用：后台启动本地服务，就绪后打开浏览器窗口。
# 不向用户展示任何终端窗口；日志写入 ~/Library/Logs/inzir-video.log。

PROJECT_DIR="@PROJECT_DIR@"
LOG_DIR="$HOME/Library/Logs"
LOG_FILE="$LOG_DIR/inzir-video.log"

open_browser() {
  # Chrome 的 --app 模式没有地址栏，观感接近原生客户端；无 Chrome 时回退默认浏览器。
  if [ -d "/Applications/Google Chrome.app" ]; then
    open -na "Google Chrome" --args --app="$1"
  else
    open "$1"
  fi
}

cd "$PROJECT_DIR" || {
  osascript -e 'display alert "引知智影启动失败" message "找不到项目目录：'"$PROJECT_DIR"'" as critical'
  exit 1
}

mkdir -p "$LOG_DIR"

# 服务已在运行时只打开窗口，不重复启动。
EXISTING_URL=$(grep -oE "http://127\.0\.0\.1:[0-9]+" "$LOG_FILE" 2>/dev/null | tail -1)
if [ -n "$EXISTING_URL" ] && curl -s --max-time 2 "$EXISTING_URL" >/dev/null 2>&1; then
  open_browser "$EXISTING_URL"
  exit 0
fi

: > "$LOG_FILE"
MPT_WEBUI_HOST=127.0.0.1 nohup ./webui.sh >> "$LOG_FILE" 2>&1 &

for _ in $(seq 1 90); do
  URL=$(grep -oE "http://127\.0\.0\.1:[0-9]+" "$LOG_FILE" 2>/dev/null | tail -1)
  if [ -n "$URL" ] && curl -s --max-time 2 "$URL" >/dev/null 2>&1; then
    open_browser "$URL"
    exit 0
  fi
  sleep 1
done

osascript -e 'display notification "启动超过 90 秒未就绪，请把日志发给开发排查。" with title "引知智影"'
exit 1
