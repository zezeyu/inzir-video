# 内容资源接口契约（客户端 ↔ 服务器）

> 目标：新字体 / 文字模板 / 背景音乐 / 配音 通过接口下发，安装包保持轻量、内容持续更新。
> 客户端实现：`app/services/content_store.py`（已就位，服务器照此契约提供接口即可联调）。

## 通用约定

- 基址：`{CONTENT_API_BASE}`（配置项 `app.content_api_base`）
- 鉴权：`Authorization: Bearer {token}`（沿用现有登录授权；桌面端在设置里填"内容服务密钥"或登录换取）
- 所有响应 `Content-Type: application/json; charset=utf-8`

## 1. 资源清单

```
GET {BASE}/api/v1/assets/manifest?since_version={n}
```

响应：

```json
{
  "version": 12,
  "assets": [
    {
      "id": "font-douyin-sans",
      "type": "font",              // font | text_template | bgm | voice
      "name": "抖音美好体",
      "version": 1,
      "file_url": "https://.../DouyinSansBold.otf",
      "file_sha256": "…",
      "size_bytes": 2082964,
      "meta": {                    // 各类型的注册参数（见下）
        "filename": "DouyinSansBold.otf"
      }
    }
  ]
}
```

`since_version` 用于增量拉取；客户端本地记录已装版本。

## 2. 各类型 meta 约定

### font
```json
{ "filename": "DouyinSansBold.otf" }
```
安装位置：`resource/fonts/{filename}`（安装包内已有的字体作为 v0 基线）

### text_template（文字模板）
```json
{
  "template": {
    "id": "blue_bubble_v2",
    "name_key": "Text Template Blue Bubble V2",
    "font": "DouyinSansBold.otf",
    "banner": "capsule",
    "bg_start": "#3B82F6", "bg_end": "#1D4FD7",
    "text_color": "#FFFFFF", "stroke_color": "#0B2E6F", "stroke_width": 1.5,
    "accent": "#8CC8FF", "decorations": ["star"], "animation": "pop_in"
  }
}
```
客户端解析后动态注册进 `app.services.text_templates.TEXT_TEMPLATES`。

### bgm（背景音乐）
```json
{ "filename": "bgm_epic_01.mp3", "tags": ["节奏", "大气"], "duration_sec": 126 }
```
安装位置：`resource/songs/{filename}`（进入"背景音乐"选择列表）

### voice（配音音色）
```json
{
  "voice_name": "zh-CN-XXXNeural-Male",
  "tts_server": "azure-tts-v1",
  "display_name": "磁性男声·老陈",
  "preview_url": "https://.../preview.mp3"
}
```
客户端注册进配音选择列表。

## 3. 下载

```
GET {file_url}                    # 静态文件直下（可走 CDN）
Header: Authorization: Bearer {token}   # 若非公开 CDN 可省略
```

客户端按 `file_sha256` 校验，失败丢弃重试（最多 3 次）。

## 4. 客户端行为（已实现）

- 启动后台静默检查清单（增量 `since_version`）→ 下载新资源 → 校验 → 注册生效
- 网络/鉴权失败：静默跳过，本地资源照常可用（离线可用是硬要求）
- 手动入口：设置 → 内容资源 → "检查更新"
- 客户端本地状态：`storage/content_store.json`（已装资产 id/version 清单）

## 5. 与登录授权的关系

- 短期：设置里填"内容服务密钥"（发给客户的开通码）即可下载
- 中期：桌面端走现有账号登录（扫码/手机号），按套餐控制资源权限
- 资源本身建议全部可商用授权（现有字体均免费商用），避免内容版权随套餐放大
