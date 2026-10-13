"""P0 兑换码系统：后台生成兑换码（绑套餐）→ App 校验开通 → 写权益。

套餐 = 软件授权 + 赠送配音时长。套餐配置走 packages.json（后台可改，改价不发版）。
兑换码状态：unused（未用）/ used（已用），后台可查。
"""

import os
import json
import secrets
import string
from pathlib import Path
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

router = APIRouter(prefix="/api/license", tags=["license"])


def _license_dir() -> Path:
    base = os.environ.get("INZIR_DATA_DIR") or os.path.expanduser("~/.config/inzir-video")
    d = Path(base) / "licenses"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _codes_file() -> Path:
    return _license_dir() / "codes.json"


def _active_file() -> Path:
    return _license_dir() / "active.json"


def _packages_file() -> Path:
    return _license_dir() / "packages.json"


# 默认套餐（首次运行时写入 packages.json，之后走文件配置）
DEFAULT_PACKAGES = {
    "basic": {
        "id": "basic",
        "name": "基础版",
        "dubbing_hours": 10,
        "desc": "软件授权 + 10小时配音",
    },
    "pro": {
        "id": "pro",
        "name": "专业版",
        "dubbing_hours": 50,
        "desc": "软件授权 + 50小时配音",
    },
    "flagship": {
        "id": "flagship",
        "name": "旗舰版",
        "dubbing_hours": 200,
        "desc": "软件授权 + 200小时配音",
    },
}


def _load_packages() -> dict:
    f = _packages_file()
    if not f.exists():
        f.write_text(json.dumps(DEFAULT_PACKAGES, ensure_ascii=False, indent=2))
        return DEFAULT_PACKAGES
    try:
        return json.loads(f.read_text())
    except Exception:
        return DEFAULT_PACKAGES


def _load_codes() -> list:
    f = _codes_file()
    if not f.exists():
        return []
    try:
        return json.loads(f.read_text())
    except Exception:
        return []


def _save_codes(codes: list):
    _codes_file().write_text(json.dumps(codes, ensure_ascii=False, indent=2))


def _gen_code() -> str:
    """生成兑换码：INZIR-XXXX-XXXX-XXXX（去易混淆字符）。"""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    parts = ["".join(secrets.choice(alphabet) for _ in range(4)) for _ in range(3)]
    return "INZIR-" + "-".join(parts)


class RedeemRequest(BaseModel):
    code: str


class GenerateRequest(BaseModel):
    package_id: str
    count: int = 1
    note: str = ""


@router.get("/packages")
def list_packages():
    """套餐列表（后台可配）。"""
    return {"code": 0, "message": "ok", "data": list(_load_packages().values())}


@router.get("/status")
def license_status():
    """当前授权状态。"""
    f = _active_file()
    if not f.exists():
        return {"code": 0, "message": "ok", "data": {"activated": False}}
    try:
        data = json.loads(f.read_text())
        data["activated"] = True
        return {"code": 0, "message": "ok", "data": data}
    except Exception:
        return {"code": 0, "message": "ok", "data": {"activated": False}}


@router.post("/redeem")
def redeem(req: RedeemRequest):
    """兑换码校验开通 → 写入权益。"""
    code = req.code.strip().upper()
    if not code:
        raise HTTPException(400, "请输入兑换码")

    codes = _load_codes()
    found = None
    for c in codes:
        if c["code"] == code:
            found = c
            break

    if not found:
        raise HTTPException(400, "兑换码不存在，请检查输入")
    if found["status"] == "used":
        raise HTTPException(400, f"该兑换码已于 {found.get('used_at', '')} 使用")

    packages = _load_packages()
    pkg = packages.get(found["package_id"])
    if not pkg:
        raise HTTPException(500, f"兑换码绑定的套餐不存在：{found['package_id']}")

    # 标记已用
    found["status"] = "used"
    found["used_at"] = datetime.now().isoformat()
    _save_codes(codes)

    # 写入权益（累加配音时长）
    active = {}
    f = _active_file()
    if f.exists():
        try:
            active = json.loads(f.read_text())
        except Exception:
            active = {}
    active["package_id"] = pkg["id"]
    active["package_name"] = pkg["name"]
    active["dubbing_hours_total"] = active.get("dubbing_hours_total", 0) + pkg["dubbing_hours"]
    active["activated_at"] = datetime.now().isoformat()
    active["last_code"] = code
    f.write_text(json.dumps(active, ensure_ascii=False, indent=2))

    return {
        "code": 0,
        "message": f"开通成功：{pkg['name']}（+{pkg['dubbing_hours']}小时配音）",
        "data": active,
    }


# ---- 后台管理（生成/查看） ----

@router.post("/codes/generate")
def generate_codes(req: GenerateRequest):
    """后台生成兑换码。"""
    packages = _load_packages()
    if req.package_id not in packages:
        raise HTTPException(400, f"套餐不存在：{req.package_id}")
    if req.count < 1 or req.count > 1000:
        raise HTTPException(400, "生成数量 1-1000")

    codes = _load_codes()
    existing = {c["code"] for c in codes}
    new_codes = []
    for _ in range(req.count):
        while True:
            code = _gen_code()
            if code not in existing:
                break
        entry = {
            "code": code,
            "package_id": req.package_id,
            "package_name": packages[req.package_id]["name"],
            "status": "unused",
            "note": req.note,
            "created_at": datetime.now().isoformat(),
            "used_at": "",
        }
        codes.append(entry)
        new_codes.append(code)
        existing.add(code)
    _save_codes(codes)
    return {"code": 0, "message": f"已生成 {len(new_codes)} 个兑换码", "data": new_codes}


@router.get("/codes")
def list_codes(status: Optional[str] = None):
    """后台查看兑换码状态（未用/已用）。"""
    codes = _load_codes()
    if status in ("unused", "used"):
        codes = [c for c in codes if c["status"] == status]
    # 脱敏：只返回必要字段
    return {
        "code": 0,
        "message": "ok",
        "data": [
            {
                "code": c["code"],
                "package_name": c.get("package_name", ""),
                "status": c["status"],
                "note": c.get("note", ""),
                "created_at": c.get("created_at", ""),
                "used_at": c.get("used_at", ""),
            }
            for c in codes
        ],
    }
