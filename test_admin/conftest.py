"""admin_api 测试夹具：独立临时数据库与数据目录。

必须在导入 admin_api 之前设置环境变量（config 在模块加载时读取）。
"""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import pytest

_TMP = Path(tempfile.mkdtemp(prefix="admin_api_test_"))
os.environ["ADMIN_DATA_DIR"] = str(_TMP / "data")
os.environ["ADMIN_DATABASE_URL"] = f"sqlite:///{_TMP / 'test.db'}"
os.environ["ADMIN_SECRET_KEY"] = "test-secret-key-for-pytest-only"

from fastapi.testclient import TestClient  # noqa: E402



@pytest.fixture(scope="session")
def app_client():
    from admin_api.main import app

    with TestClient(app) as client:
        from admin_api.seed import seed_templates

        seed_templates()  # 官方模板种子（测试库独立于开发库）
        yield client


@pytest.fixture(scope="session")
def admin_client(app_client):
    """已登录的管理员客户端。"""
    resp = app_client.post(
        "/api/v1/auth/login", json={"username": "admin", "password": "Admin@123456"}
    )
    assert resp.json()["code"] == 0, resp.text
    token = resp.json()["data"]["access_token"]
    client = TestClient(app_client.app, base_url="http://testserver")
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


@pytest.fixture(scope="session")
def operator_client(app_client):
    """运营角色客户端（无删除模板/查日志权限）。"""
    from admin_api.db import SessionLocal
    from admin_api.models import AdminUser
    from admin_api.security import hash_password

    db = SessionLocal()
    try:
        existing = db.query(AdminUser).filter(AdminUser.username == "op_test").first()
        if existing is None:
            db.add(
                AdminUser(
                    username="op_test",
                    password_hash=hash_password("Op@123456"),
                    role="operator",
                    status="active",
                )
            )
            db.commit()
    finally:
        db.close()
    resp = app_client.post(
        "/api/v1/auth/login", json={"username": "op_test", "password": "Op@123456"}
    )
    assert resp.json()["code"] == 0, resp.text
    token = resp.json()["data"]["access_token"]
    client = TestClient(app_client.app, base_url="http://testserver")
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


# ---------------------------------------------------------------- 媒体样本


@pytest.fixture(scope="session")
def sample_video(tmp_path_factory) -> Path:
    """3 秒 640×360 彩色测试视频。"""
    path = tmp_path_factory.mktemp("media") / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", "testsrc=s=640x360:d=3", "-c:v", "libx264",
            "-pix_fmt", "yuv420p", str(path),
        ],
        check=True, capture_output=True,
    )
    return path


@pytest.fixture(scope="session")
def black_head_video(tmp_path_factory) -> Path:
    """前 2 秒纯黑 + 后 2 秒彩色：验证黑帧后移探测。"""
    path = tmp_path_factory.mktemp("media") / "blackhead.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", "color=c=black:s=640x360:d=2",
            "-f", "lavfi", "-i", "testsrc=s=640x360:d=2",
            "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,format=yuv420p",
            "-c:v", "libx264", str(path),
        ],
        check=True, capture_output=True,
    )
    return path


@pytest.fixture(scope="session")
def sample_image(tmp_path_factory) -> Path:
    """800×500 JPG。"""
    from PIL import Image

    path = tmp_path_factory.mktemp("media") / "sample.jpg"
    img = Image.new("RGB", (800, 500), (40, 90, 200))
    # 右下角放一块亮色，保证任何裁切下都不是纯黑
    for x in range(400, 800):
        for y in range(250, 500):
            img.putpixel((x, y), (240, 200, 60))
    img.save(path, "JPEG", quality=90)
    return path


def upload_file(client, path: Path, filename: str | None = None) -> dict:
    with path.open("rb") as fh:
        resp = client.post(
            "/api/v1/assets/uploads",
            files=[("files", (filename or path.name, fh, "application/octet-stream"))],
        )
    assert resp.status_code == 200, resp.text
    return resp.json()


def wait_active(client, asset_id: str, timeout: float = 30.0) -> str:
    import time

    deadline = time.time() + timeout
    status = "processing"
    while time.time() < deadline:
        resp = client.get("/api/v1/assets/status", params={"ids": asset_id})
        items = resp.json()["data"]["items"]
        if items:
            status = items[0]["status"]
            if status != "processing":
                return status
        time.sleep(0.2)
    return status
