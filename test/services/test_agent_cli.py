"""智能体入口必须按真实任务契约传递文案、配乐与模板。"""

import importlib.util
import json
import pytest
from pathlib import Path
from types import SimpleNamespace

from client_api.routers import agent
from client_api.errors import BizError


def test_agent_video_maps_to_task_schema(monkeypatch):
    captured = {}

    def submit(req):
        captured.update(req.model_dump())
        return {"code": 0, "data": {"task_id": "example"}}

    from client_api.routers import tasks

    monkeypatch.setattr(tasks, "create_task", submit)
    result = agent.agent_create_video(agent.AgentVideoRequest(
        subject="物流服务", script="已经确认的口播", template="logistics_yellow_blue",
        bgm="none", material_ids=["material-1"], merchant_profile_id="profile-1",
    ))
    assert result["data"]["task_id"] == "example"
    assert captured["script"] == "已经确认的口播"
    assert captured["bgm_mode"] == "none"
    assert captured["material_ids"] == ["material-1"]
    assert captured["merchant_profile_id"] == "profile-1"


def test_cli_wait_returns_real_video_file_paths(monkeypatch, capsys):
    path = Path(__file__).parents[2] / "inzir"
    # Extension-less CLI script uses a source loader.
    from importlib.machinery import SourceFileLoader

    spec = importlib.util.spec_from_loader("inzir_cli", SourceFileLoader("inzir_cli", str(path)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "api", lambda *_args: {
        "data": {"status": "done", "video_urls": ["/media/task/a/video.mp4"],
                 "video_files": ["/tmp/task/a/video.mp4"]}
    })
    module.cmd_wait(SimpleNamespace(task_id="a", timeout=10))
    result = json.loads(capsys.readouterr().out)
    assert result["task_id"] == "a"
    assert result["video_paths"] == ["/tmp/task/a/video.mp4"]


def test_agent_templates_follow_engine_registry():
    from app.services.packaging_templates import PACKAGING_TEMPLATES

    ids = {item["id"] for item in agent.agent_templates()["data"]}
    assert ids == {"auto", *PACKAGING_TEMPLATES}


def test_agent_refuses_ai_video_without_quote():
    with pytest.raises(BizError):
        agent.agent_create_video(agent.AgentVideoRequest(subject="测试", video_source="ai"))
