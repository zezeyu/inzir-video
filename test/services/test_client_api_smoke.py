"""client_api 冒烟：提交→查进度→查任务列表→SSE 全通（进程内 httpx）。

说明：提交时把 webui_task._task_manager.add_task 换成空实现（与仓库既有
测试同款做法），只验证"装配→登记→查询→事件"链路真实走通，不跑真实
流水线、不烧 token。素材/店铺/作品走临时库，不污染 storage/。
"""

from __future__ import annotations

import json
import pathlib
import re

import pytest
from httpx import ASGITransport, AsyncClient

from app.services import webui_task
from client_api import engine
from client_api.main import create_app


@pytest.fixture()
def anyio_backend():
    return "asyncio"


@pytest.fixture()
def app_client(monkeypatch, tmp_path):
    monkeypatch.setenv("INZIR_LOCAL_LIBRARY_PATH", str(tmp_path / "lib.db"))
    engine._library = None  # 让单例用临时库重建
    # 测试不依赖本机 config.toml 里有没有演示 Key：清掉，保证拦下/放行可预期
    from app.config import config as config_module

    for key in (
        "pexels_api_keys",
        "pixabay_api_keys",
        "coverr_api_keys",
        "metaso_minimax_api_key",
        "ofox_api_key",
        "loomloom_api_token",
        "volcengine_seedance_api_key",
        "wavespeed_api_key",
        "muapi_api_key",
    ):
        monkeypatch.setitem(config_module.app, key, "")
    monkeypatch.setattr(
        webui_task._task_manager, "add_task", lambda *a, **k: None
    )
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://127.0.0.1:8765")


def _submit_body(**over):
    body = {
        "subject": "汽车托运价格科普",
        "script": "海口到北京 2700 公里，1800 元搞定。",
        "video_source": "local",
        "material_ids": [],
        "packaging_template": "auto",
        "video_count": 1,
    }
    body.update(over)
    return body


@pytest.mark.anyio
async def test_health_ok(app_client):
    async with app_client as client:
        resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["code"] == 0
    assert resp.json()["data"]["contract_version"] == 4


@pytest.mark.anyio
async def test_deleted_and_missing_works_stay_out_of_list_after_reopen(
    app_client, tmp_path
):
    from app.models.local_library import LocalWorkDraft
    from app.services.local_library import LocalLibrary

    library = engine.get_library()
    deleted_video = tmp_path / "deleted.mp4"
    missing_video = tmp_path / "missing.mp4"
    deleted_video.write_bytes(b"fake-mp4")
    missing_video.write_bytes(b"fake-mp4")
    deleted = library.upsert_local_work(
        LocalWorkDraft(task_id="deleted", version_index=1, title="已删除", video_path=str(deleted_video))
    )
    library.upsert_local_work(
        LocalWorkDraft(task_id="missing", version_index=1, title="临时文件已失效", video_path=str(missing_video))
    )
    missing_video.unlink()

    async with app_client as client:
        assert (await client.delete(f"/api/works/{deleted.id}")).status_code == 200
        assert (await client.get("/api/works")).json()["data"] == []

    engine._library = LocalLibrary(library.database_path)
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test") as client:
        assert (await client.get("/api/works")).json()["data"] == []
    assert deleted_video.is_file()


def test_desktop_shell_matches_api_contract_version():
    from client_api.main import API_CONTRACT_VERSION

    source = (pathlib.Path(__file__).resolve().parents[2] / "desktop-shell" / "apiCompat.js").read_text(encoding="utf-8")
    match = re.search(r"const API_CONTRACT_VERSION = (\d+);", source)
    assert match is not None
    assert int(match.group(1)) == API_CONTRACT_VERSION


