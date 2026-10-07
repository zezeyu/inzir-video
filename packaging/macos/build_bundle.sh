#!/bin/bash
# 引知智影 macOS 销售版构建：内嵌 Python 运行时 + 依赖 + FFmpeg 的自包含 .app
# 客户无需安装 Python/FFmpeg/依赖；双击即用。
#
# 策略：python-build-standalone（可重定位）+ pip --target 装入自带 site-packages
#      + 静态 FFmpeg。避开 PyInstaller 打包 Streamlit 的资源收集问题。
# 用法：bash packaging/macos/build_bundle.sh
set -euo pipefail

SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_DIR="$(CDPATH= cd -- "$SCRIPT_DIR/../.." && pwd)"
CACHE_DIR="$PROJECT_DIR/packaging/macos/.cache"
APP_NAME="引知智影"
APP_PATH="$PROJECT_DIR/dist/$APP_NAME.app"
FINAL_RES="$APP_PATH/Contents/Resources"
# staging 必须独立于 .app：osacompile 无法写入已有内容的 .app（errOSASystemError -1750），
# 因此先把依赖装进外部 staging，编译出 .app 壳后再并入 Resources。
STAGE="$PROJECT_DIR/dist/.bundle-stage"

PY_VERSION="3.11.13"
PY_RELEASE="20251016"
PY_TARBALL="cpython-${PY_VERSION}+${PY_RELEASE}-aarch64-apple-darwin-install_only_stripped.tar.gz"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/${PY_RELEASE}/${PY_TARBALL}"
FFMPEG_URL="https://evermeet.cx/ffmpeg/getrelease/zip"

log() { echo "[bundle] $*"; }

mkdir -p "$CACHE_DIR"
rm -rf "$APP_PATH" "$STAGE"
mkdir -p "$STAGE"

# 1) Python 运行时（可重定位：直接用 uv 管理的 python-build-standalone）
UV_PY_SRC="$HOME/.local/share/uv/python/cpython-3.11-macos-aarch64-none"
if [ ! -d "$UV_PY_SRC" ]; then
  log "本机缺少 uv 管理的 CPython 3.11，执行 uv python install 3.11 ..."
  uv python install 3.11
fi
log "复制 Python 运行时（python-build-standalone）..."
cp -R "$UV_PY_SRC" "$STAGE/runtime"

# 窗口进程必须以产品名运行：macOS 的 Dock 名与菜单栏应用名取自 python
# 二进制的文件名（不带 .app 身份时只能回退到裸文件名，曾显示 python3.11 /
# python3）。把真实二进制改名为产品名，python/python3/python3.11 保留为
# 指向它的符号链接（pip、smoke check 等照常工作），启动器直接调产品名。
PY_REAL="$(readlink "$STAGE/runtime/bin/python3" 2>/dev/null || true)"
PY_REAL="${PY_REAL:-python3.11}"
mv "$STAGE/runtime/bin/$PY_REAL" "$STAGE/runtime/bin/$APP_NAME"
for name in "$PY_REAL" python python3 python3.11; do
  [ -e "$STAGE/runtime/bin/$name" ] || [ -L "$STAGE/runtime/bin/$name" ] || continue
  ln -sfn "$APP_NAME" "$STAGE/runtime/bin/$name"
done

# 2) 静态 FFmpeg
if [ ! -f "$CACHE_DIR/ffmpeg.zip" ]; then
  log "下载静态 FFmpeg..."
  curl -L --fail -o "$CACHE_DIR/ffmpeg.zip" "$FFMPEG_URL"
fi
mkdir -p "$STAGE/bin"
unzip -o -q "$CACHE_DIR/ffmpeg.zip" -d "$STAGE/bin"
chmod +x "$STAGE/bin/ffmpeg"

# 3) 依赖安装进自带 site-packages
log "安装 Python 依赖（首次约 3-8 分钟）..."
"$STAGE/runtime/bin/python3" -m pip install --no-cache-dir --disable-pip-version-check \
  --target "$STAGE/runtime/lib/python3.11/site-packages" \
  -r "$PROJECT_DIR/requirements.txt" \
  pywebview pyobjc-framework-Cocoa pyobjc-framework-WebKit

# 4) 项目代码与资源
log "复制项目代码与资源..."
cp -R "$PROJECT_DIR/app" "$STAGE/app"
cp -R "$PROJECT_DIR/webui" "$STAGE/webui"
cp -R "$PROJECT_DIR/resource" "$STAGE/resource"
if [ -d "$PROJECT_DIR/models" ]; then
  cp -R "$PROJECT_DIR/models" "$STAGE/models"
