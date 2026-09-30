#!/usr/bin/env python3
"""模板快速测试台：固定素材 + 5 秒旁白，专测模板视觉（迭代快）。"""
import os
import sys
import time

os.environ.setdefault("INZIR_STORAGE_DIR", "/Users/heze/Documents/引知智影/storage")
sys.path.insert(0, "/Applications/引知智影.app/Contents/Resources")

from app.models.schema import MaterialInfo, VideoAspect, VideoParams
from app.services import task

SCRIPT = os.environ.get("TPL_SCRIPT", "东北到三亚托运汽车，现在什么价？")
SRC = os.environ.get("TPL_SRC", "/Users/heze/github/inzir-video/.analysis/probe_materials/IMG_7075.mov")
tag = sys.argv[1] if len(sys.argv) > 1 else "a"

params = VideoParams(
    video_subject="东北到三亚托运汽车价格",
    video_script=SCRIPT,
    video_terms=["汽车托运", "东北到三亚"],
    video_source="local",
    video_materials=[MaterialInfo(provider="local", url=SRC)],
    video_aspect=VideoAspect.portrait,
    video_language="zh-CN",
    subtitle_enabled=True,
    subtitle_template="auto",
    video_count=1,
    bgm_type="",
    video_clip_duration=5,
)

_override = os.environ.get("TPL_TITLE_STYLE", "")
if _override:
    from app.services.text_templates import CATEGORY_TEXT_TEMPLATE

    for _k in list(CATEGORY_TEXT_TEMPLATE):
        CATEGORY_TEXT_TEMPLATE[_k] = _override

task_id = f"tpl-{tag}"
t0 = time.time()
task.start(task_id=task_id, params=params, allow_server_file_input=True)
print(f"probe-{tag} done in {time.time()-t0:.0f}s", flush=True)