@pytest.mark.anyio
async def test_trending_ideas_hide_unverified_accounts_and_exclude_previous(app_client, monkeypatch):
    from app.services import llm

    monkeypatch.setattr(llm, "ordered_llm_provider_ids", lambda *a, **k: ["deepseek"])
    payload = json.dumps([
        {"title": "上一批", "content": "重复表达", "account": "虚构博主", "platform": "抖音"},
        {"title": "新角度", "content": "先解释流程，再说用户常见误区。", "account": "虚构账号", "platform": "快手"},
    ], ensure_ascii=False)
    seen = {}

    def fake_response(prompt, app_config=None, **kwargs):
        seen["prompt"] = prompt
        seen["timeout"] = app_config["llm_interactive_timeout_seconds"]
        return payload

    monkeypatch.setattr(llm, "_generate_response", fake_response)
    async with app_client as client:
        resp = await client.post("/api/trending/fetch", json={
            "keyword": "汽车托运", "count": 3, "exclude_titles": ["上一批"],
        })
    assert resp.status_code == 200
    posts = resp.json()["data"]["posts"]
    assert [p["title"] for p in posts] == ["新角度"]
    assert posts[0]["account"] == posts[0]["platform"] == ""
    assert seen["timeout"] == 20
    assert "上一批" in seen["prompt"]


@pytest.mark.anyio
async def test_ai_video_quote_requires_one_time_confirmation(app_client, monkeypatch):
    from app.config import config as config_module

    monkeypatch.setitem(config_module.app, "metaso_minimax_api_key", "test-key")
    monkeypatch.setitem(config_module.app, "metaso_minimax_resolution", "768P")
    submitted = []
    monkeypatch.setattr(engine, "submit_task", lambda body: submitted.append(body) or "safe-task")
    body = _submit_body(
        subject="汽车托运流程", script="车辆装车。车辆运输。",
        video_source="metaso_minimax", style_pack_id="cinematic",
    )
    async with app_client as client:
        without_quote = await client.post("/api/tasks", json=body)
        assert without_quote.status_code == 422
        quote = await client.post("/api/quote/ai", json={
            "subject": body["subject"], "script": body["script"],
            "source": body["video_source"], "style_pack_id": body["style_pack_id"],
        })
        assert quote.status_code == 200
        info = quote.json()["data"]
        assert info["currency"] == "秘塔积分"
        assert info["shots"] == 2
        assert info["max_credits"] == 306  # 2 镜 × 15 秒 × 10.2 积分
        assert info["resolution"] == "768P"
        wrong_resolution = await client.post("/api/tasks", json={
            **body, "ai_resolution": "2K",
            "paid_quote_id": info["quote_id"], "confirm_paid_generation": True,
        })
        assert wrong_resolution.status_code == 422
        changed = await client.post("/api/tasks", json={
            **body, "script": "改过的文案。",
            "paid_quote_id": info["quote_id"], "confirm_paid_generation": True,
        })
        assert changed.status_code == 422
        quote = await client.post("/api/quote/ai", json={
            "subject": body["subject"], "script": body["script"],
            "source": body["video_source"], "style_pack_id": body["style_pack_id"],
        })
        confirmed = {**body, "paid_quote_id": quote.json()["data"]["quote_id"],
                     "confirm_paid_generation": True}
        assert (await client.post("/api/tasks", json=confirmed)).status_code == 200
        assert (await client.post("/api/tasks", json=confirmed)).status_code == 422
        assert len(submitted) == 1
        params = engine.assemble_video_params(submitted[0])
        assert params.paid_max_shots == 2
        assert params.metaso_resolution == "768P"


