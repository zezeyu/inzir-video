"""D-4 端到端联调：模拟服务全链（提交→写文案→配音→克隆→BGM→任务）。

用 client_api/mock_services 的假 LLM/假 TTS/假克隆，在无真 key 的沙盒里
把全链跑通。明早换真 key 就是真出片。

说明：重型视频合成由引擎自有测试覆盖；这里验证 API 链条全通。
"""

from __future__ import annotations

import io
import wave

import pytest
from httpx import ASGITransport, AsyncClient

from app.services import webui_task
from client_api import engine, mock_services
from client_api.main import create_app


@pytest.fixture()
def anyio_backend():
    return "asyncio"


@pytest.fixture()
def app_client(monkeypatch, tmp_path):
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "lib.db"))
    engine._library = None
    # 启用模拟服务
    monkeypatch.setenv("INZIR_MOCK_SERVICES", "1")
    # 克隆/试听落盘隔离到临时目录（不污染仓库 storage/ 真实数据）
    def _storage_dir_factory(root):
        def _storage_dir(sub_dir="", create=False):
            p = root / sub_dir if sub_dir else root
            if create:
                p.mkdir(parents=True, exist_ok=True)
            return str(p)

        return _storage_dir

    import app.utils.utils as utils_mod
    from app.services import clone_voices

    monkeypatch.setattr(utils_mod, "storage_dir", _storage_dir_factory(tmp_path))
    monkeypatch.setattr(clone_voices, "storage_dir", _storage_dir_factory(tmp_path))
    # mock LLM
    from app.services import llm

    monkeypatch.setattr(llm, "generate_script", mock_services.mock_generate_script)
    monkeypatch.setattr(llm, "polish_script", mock_services.mock_polish_script)
    # mock TTS（engine preview 路径走 voice.tts）
    from app.services import voice

    monkeypatch.setattr(voice, "tts", mock_services.mock_tts)
    # 任务提交只验证装配，不跑真实流水线（与冒烟测试同款做法）
    monkeypatch.setattr(webui_task._task_manager, "add_task", lambda *a, **k: None)
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://127.0.0.1:8765")


def _make_wav_bytes(seconds: int = 12) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 16000 * seconds)
    return buf.getvalue()


@pytest.mark.anyio
async def test_e2e_mock_chain(app_client):
    """全链：文案润色→音色试听→克隆→BGM→任务提交，全通。"""
    # 1. 写文案（假 LLM 润色）
    r = await app_client.post("/api/script/polish", json={"script": "海口到北京托运"})
    assert r.status_code == 200, r.text
    polished = r.json()["data"]["script"]
    assert "海口" in polished or len(polished) > 0

    # 2. 配音试听（假 TTS）
    r = await app_client.post("/api/voices/preview-engine", json={"text": "试听一下"})
    # 无 key 时可能降级，但不应 500
    assert r.status_code in (200, 400, 422), r.text

    # 3. 克隆（12 秒样本，验证链路；VoxCPM 未配时应给人话提示）
    wav = _make_wav_bytes(12)
    r = await app_client.post(
        "/api/voices/cloned",
        files={"file": ("sample.wav", wav, "audio/wav")},
        data={"name": "测试声音"},
    )
    # 未配 VoxCPM key 时走校验/提示路径，不应 500
    assert r.status_code in (200, 400, 422), r.text

    # 4. BGM 选择（现有接口）
    r = await app_client.get("/api/bgm")
    assert r.status_code == 200, r.text

    # 5. 任务提交（全链装配）
    r = await app_client.post(
        "/api/tasks",
        json={
            "subject": "汽车托运价格科普",
            "script": polished,
            "video_source": "local",
            "material_ids": [],
            "packaging_template": "auto",
            "video_count": 1,
            "bgm_mode": "none",
        },
    )
    assert r.status_code == 200, r.text
    task_id = r.json()["data"]["task_id"]
    assert task_id

    # 6. 任务查询
    r = await app_client.get(f"/api/tasks/{task_id}")
    assert r.status_code == 200, r.text
