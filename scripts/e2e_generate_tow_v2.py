#!/usr/bin/env python3
"""对比版：爆款种草花字模板：用真实密钥 + 桌面拖车素材 + 客户脚本生成一条完整视频。"""
import os
import sys
import time

os.environ.setdefault("INZIR_STORAGE_DIR", "/Users/heze/Documents/引知智影/storage")
sys.path.insert(0, "/Applications/引知智影.app/Contents/Resources")

from app.models.schema import MaterialInfo, VideoAspect, VideoParams
from app.services import task
from app.services.local_library import LocalLibrary

SCRIPT = (
    "东北到三亚托运汽车，现在什么价？别人家都让你打电话问，我今天直接报给你。"
    "天儿一凉，不少东北的叔叔阿姨开始琢磨去海南过冬了。人坐飞机过去就行，"
    "车真没必要自己开，三四千公里呢。"
    "沈阳到三亚，3100到3400；哈尔滨到三亚，3200到3500；"
    "长春到三亚，3300到3600；大庆到三亚，3300到3700。"
    "基本就是这个区间，具体看车型和时间，上下差不了太多。"
    "上门取车，送到家门口，每台车自带20万运输险。"
    "自己开过去油钱过路费也得不少，人还得遭好几天罪。"
    "还想知道哪儿到哪儿的价？打在评论区。"
)

library = LocalLibrary()
assets = [a for a in library.list_local_assets() if a.is_available]
videos = [a for a in assets if a.kind == "video"][:16]
images = [a for a in assets if a.kind == "image"][:8]
materials = [MaterialInfo(provider="local", url=a.file_path) for a in videos + images]
print(f"素材：视频 {len(videos)} 条，照片 {len(images)} 张", flush=True)

params = VideoParams(
    video_subject="东北到三亚托运汽车价格",
    video_script=SCRIPT,
    video_terms=["汽车托运", "轿车托运", "东北到三亚", "拖车运输"],
    video_source="local",
    video_materials=materials,
    video_aspect=VideoAspect.portrait,
    video_language="zh-CN",
    voice_name="zh-CN-YunxiNeural",
    subtitle_enabled=True,
    subtitle_template="viral_seeding",
    voice_template="friendly_owner",
    video_count=1,
    match_materials_to_script=True,
)

task_id = "e2e-tow-002"
print(f"提交任务 {task_id} …", flush=True)
t0 = time.time()
result = task.start(task_id=task_id, params=params)
print(f"start 返回: {result}", flush=True)

# 流水线跑在后台线程里，进程必须活着；轮询到出片或失败
from app.utils import utils

task_dir = utils.task_dir(task_id)
deadline = time.time() + 20 * 60
last_state = ""
while time.time() < deadline:
    time.sleep(5)
    try:
        info = task.query(task_id) or {}
        state = str(info.get("state") or info.get("status") or "")
        if state and state != last_state:
            print(f"[{time.time()-t0:5.0f}s] 状态: {state}", flush=True)
            last_state = state
        if state.lower() in {"done", "completed", "failed", "error"}:
            break
    except Exception as exc:  # noqa: BLE001
        print("query 异常:", exc, flush=True)

print(f"流水线结束，耗时 {time.time() - t0:.0f} 秒", flush=True)
if os.path.isdir(task_dir):
    for name in sorted(os.listdir(task_dir)):
        fp = os.path.join(task_dir, name)
        if os.path.isfile(fp):
            print(f"  {name}  {os.path.getsize(fp)//1024} KB", flush=True)