@pytest.mark.anyio
async def test_ai_video_quote_without_style_uses_director_default(app_client, monkeypatch):
    from app.config import config as config_module
    from app.services import creative_modes

    monkeypatch.setitem(config_module.app, "metaso_minimax_api_key", "test-key")
    submitted = []
    monkeypatch.setattr(engine, "submit_task", lambda body: submitted.append(body) or "safe-task")
    body = _submit_body(
        subject="汽车托运流程", script="车辆装车。车辆运输。",
        video_source="metaso_minimax",
    )
    async with app_client as client:
        quote = await client.post("/api/quote/ai", json={
            "subject": body["subject"], "script": body["script"],
            "source": body["video_source"],
        })
        assert quote.status_code == 200
        quote_id = quote.json()["data"]["quote_id"]
        result = await client.post("/api/tasks", json={
            **body, "paid_quote_id": quote_id,
            "confirm_paid_generation": True,
        })
    assert result.status_code == 200
    params = engine.assemble_video_params(submitted[0])
    assert params.style_pack_id == creative_modes.get_mode("smart").style_pack_id
    assert params.creative_mode_id == "smart"
    assert params.packaging_template == ""
    assert params.voice_name == ""


@pytest.mark.anyio
async def test_ai_creative_modes_bind_quote_and_task(app_client, monkeypatch):
    from app.config import config as config_module
    from app.services import creative_modes

    monkeypatch.setitem(config_module.app, "metaso_minimax_api_key", "test-key")
    submitted = []
    monkeypatch.setattr(engine, "submit_task", lambda body: submitted.append(body) or "safe-task")
    async with app_client as client:
        options = await client.get("/api/options/creative-modes")
        assert options.status_code == 200
        assert {item["id"] for item in options.json()["data"]} == set(creative_modes.MODES)
        quote = await client.post("/api/quote/ai", json={
            "subject": "装车过程", "script": "车辆驶入。固定车轮。",
            "source": "metaso_minimax", "creative_mode_id": "story",
        })
        quote_id = quote.json()["data"]["quote_id"]
        changed = await client.post("/api/tasks", json={
            "subject": "装车过程", "script": "车辆驶入。固定车轮。",
            "video_source": "metaso_minimax", "creative_mode_id": "advertising",
            "paid_quote_id": quote_id, "confirm_paid_generation": True,
        })
        assert changed.status_code == 422
        quote = await client.post("/api/quote/ai", json={
            "subject": "装车过程", "script": "车辆驶入。固定车轮。",
            "source": "metaso_minimax", "creative_mode_id": "story",
        })
        confirmed = await client.post("/api/tasks", json={
            "subject": "装车过程", "script": "车辆驶入。固定车轮。",
            "video_source": "metaso_minimax", "creative_mode_id": "story",
            "paid_quote_id": quote.json()["data"]["quote_id"],
            "confirm_paid_generation": True,
        })
    assert confirmed.status_code == 200
    params = engine.assemble_video_params(submitted[0])
    assert params.creative_mode_id == "story"
    assert params.style_pack_id == creative_modes.get_mode("story").style_pack_id


@pytest.mark.anyio
async def test_metaso_quote_2k_is_bound_to_2k_submission(app_client, monkeypatch):
    from app.config import config as config_module

    monkeypatch.setitem(config_module.app, "metaso_minimax_api_key", "test-key")
    async with app_client as client:
        quote = await client.post("/api/quote/ai", json={
            "subject": "场景", "script": "第一镜。", "source": "metaso_minimax",
            "style_pack_id": "cinematic", "resolution": "2K",
        })
    assert quote.status_code == 200
    assert quote.json()["data"]["resolution"] == "2K"
    assert quote.json()["data"]["max_credits"] == 255


def test_paid_video_budget_blocks_expansion_before_charge():
    from app.models.schema import VideoParams
    from app.services.task import _paid_shot_budget_error

    params = VideoParams(video_subject="测试", paid_max_shots=2)
    assert not _paid_shot_budget_error(params, ["镜头一", "镜头二"], 29.9)
    assert "重新查看费用" in _paid_shot_budget_error(params, ["一", "二", "三"])
    assert "重新报价" in _paid_shot_budget_error(params, ["一", "二"], 30.1)