fi
cp "$PROJECT_DIR/requirements.txt" "$STAGE/requirements.txt"
[ -f "$STAGE/config.toml" ] || cp "$PROJECT_DIR/config.example.toml" "$STAGE/config.toml"

# 清掉开发机的 __pycache__（开发环境的 .pyc 与包内 3.11 runtime 版本不匹配，
# 客户机首跑会全部重写，破坏 ad-hoc 签名密封 → TCC 权限失效），
# 再用包内 runtime 预编译一份匹配的字节码：首跑零写入，密封保持完整。
find "$STAGE/app" "$STAGE/webui" -name "__pycache__" -type d -prune -exec rm -rf {} +
"$STAGE/runtime/bin/python3" -m compileall -q "$STAGE/app" "$STAGE/webui"

# 4.5) 打包冒烟校验：关键模块必须可导入、Main.py 必须可编译。
# 防止半成品包（新 Main.py + 缺 app/services 新模块）替换线上应用——
# 曾导致运行中的 App 一交互就 ImportError 崩页（实测事故）。
log "打包冒烟校验..."
STAGE="$STAGE" PYTHONPATH="$STAGE:$STAGE/runtime/lib/python3.11/site-packages" \
  "$STAGE/runtime/bin/python3" - <<'PYEOF'
import os
import py_compile
import sys

stage = os.environ["STAGE"]
from app.services import diagnostics, prompt_director, quick_publish, style_packs, template_matcher, thumbnail  # noqa: F401
from webui.components import create_wizard, material_echo  # noqa: F401

py_compile.compile(os.path.join(stage, "webui", "Main.py"), doraise=True)
print("bundle smoke check OK", file=sys.stderr)
PYEOF

# 5) 启动器（bundle 内自包含：自带 python + 自带 ffmpeg + 用户数据目录）
cp "$SCRIPT_DIR/bundle_launcher.template.sh" "$SCRIPT_DIR/.bundle_launcher.sh"
cp "$SCRIPT_DIR/native_window.py" "$STAGE/native_window.py"

# 6) AppleScript .app 壳：先编壳，再把 staging 内容并入 Resources
osacompile -o "$APP_PATH" "$SCRIPT_DIR/launcher.applescript"
mkdir -p "$FINAL_RES"
cp -R "$STAGE"/. "$FINAL_RES"/
cp "$SCRIPT_DIR/.bundle_launcher.sh" "$FINAL_RES/launcher.sh"
chmod +x "$FINAL_RES/launcher.sh"
rm -f "$SCRIPT_DIR/.bundle_launcher.sh"
rm -rf "$STAGE"

/usr/libexec/PlistBuddy -c "Set :CFBundleName $APP_NAME" \
  "$APP_PATH/Contents/Info.plist" 2>/dev/null || \
/usr/libexec/PlistBuddy -c "Add :CFBundleName string $APP_NAME" \
  "$APP_PATH/Contents/Info.plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.inzir.video" \
  "$APP_PATH/Contents/Info.plist" 2>/dev/null || \
/usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string com.inzir.video" \
  "$APP_PATH/Contents/Info.plist"

SIZE=$(du -sh "$APP_PATH" | cut -f1)

# ad-hoc 重签名（必须放在 PlistBuddy 改 Info.plist 之后）：
# 1. osacompile 产出的 applet 自带 ad-hoc 签名，但后续任何文件改动（改 Info.plist、
#    并入 runtime/依赖）都会使其失效；
# 2. 签名一旦失效，macOS TCC 不再把这个 .app 识别为「引知智影」，权限会退化到
#    裸二进制（python3.11/ffmpeg）名下——表现为素材封面全部 "Operation not permitted"，
#    且系统设置里出现莫名其妙的 python3.11 权限条目；
# 3. 对 .app 内文件的就地热更新（直接 cp 进 Resources）同样会破坏签名，
#    更新后必须重新执行本签名步骤。
codesign --force --deep --sign - "$APP_PATH"
if codesign --verify --deep --strict "$APP_PATH" 2>/dev/null; then
  log "签名校验通过（ad-hoc）"
else
  log "警告：签名校验未通过，TCC 权限将无法归属到 App"
fi
log "构建完成：$APP_PATH（$SIZE）"
