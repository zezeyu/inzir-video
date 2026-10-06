"""后台运行配置：环境变量覆盖默认值。

ADMIN_DATA_DIR   数据根目录（默认 <repo>/storage/admin）
ADMIN_DATABASE_URL  数据库连接（默认 sqlite://<data>/admin.db；服务器用 MySQL）
ADMIN_SECRET_KEY JWT 签名密钥（生产必须显式设置）
"""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = Path(os.environ.get("ADMIN_DATA_DIR", REPO_ROOT / "storage" / "admin"))
ORIGINALS_DIR = DATA_DIR / "originals"
COVERS_DIR = DATA_DIR / "covers"
THUMBS_DIR = DATA_DIR / "thumbs"
FONTS_SERVE_DIR = DATA_DIR / "fonts"  # 子集化后的 woff2

DATABASE_URL = os.environ.get(
    "ADMIN_DATABASE_URL", f"sqlite:///{DATA_DIR / 'admin.db'}"
)

SECRET_KEY = os.environ.get("ADMIN_SECRET_KEY", "dev-insecure-secret-change-me")
ACCESS_TOKEN_TTL_SECONDS = 2 * 60 * 60  # access 2h
REFRESH_TOKEN_TTL_SECONDS = 7 * 24 * 60 * 60  # refresh 7d

# 登录锁定策略（C-01）：连续失败 5 次锁 10 分钟
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 10 * 60

# 上传限制（F-01）
VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_VIDEO_BYTES = 500 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_BATCH_FILES = 20

# 封面规格（F-03 / DEV 5.1）
COVER_MAX_WIDTH = 1280
THUMB_WIDTH = 480
THUMB_HEIGHT = 360  # 4:3
THUMB_WEBP_QUALITY = 80
BLACK_FRAME_LUMA_THRESHOLD = 20  # 平均亮度低于此值视为黑帧
BLACK_FRAME_MAX_PROBES = 3  # 后移探测次数
COVER_DEFAULT_TIME = 1.0  # 默认抽帧 1s

# 分页硬上限（DEV 5.2）
PAGE_SIZE_MAX = 96


def ensure_dirs() -> None:
    for d in (DATA_DIR, ORIGINALS_DIR, COVERS_DIR, THUMBS_DIR, FONTS_SERVE_DIR):
        d.mkdir(parents=True, exist_ok=True)