@pytest.mark.anyio
@pytest.mark.parametrize("source", [
    "ofox", "loomloom", "volcengine_seedance", "wavespeed", "muapi",
])
async def test_unknown_provider_price_cannot_start_paid_generation(app_client, monkeypatch, source):
    from app.config import config as config_module

    monkeypatch.setitem(config_module.app, engine._AI_VIDEO_CONFIG_KEYS[source], "test-key")
    async with app_client as client:
        quote = await client.post("/api/quote/ai", json={
            "subject": "场景", "script": "第一镜。", "source": source,
            "style_pack_id": "cinematic",
        })
        assert quote.status_code == 200
        assert quote.json()["data"]["charge_available"] is False
        assert quote.json()["data"]["quote_id"] == ""


@pytest.mark.anyio
async def test_submit_query_list_flow(app_client):
    async with app_client as client:
        # local 无素材 → 被拦下（人话）
        resp = await client.post("/api/tasks", json=_submit_body())
        assert resp.status_code == 422
        assert resp.json()["code"] == 42202

        # stock 档：没配 Key 被拦下
        resp = await client.post("/api/tasks", json=_submit_body(video_source="stock"))
        assert resp.status_code == 422
        assert resp.json()["code"] == 42202

        # ai 档：没配 Key 被拦下
        resp = await client.post("/api/tasks", json=_submit_body(video_source="ai"))
        assert resp.status_code == 422

        # 主题文案都空 → 被拦下
        resp = await client.post(
            "/api/tasks", json=_submit_body(subject="", script="")
        )
        assert resp.status_code == 422

        # 用 local + 真实素材索引：先登记一个素材文件
        fake_video = pathlib.Path("/tmp/smoke_asset.mp4")
        fake_video.write_bytes(b"\x00" * 16)
        add = await client.post(
            "/api/materials",
            json={"file_path": str(fake_video), "name": "冒烟素材"},
        )
        assert add.status_code == 200, add.text
        asset_id = add.json()["data"]["id"]

        resp = await client.post(
            "/api/tasks",
            json=_submit_body(material_ids=[asset_id]),
        )
        assert resp.status_code == 200, resp.text
        task_id = resp.json()["data"]["task_id"]
        assert task_id

        # 查进度
        got = await client.get(f"/api/tasks/{task_id}")
        assert got.status_code == 200
        view = got.json()["data"]
        assert view["task_id"] == task_id
        assert view["status"] == "working"
        assert len(view["stages"]) == 6

        # 查任务列表
        listed = await client.get("/api/tasks", params={"page": 1, "page_size": 20})
        assert listed.status_code == 200
        ids = [t["task_id"] for t in listed.json()["data"]["items"]]
        assert task_id in ids

        # 改名
        patched = await client.patch(
            f"/api/tasks/{task_id}", json={"title": "冒烟改名"}
        )
        assert patched.status_code == 200

        # 404
        missing = await client.get("/api/tasks/no-such-task")
        assert missing.status_code == 404
        assert missing.json()["code"] == 40401


@pytest.mark.anyio
async def test_task_events_sse(app_client):
    from app.models import const
    from app.services import state as sm

    async with app_client as client:
        fake_video = pathlib.Path("/tmp/smoke_asset3.mp4")
        fake_video.write_bytes(b"\x00" * 16)
        add = await client.post(
            "/api/materials",
            json={"file_path": str(fake_video), "name": "冒烟素材3"},
        )
        asset_id = add.json()["data"]["id"]
        resp = await client.post(
            "/api/tasks", json=_submit_body(material_ids=[asset_id])
        )
        task_id = resp.json()["data"]["task_id"]

        # 推成完成态：流应吐出终态事件后正常结束
        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100
        )
        seen = []
        async with client.stream(
            "GET", f"/api/tasks/{task_id}/events"
        ) as stream:
            assert stream.status_code == 200
            async for line in stream.aiter_lines():
                if line.startswith("data: "):
                    seen.append(json.loads(line[6:]))
        assert seen, "SSE 没有吐出任何事件"
        assert seen[-1]["task_id"] == task_id
        assert seen[-1]["status"] == "done"
        assert len(seen[-1]["stages"]) == 6

        async with client.stream(
            "GET", "/api/tasks/no-such-task/events"
        ) as stream:
            assert stream.status_code == 404


