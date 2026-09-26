#!/bin/bash
# 一键构建引知智影 macOS 试用版 .app（双击启动、无终端、自动打开浏览器窗口）。
# 用法：bash packaging/macos/build_app.sh
set -e

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_DIR="$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)"
APP_NAME="引知智影"
APP_PATH="$PROJECT_DIR/dist/$APP_NAME.app"

rm -rf "$APP_PATH"
mkdir -p "$PROJECT_DIR/dist"

# 1) 生成携带项目路径的启动器
sed "s|@PROJECT_DIR@|$PROJECT_DIR|g" "$SCRIPT_DIR/launcher.template.sh" \
  > "$SCRIPT_DIR/.launcher.built.sh"

# 2) 编译 AppleScript 为 .app bundle
osacompile -o "$APP_PATH" "$SCRIPT_DIR/launcher.applescript"

# 3) 启动器放入 bundle 并授权
cp "$SCRIPT_DIR/.launcher.built.sh" "$APP_PATH/Contents/Resources/launcher.sh"
chmod +x "$APP_PATH/Contents/Resources/launcher.sh"
rm -f "$SCRIPT_DIR/.launcher.built.sh"

# 4) 基础 bundle 信息
/usr/libexec/PlistBuddy -c "Set :CFBundleName $APP_NAME" \
  "$APP_PATH/Contents/Info.plist" 2>/dev/null || \
/usr/libexec/PlistBuddy -c "Add :CFBundleName string $APP_NAME" \
  "$APP_PATH/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.inzir.video.launcher" \
  "$APP_PATH/Contents/Info.plist" 2>/dev/null || \
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string com.inzir.video.launcher" \
  "$APP_PATH/Contents/Info.plist"

echo "构建完成：$APP_PATH"
echo "使用方式：双击「$APP_NAME」图标，首次生成约 30 秒后自动打开浏览器窗口。"
