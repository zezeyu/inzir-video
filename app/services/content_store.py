"""内容资源云化：字体 / 文字模板 / 背景音乐 / 配音 通过接口增量下载。

契约见 docs/CONTENT_API.md。设计原则：
- 离线可用是硬要求——任何网络/鉴权失败都静默跳过，本地资源照常工作；
- 幂等安装——按 asset id/version 去重，文件校验 sha256，失败丢弃重试；
- 注册即生效——字体落 resource/fonts，BGM 落 resource/songs，
  文字模板/配音动态注册进模板与配音表。
"""
import hashlib
import json
import os
import threading
import urllib.request

from loguru import logger

from app import utils

_STATE_FILE = "content_store.json"
_CHECK_LOCK = threading.Lock()
_DEFAULT_TIMEOUT = 20


def _state_path() -> str:
    return os.path.join(utils.storage_dir(), _STATE_FILE)


def _load_state() -> dict:
    try:
        with open(_state_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"manifest_version": 0, "assets": {}}


def _save_state(state: dict) -> None:
    try:
        with open(_state_path(), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"content store state save failed: {exc}")


def _api_base(config_app: dict) -> str:
    return str(config_app.get("content_api_base", "") or "").rstrip("/")


def _auth_token(config_app: dict) -> str:
    return str(config_app.get("content_service_token", "") or "")


def _http_json(url: str, token: str, timeout: int = _DEFAULT_TIMEOUT):
    request = urllib.request.Request(url)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _download(url: str, token: str, dest_path: str, sha256: str | None) -> bool:
    request = urllib.request.Request(url)
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                payload = response.read()
            if sha256:
                digest = hashlib.sha256(payload).hexdigest()
                if digest != sha256:
                    logger.warning(f"content asset sha256 mismatch: {url}")
                    continue
            os.makedirs(os.path.dirname(dest_path), exist_ok=True)
            with open(dest_path, "wb") as f:
                f.write(payload)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.debug(f"content download attempt {attempt + 1} failed: {exc}")
    return False


def _install_asset(asset: dict, token: str) -> str | None:
    """安装单个资产，返回落盘路径（失败返回 None）。"""
    asset_type = str(asset.get("type") or "")
    meta = asset.get("meta") or {}

    if asset_type == "font":
        filename = str(meta.get("filename") or "")
        dest = os.path.join(utils.resource_dir("fonts"), filename)
    elif asset_type == "bgm":
        filename = str(meta.get("filename") or "")
        dest = os.path.join(utils.resource_dir("songs"), filename)
    elif asset_type in ("text_template", "voice"):
        # 纯注册型资产：描述存在状态里，不落文件（如有预览/图标文件走 file_url）
        return asset.get("id")
    else:
        return None

    if not filename:
        return None
    if _download(str(asset.get("file_url") or ""), token, dest, asset.get("file_sha256")):
        return dest
    return None


def _register_text_template(meta: dict) -> None:
    template = meta.get("template") if isinstance(meta, dict) else None
    if not isinstance(template, dict) or not template.get("id"):
        return
    try:
        from app.services.text_templates import TEXT_TEMPLATES, TextTemplate

        TEXT_TEMPLATES[str(template["id"])] = TextTemplate(
            id=str(template["id"]),
            name_key=str(template.get("name_key") or template["id"]),
            font=str(template.get("font") or "MicrosoftYaHeiBold.ttc"),
            banner=str(template.get("banner") or "slant_bar"),
            bg_start=str(template.get("bg_start") or "#F0453A"),
            bg_end=str(template.get("bg_end") or "#C42B22"),
            text_color=str(template.get("text_color") or "#FFFFFF"),
            stroke_color=str(template.get("stroke_color") or "#000000"),
            stroke_width=float(template.get("stroke_width") or 2),
            accent=str(template.get("accent") or "#FFD246"),
            decorations=tuple(template.get("decorations") or ("star",)),
            animation=str(template.get("animation") or "slide_in"),
        )
        logger.info(f"content template registered: {template['id']}")
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"template register failed: {exc}")


def _register_voice(meta: dict) -> None:
    voice_name = str((meta or {}).get("voice_name") or "")
    if not voice_name:
        return
    try:
        from app.services.output_templates import VOICE_TEMPLATES, VoiceTemplate

        key = f"cloud_{voice_name}"
        VOICE_TEMPLATES[key] = VoiceTemplate(
            id=key,
            name_key=str(meta.get("display_name") or voice_name),
            voice_name=voice_name,
            voice_rate=float(meta.get("voice_rate") or 1.0),
            voice_volume=float(meta.get("voice_volume") or 1.0),
            tts_server=str(meta.get("tts_server") or "azure-tts-v1"),
        )
        logger.info(f"content voice registered: {voice_name}")
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"voice register failed: {exc}")


def check_for_updates(config_app: dict | None = None, force: bool = False) -> dict:
    """增量检查并安装内容资源。返回 {checked, installed, skipped, error}。

    任何失败都静默降级——内容资源永远不影响主流程。
    """
    if not _CHECK_LOCK.acquire(blocking=force):
        return {"checked": 0, "installed": 0, "skipped": 0, "error": "checking"}
    try:
        from app.config import config as config_module

        app_config = config_app or dict(getattr(config_module, "app", {}) or {})
        base = _api_base(app_config)
        token = _auth_token(app_config)
        if not base:
            return {"checked": 0, "installed": 0, "skipped": 0, "error": "no_api"}

        state = _load_state()
        manifest = _http_json(
            f"{base}/api/v1/assets/manifest?since_version={int(state.get('manifest_version', 0))}",
            token,
        )
        assets = manifest.get("assets") or []
        installed = 0
        skipped = 0
        for asset in assets:
            asset_id = str(asset.get("id") or "")
            version = int(asset.get("version") or 1)
            if not asset_id:
                continue
            if int(state["assets"].get(asset_id, {}).get("version", 0)) >= version:
                skipped += 1
                continue
            dest = _install_asset(asset, token)
            if dest is None and asset.get("type") not in ("text_template", "voice"):
                skipped += 1
                continue
            if asset.get("type") == "text_template":
                _register_text_template(asset.get("meta") or {})
            elif asset.get("type") == "voice":
                _register_voice(asset.get("meta") or {})
            state["assets"][asset_id] = {"version": version, "type": asset.get("type")}
            installed += 1

        state["manifest_version"] = int(manifest.get("version") or state.get("manifest_version", 0))
        _save_state(state)
        return {
            "checked": len(assets),
            "installed": installed,
            "skipped": skipped,
            "error": "",
        }
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"content store check failed (offline ok): {exc}")
        return {"checked": 0, "installed": 0, "skipped": 0, "error": str(exc)[:120]}
    finally:
        _CHECK_LOCK.release()


def check_for_updates_async(config_app: dict | None = None) -> None:
    """启动期静默检查（不阻塞界面）。"""
    threading.Thread(
        target=check_for_updates,
        args=(config_app,),
        daemon=True,
        name="content-store-check",
    ).start()