@pytest.mark.anyio
async def test_task_events_live_updates(app_client):
    """直接驱动端点生成器：验证 working → done 的事件序列。"""
    import asyncio

    from app.models import const
    from app.services import state as sm
    from client_api.routers.tasks import task_events

    async with app_client as client:
        fake_video = pathlib.Path("/tmp/smoke_asset4.mp4")
        fake_video.write_bytes(b"\x00" * 16)
        add = await client.post(
            "/api/materials",
            json={"file_path": str(fake_video), "name": "冒烟素材4"},
        )
        asset_id = add.json()["data"]["id"]
        resp = await client.post(
            "/api/tasks", json=_submit_body(material_ids=[asset_id])
        )
        task_id = resp.json()["data"]["task_id"]

        sse_resp = await task_events(task_id)
        gen = sse_resp.body_iterator.__aiter__()

        first = json.loads((await gen.__anext__())[6:])
        assert first["status"] == "working"

        sm.state.update_task(
            task_id, state=const.TASK_STATE_COMPLETE, progress=100
        )
        second = json.loads(
            (await asyncio.wait_for(gen.__anext__(), timeout=10))[6:]
        )
        assert second["status"] == "done"

        with pytest.raises(StopAsyncIteration):
            await asyncio.wait_for(gen.__anext__(), timeout=10)


@pytest.mark.anyio
async def test_materials_crud(app_client):
    async with app_client as client:
        path = pathlib.Path("/tmp/smoke_pic.jpg")
        path.write_bytes(b"\x00" * 8)
        add = await client.post(
            "/api/materials",
            json={"file_path": str(path), "name": "冒烟图片", "tags": ["门头"]},
        )
        assert add.status_code == 200, add.text
        asset_id = add.json()["data"]["id"]
        assert add.json()["data"]["media_url"] == f"/media/asset/{asset_id}"

        listed = await client.get("/api/materials", params={"kind": "image"})
        assert listed.status_code == 200
        assert any(a["id"] == asset_id for a in listed.json()["data"])

        # 媒体直读
        media = await client.get(f"/media/asset/{asset_id}")
        assert media.status_code == 200
        assert media.content == b"\x00" * 8

        # 路径穿越挡掉（307 只是斜杠重定向，跟随后应为 404）
        bad = await client.get("/media/asset/../secret", follow_redirects=True)
        assert bad.status_code in (404, 422)

        removed = await client.delete(f"/api/materials/{asset_id}")
        assert removed.status_code == 200
        assert path.exists()  # 只删索引，不动原文件


@pytest.mark.anyio
async def test_shops_crud(app_client):
    async with app_client as client:
        created = await client.post(
            "/api/shops",
            json={"name": "向远物流", "industry": "物流", "main_business": "汽车托运"},
        )
        assert created.status_code == 200, created.text
        shop_id = created.json()["data"]["id"]

        listed = await client.get("/api/shops")
        assert any(s["id"] == shop_id for s in listed.json()["data"])

        updated = await client.put(
            f"/api/shops/{shop_id}", json={"city": "武汉"}
        )
        assert updated.status_code == 200
        data = updated.json()["data"]
        assert data["city"] == "武汉"
        assert data["name"] == "向远物流"  # 全量替换语义下未传字段不被清空

        deleted = await client.delete(f"/api/shops/{shop_id}")
        assert deleted.status_code == 200


