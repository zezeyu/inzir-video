#!/bin/bash
# 引知智影一键刷新：杀残留进程 → 拉代码 → 构建前端 → 数据自检 → 启动
# 用法：在仓库根目录执行 bash scripts/refresh.sh
# 注意：脚本最后会前台启动应用，按 Ctrl+C 退出。
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO"

echo "== 1/5 停止残留进程（避免复用旧后端） =="
pkill -f "client_api.main" 2>/dev/null || true
pkill -x Electron 2>/dev/null || true
sleep 1
if command -v lsof >/dev/null 2>&1 && lsof -i :8765 >/dev/null 2>&1; then
  echo "警告：8765 端口仍被占用，旧接口进程可能没杀掉："
  lsof -i :8765 2>/dev/null | head -5 || true
fi

echo "== 2/5 拉代码 =="
git fetch origin || true
LOCAL=$(git rev-parse HEAD 2>/dev/null || echo "unknown")
REMOTE=$(git rev-parse origin/main 2>/dev/null || echo "unknown")
if [ "$LOCAL" = "$REMOTE" ]; then
  echo "已是最新 ($LOCAL)"
elif [ "$REMOTE" = "unknown" ]; then
  echo "远端版本获取失败，直接 pull"
  git pull --ff-only || true
else
  echo "本地 $LOCAL → 远端 $REMOTE，正在更新…"
  git pull --ff-only
  echo "更新后：$(git rev-parse --short HEAD) $(git log --oneline -1 | head -c 60)"
fi

echo "== 3/5 构建前端 =="
(cd desktop-web && npm run build)

echo "== 4/5 数据自检 =="
"$REPO/.venv/bin/python" - <<'EOF'
import sqlite3
from app.utils import utils
from app.services.local_library import default_database_path
print("数据目录:", utils.storage_dir())
p = default_database_path()
print("作品库文件:", p)
if p.exists():
    con = sqlite3.connect(str(p))
    for t in ("local_assets", "local_works", "merchant_profiles"):
        try:
            n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            print(f"  {t}: {n} 条")
        except Exception as e:  # noqa: BLE001
            print(f"  {t}: 查询失败: {e}")
    con.close()
else:
    print("  库文件不存在（首次运行会自动创建）")
EOF

echo "== 5/5 启动（前台运行，按 Ctrl+C 退出） =="
(cd desktop-shell && npm start)
