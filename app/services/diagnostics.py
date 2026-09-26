"""一键诊断与日志导出。

诊断包用于远程售后。安全基线（PRD 4.5 / 架构 §7）：任何 Provider Key、
令牌或密码都不得出现在诊断包中；素材和成片文件不打包。
"""

from __future__ import annotations

import io
import json
import platform
import re
import shutil
import sys
import zipfile
from datetime import datetime, timezone

# 配置项名称中含这些词的值一律视为机密。
SECRET_KEY_PATTERN = re.compile(
    r"(key|token|secret|password|credential|passwd)", re.IGNORECASE
)
# 常见密钥/令牌的值形态，用于对自由文本（日志）做二次脱敏。
SECRET_VALUE_PATTERN = re.compile(
    r"(?i)("
    r"(?:sk|pk|ak|ghp|gho|xoxb|xoxp)[-_][A-Za-z0-9\-_]{8,}"
    r"|Bearer\s+[A-Za-z0-9\-._~+/]{8,}"
    r"|api[_-]?key[\"'\s:=]+[A-Za-z0-9\-_]{8,}"
    r")"
)
MASK = "******"


def mask_secret_value(value) -> str:
    """把机密值替换为固定掩码，长度信息也不泄漏。"""
    return MASK


def mask_config(mapping):
    """递归脱敏配置：机密字段的值替换为掩码，自由文本二次扫描。"""
    if isinstance(mapping, dict):
        masked = {}
        for key, value in mapping.items():
            if isinstance(value, (dict, list)):
                masked[key] = mask_config(value)
            elif SECRET_KEY_PATTERN.search(str(key)) and str(value or "").strip():
                masked[key] = mask_secret_value(value)
            elif isinstance(value, str):
                masked[key] = mask_text(value)
            else:
                masked[key] = value
        return masked
    if isinstance(mapping, list):
        return [mask_config(item) for item in mapping]
    return mapping


def mask_text(text: str) -> str:
    """对自由文本做机密形态二次脱敏（日志等）。"""
    return SECRET_VALUE_PATTERN.sub(MASK, str(text or ""))


def _secret_key_status(config_app: dict) -> list[dict]:
    """列出机密配置项的“是否已配置”状态，只输出名称与布尔值。"""
    status = []
    for key in sorted(config_app):
        if not SECRET_KEY_PATTERN.search(str(key)):
            continue
        status.append(
            {
                "name": str(key),
                "configured": bool(str(config_app.get(key) or "").strip()),
            }
        )
    return status


def collect_diagnostics(
    *,
    project_name: str,
    project_version: str,
    config_app: dict,
    config_system: dict,
    ffmpeg_ready: bool,
    ffmpeg_binary: str = "",
    task_summaries: list[dict] | None = None,
) -> dict:
    """收集诊断信息。所有配置值经 `mask_config` 脱敏后才进入结果。"""
    tasks = list(task_summaries or [])
    state_counts: dict[str, int] = {}
    recent_failures = []
    for task in tasks:
        state = str(task.get("state") or task.get("filter_key") or "unknown")
        state_counts[state] = state_counts.get(state, 0) + 1
        if task.get("failed_stage") or task.get("error"):
            recent_failures.append(
                {
                    "task_id": str(task.get("task_id") or ""),
                    "failed_stage": str(task.get("failed_stage") or ""),
                    "error": mask_text(str(task.get("error") or ""))[:200],
                }
            )

    try:
        usage = shutil.disk_usage(".")
        disk = {
            "free_gb": round(usage.free / (1024**3), 1),
            "total_gb": round(usage.total / (1024**3), 1),
        }
    except OSError:
        disk = {"free_gb": None, "total_gb": None}

    key_status = _secret_key_status(dict(config_app or {}))
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {"name": project_name, "version": str(project_version)},
        "environment": {
            "platform": platform.platform(),
            "python": sys.version.split()[0],
            "machine": platform.machine(),
        },
        "ffmpeg": {
            "ready": bool(ffmpeg_ready),
            "binary": str(ffmpeg_binary or ""),
        },
        "disk": disk,
        "provider_keys": {
            "total": len(key_status),
            "configured": sum(1 for item in key_status if item["configured"]),
            "items": key_status,
        },
        "tasks": {
            "total": len(tasks),
            "states": state_counts,
            "recent_failures": recent_failures[:10],
        },
        "config": mask_config(dict(config_app or {})),
        "system_config": mask_config(dict(config_system or {})),
    }


def build_diagnostics_zip(diagnostics: dict, log_lines: list[str] | None = None) -> bytes:
    """打包诊断信息与最近日志，返回 zip 字节流（内容已脱敏）。"""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "diagnostics.json",
            json.dumps(diagnostics, ensure_ascii=False, indent=2, default=str),
        )
        log_text = mask_text("\n".join(str(line) for line in (log_lines or [])))
        archive.writestr("recent-log.txt", log_text or "(no log output)")
        archive.writestr(
            "README.txt",
            "引知智影诊断包\n"
            "- diagnostics.json：环境、密钥配置状态（已脱敏）与任务概况\n"
            "- recent-log.txt：最近的程序日志（已脱敏）\n"
            "本包不包含素材、成片或可恢复的密钥值，可直接发送给售后。\n",
        )
    return buffer.getvalue()


def read_log_tail(log_dir: str, max_lines: int = 200) -> list[str]:
    """读取最新日志文件的尾部行（按时间取最新一个日志文件）。"""
    from pathlib import Path

    directory = Path(log_dir)
    if not directory.is_dir():
        return []
    log_files = sorted(
        directory.glob("*.log*"),
        key=lambda path: path.stat().st_mtime if path.is_file() else 0,
        reverse=True,
    )
    for log_file in log_files:
        if not log_file.is_file():
            continue
        try:
            lines = log_file.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        return lines[-max_lines:]
    return []