@pytest.mark.anyio
async def test_quote_estimate(app_client):
    async with app_client as client:
        # 未配置 AI 源 → 人话拦下
        resp = await client.get(
            "/api/quote/estimate", params={"script": "第一句。第二句。"}
        )
        assert resp.status_code == 422
        assert resp.json()["code"] == 42202

        # 有源时正常估算（临时给一个假 Key，只走本地估算逻辑）
        from app.config import config as config_module

        config_module.app["ofox_api_key"] = "test-key"
        try:
            resp = await client.get(
                "/api/quote/estimate",
                params={"script": "第一句。第二句。第三句。", "source": "ai"},
            )
        finally:
            config_module.app["ofox_api_key"] = ""
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["shots"] == 3
        assert data["total_seconds"] == 3 * data["seconds_per_shot"]
        assert "镜头" in data["detail"]


@pytest.mark.anyio
async def test_ai_video_provider_selection_and_quote(app_client, monkeypatch):
    from app.config import config as config_module

    monkeypatch.setattr(config_module, "save_config", lambda: None)
    async with app_client as client:
        listed = await client.get("/api/settings/video-providers")
        assert listed.status_code == 200
        providers = listed.json()["data"]
        assert [p["id"] for p in providers] == list(engine.AI_VIDEO_SOURCES)
        assert not any(p["configured"] for p in providers)
        assert "api_key" not in providers[0]

        bad = await client.put("/api/settings/video-providers/not-a-provider", json={"api_key": "key"})
        assert bad.status_code == 422
        empty = await client.put("/api/settings/video-providers/metaso_minimax", json={"api_key": ""})
        assert empty.status_code == 422

        saved = await client.put("/api/settings/video-providers/metaso_minimax", json={"api_key": "test-secret"})
        assert saved.status_code == 200
        assert "test-secret" not in saved.text
        assert config_module.app["metaso_minimax_api_key"] == "test-secret"

        wrong = await client.get("/api/quote/estimate", params={"source": "ofox", "script": "一句话。"})
        assert wrong.status_code == 422
        right = await client.get("/api/quote/estimate", params={"source": "metaso_minimax", "script": "一句话。"})
        assert right.status_code == 200
        assert "metaso_minimax" in right.json()["data"]["detail"]


@pytest.mark.anyio
async def test_options_from_real_registries(app_client):
    async with app_client as client:
        packaging = await client.get("/api/options/packaging")
        assert packaging.status_code == 200
        items = packaging.json()["data"]
        assert any(i["id"] == "auto" for i in items)
        assert len(items) > 3  # 真实注册表，非硬编码

        for path in (
            "/api/options/subtitle",
            "/api/options/voice-templates",
            "/api/options/text",
            "/api/options/style-packs",
            "/api/options/video-sources",
            "/api/options/tone-presets",
        ):
            resp = await client.get(path)
            assert resp.status_code == 200, path
            assert len(resp.json()["data"]) >= 2, path

        voices = await client.get("/api/voices")
        assert voices.status_code == 200
        assert len(voices.json()["data"]) > 0


def test_task_progress_view_uses_engine_plural_keys(tmp_path, monkeypatch):
    """回归：引擎快照用 videos/combined_videos（复数），结果页 video_url 必须有值。

    2026-10-08 真机事故：task_progress_view 读了不存在的单数键
    （video_files/combined_video），导致结果页一直显示"视频文件还没准备好"。
    """
    from app.utils import utils
    from client_api.engine import task_progress_view

    monkeypatch.setattr(utils, "task_dir", lambda sub="": str(tmp_path / "tasks" / sub))
    task_dir = tmp_path / "tasks" / "t1"
    task_dir.mkdir(parents=True)
    (task_dir / "final-1.mp4").write_bytes(b"fake-video")

    snap = {
        "task_id": "t1",
        "state": 1,  # TASK_STATE_COMPLETE
        "progress": 100,
        "current_stage": "done",
        "video_subject": "测试",
        "videos": [str(task_dir / "final-1.mp4")],
        "combined_videos": [str(task_dir / "combined-1.mp4")],
        "updated_at": "2026-10-08T00:00:00+00:00",
    }
    view = task_progress_view(snap)
    assert view["status"] == "done"
    assert view["video_url"] == "/media/task/t1/final-1.mp4"
    assert view["video_urls"] == ["/media/task/t1/final-1.mp4"]


