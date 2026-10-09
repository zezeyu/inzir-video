#!/usr/bin/env python3
"""预生成 8 个常用音色的试听音频，打包进前端（desktop-web/public/voice-previews/）。

用法（在用户 Mac 上跑，Azure 通道正常的地方）：
    cd /Users/heze/github/inzir-video && .venv/bin/python scripts/generate_voice_previews.py

生成后前端优先放本地文件，不走网络合成。
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

from app.services import voice  # noqa: E402

# 8 个常用音色（与 voiceMeta.ts 的 AVATAR_BY_VOICE 对应）
VOICES = [
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunjianNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-YunxiaNeural",
    "zh-CN-YunyangNeural",
    "zh-CN-liaoning-XiaobeiNeural",
    "zh-CN-shaanxi-XiaoniNeural",
]

PREVIEW_TEXT = "你好，我是引知智影的配音，试试我的声音吧。"
OUT_DIR = REPO / "desktop-web" / "public" / "voice-previews"


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ok = 0
    for vid in VOICES:
        out = OUT_DIR / f"{vid}.mp3"
        if out.is_file() and out.stat().st_size > 0:
            print(f"跳过（已存在）: {vid}")
            ok += 1
            continue
        try:
            # 与配音同一通道：parse 后调 tts
            name = voice.parse_voice_name(vid)
            sub = voice.tts(PREVIEW_TEXT, name, 1.0, str(out))
            if sub is not None and out.is_file() and out.stat().st_size > 0:
                print(f"OK: {vid} ({out.stat().st_size} 字节)")
                ok += 1
            else:
                print(f"失败（无输出）: {vid}")
        except Exception as exc:  # noqa: BLE001
            print(f"失败: {vid}: {exc}")
    print(f"\n完成 {ok}/{len(VOICES)}")
    return 0 if ok == len(VOICES) else 1


if __name__ == "__main__":
    raise SystemExit(main())
