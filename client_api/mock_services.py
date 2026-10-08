"""开发用模拟服务（附录 D-4）：沙盒没真 key 时的全链联调用。

仅测试环境启用（INZIR_MOCK_SERVICES=1 或测试里 monkeypatch）：
- 假 LLM：回固定文案
- 假 TTS：生成静音 wav 占位
- 假克隆：直接返回样本本身

生产环境永不启用。明早换真 key 就是真出片。
"""

from __future__ import annotations

import io
import os
import wave

MOCK_SCRIPT = "海口到北京 2700 公里，1800 元搞定。汽车托运，安全省心。"


def is_mock_enabled() -> bool:
    return os.getenv("INZIR_MOCK_SERVICES", "") == "1"


def mock_generate_script(*args, **kwargs) -> str:
    """假 LLM：回固定文案。"""
    return MOCK_SCRIPT


def mock_polish_script(*args, **kwargs) -> str:
    """假 LLM 润色：原样返回。"""
    # 真实调用：polish_script(video_subject=..., video_script=..., app_config=...)
    if "video_script" in kwargs and isinstance(kwargs["video_script"], str):
        return kwargs["video_script"]
    if len(args) >= 3 and isinstance(args[2], str):
        return args[2]
    return MOCK_SCRIPT


def make_silent_wav(duration_seconds: float = 3.0, sample_rate: int = 16000) -> bytes:
    """生成静音 wav（假 TTS 占位）。"""
    n_frames = int(duration_seconds * sample_rate)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(b"\x00\x00" * n_frames)
    return buf.getvalue()


def mock_tts(text: str, voice_name: str = "", voice_rate: float = 1.0,
             voice_file: str = "", **kwargs) -> object:
    """假 TTS：写静音 wav，返回最小 SubMaker 兼容对象。

    签名对齐 voice.tts(text, voice_name, voice_rate, voice_file, ...)，
    位置/关键字调用都能接住。
    """
    # 兼容旧式 mock_tts(text, voice_file) 调用
    if not voice_file and voice_name and "/" in voice_name:
        voice_file = voice_name
    if not voice_file:
        import tempfile
        voice_file = tempfile.mktemp(suffix=".wav")
    wav_bytes = make_silent_wav(duration_seconds=max(1.0, len(text or "") / 4.0))
    with open(voice_file, "wb") as f:
        f.write(wav_bytes)

    class _MockSubMaker:
        def __init__(self, path: str):
            self._path = path

        def get_audio_file(self):
            return self._path

    return _MockSubMaker(voice_file)


def mock_voxcpm_tts(text: str, voice_file: str, reference_audio: bytes | None = None, **kwargs) -> object:
    """假克隆：直接返回样本本身（或静音）。"""
    if reference_audio:
        with open(voice_file, "wb") as f:
            f.write(reference_audio)
    else:
        return mock_tts(text, voice_file, **kwargs)

    class _MockSubMaker:
        def __init__(self, path: str):
            self._path = path

        def get_audio_file(self):
            return self._path

    return _MockSubMaker(voice_file)