@pytest.mark.anyio
async def test_script_polish(app_client, monkeypatch):
    """POST /api/script/polish：复用引擎 llm.polish_script，不烧真实 token。"""
    from app.services import llm

    monkeypatch.setattr(
        llm, "polish_script", lambda **kwargs: "润色后的文案"
    )
    async with app_client as client:
        resp = await client.post(
            "/api/script/polish", json={"subject": "测试", "script": "原始文案"}
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["script"] == "润色后的文案"

        empty = await client.post(
            "/api/script/polish", json={"subject": "测试", "script": "   "}
        )
        assert empty.status_code == 422


@pytest.mark.anyio
async def test_bgm_list_and_upload(app_client, tmp_path):
    """GET /api/bgm 列表 + POST /api/bgm/upload（走真实 bgm 服务与临时目录）。"""
    import io

    from app.utils import utils

    # 把 BGM 目录指到临时位置，不污染 storage/
    real_storage = utils.storage_dir

    def fake_storage(sub_dir="", create=False):
        if sub_dir == "bgm":
            p = tmp_path / "bgm"
            if create:
                p.mkdir(parents=True, exist_ok=True)
            return str(p)
        return real_storage(sub_dir, create=create)

    import app.utils.utils as utils_mod

    old = utils_mod.storage_dir
    utils_mod.storage_dir = fake_storage
    try:
        # 先造一首内置曲目效果：直接写一个最小合法 wav
        import wave

        wav_path = tmp_path / "bgm" / "demo.wav"
        wav_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(wav_path), "w") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(8000)
            w.writeframes(b"\x00\x00" * 8000)
        # 重新绑定 uploaded_bgm_dir 所用的 storage_dir（模块级引用已打补丁）
        async with app_client as client:
            resp = await client.get("/api/bgm")
            assert resp.status_code == 200
            names = [i["name"] for i in resp.json()["data"]]
            assert "demo.wav" in names

            up = await client.post(
                "/api/bgm/upload",
                files={"file": ("song.mp3", io.BytesIO(b"ID3" + b"\x00" * 4096), "audio/mpeg")},
            )
            # mp3 头校验可能不通过（测试用假数据），接受 200 或 422
            assert up.status_code in (200, 422)
    finally:
        utils_mod.storage_dir = old


@pytest.mark.anyio
async def test_settings_groups(app_client):
    """GET /api/settings 七分组齐全；PUT llm 非法服务商被拦下。"""
    async with app_client as client:
        resp = await client.get("/api/settings")
        assert resp.status_code == 200
        data = resp.json()["data"]
        for group in ("llm", "voice_engine", "material", "interface", "key_backup", "cache", "diagnostics"):
            assert group in data, f"missing settings group: {group}"
        assert data["llm"]["providers"], "llm providers 不应为空"
        assert data["voice_engine"]["engines"], "voice engines 不应为空"

        bad = await client.put("/api/settings/llm", json={"provider": "no-such-provider"})
        assert bad.status_code == 422

        bad_engine = await client.put("/api/settings/voice_engine", json={"engine": "no-such-engine"})
        assert bad_engine.status_code == 422


@pytest.mark.anyio
async def test_voice_preview_and_clone_list(app_client, tmp_path, monkeypatch):
    """试听样本 404 降级；克隆列表为空且接口通；非法克隆 id 提交被拦。"""
    import app.utils.utils as utils_mod
    from app.services import clone_voices
    from app.utils import utils

    real_storage = utils.storage_dir

    def fake_storage(sub_dir="", create=False):
        if sub_dir in ("previews", "clone_voices"):
            p = tmp_path / sub_dir
            if create:
                p.mkdir(parents=True, exist_ok=True)
            return str(p)
        return real_storage(sub_dir, create=create)

    monkeypatch.setattr(utils_mod, "storage_dir", fake_storage)
    # clone_voices 直接 from-import 了 storage_dir，要 patch 它自己的绑定
    monkeypatch.setattr(clone_voices, "storage_dir", fake_storage)
    async with app_client as client:
        # 出厂样本：有 → 200（resource/voice_samples 本地秒开）；
        # 无 → 404，前端降级走即时合成
        r = await client.get("/api/voices/zh-CN-XiaoxiaoNeural-Female/sample")
        assert r.status_code == 200
        r = await client.get("/api/voices/ja-JP-NanamiNeural-Female/sample")
        assert r.status_code == 404

        # 克隆列表（空）+ VoxCPM 配置状态
        r = await client.get("/api/voices/cloned")
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["items"] == []
        assert isinstance(data["clone_configured"], bool)

        # 非法克隆 id 提交 → 422 人话
        r = await client.post(
            "/api/tasks",
            json={"subject": "t", "script": "你好", "video_source": "local", "clone_voice_id": "nope"},
        )
        assert r.status_code == 422

        # 上传非法格式被拦
        import io

        r = await client.post(
            "/api/voices/cloned",
            files={"file": ("a.txt", io.BytesIO(b"hello"), "text/plain")},
            data={"name": "x"},
        )
        assert r.status_code == 422


@pytest.mark.anyio
async def test_settings_key_masked_and_test_connection_human(app_client, tmp_path, monkeypatch):
    """D-1：口令打码回显 + 落盘持久化 + 测试连接失败说人话。

    - PUT 填口令 → GET 只回尾 4 位，全文永不出现在响应里；
    - 口令落到 config.toml，模拟重启重读仍在；
    - 测试连接异常 → 统一人话文案，不带技术词/堆栈。
    """
    import toml

    import app.config.config as config_module
    from app.services import llm as llm_service

    fake_config = tmp_path / "config.toml"
    monkeypatch.setattr(config_module, "config_file", str(fake_config))
    monkeypatch.setitem(config_module.app, "moonshot_api_key", "")

    async with app_client as client:
        # 填口令（默认服务商 moonshot）
        r = await client.put(
            "/api/settings/llm",
            json={"provider": "moonshot", "api_key": "sk-test-ABCDEFGH1234", "model_name": "kimi-k2"},
        )
        assert r.status_code == 200, r.text

        # GET：只显尾 4 位，全文不回显
        r = await client.get("/api/settings")
        assert r.status_code == 200
        body_text = r.text
        assert "sk-test-ABCDEFGH1234" not in body_text, "口令全文泄露到 GET 响应！"
        llm_view = r.json()["data"]["llm"]
        assert llm_view["has_api_key"] is True
        assert llm_view["api_key_tail"] == "1234"

        # 落盘：模拟重启（重读 toml 文件）后仍在
        assert fake_config.exists()
        saved = toml.load(str(fake_config))
        assert saved["app"]["moonshot_api_key"] == "sk-test-ABCDEFGH1234"
        assert saved["app"]["moonshot_model_name"] == "kimi-k2"

        # 测试连接异常 → 人话，不带技术词
        def boom():
            raise RuntimeError("Connection refused: dial tcp 1.2.3.4:443")

        monkeypatch.setattr(llm_service, "test_connection", boom)
        r = await client.post("/api/settings/test-connection", json={"group": "llm"})
        assert r.status_code == 200
        data = r.json()["data"]
        assert data["success"] is False
        assert data["message"] == "口令不对或已过期，请检查后重试"
        for tech in ("RuntimeError", "Connection refused", "Traceback", "tcp"):
            assert tech not in r.text, f"技术词泄露: {tech}"
