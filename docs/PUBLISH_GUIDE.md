# 一键发布能力使用指南（所有 AI 智能体可读）

> 2026-10-12。本指南让任何 Hermes profile / 智能体知道：**我们有"图文/视频
> 一键发布"能力**，怎么用、边界在哪。发布是对真实社交账号的对外动作——
> **红线：每条内容发布前必须让用户过目并明确说"发"，永不自动发布。**

## 1. 能力是什么

把成片/图文一键发到国内平台：**抖音、快手、小红书（视频+图文）、B站、
视频号**。底座 = `app/services/publish/sau_publisher.py`（统一接口）+
`vendor/social-auto-upload/`（上游开源发布框架，MIT 可商用）。

## 2. 用法（Python，仓库根目录执行）

```python
from app.services.publish import sau_publisher

# 查登录状态（账号名一般为 "test"，即用户扫码登录的那个）
sau_publisher.check_login("xiaohongshu", account="test")

# 发视频
sau_publisher.publish_video(
    platform="xiaohongshu", account="test",
    video_path=".../成片.mp4", title="标题", description="正文 #话题",
)
```

- 平台名：`douyin / kuaishou / xiaohongshu / bilibili / tencent`（视频号）
- **图文发布**：上游支持（小红书 `upload-note` 多图、抖音图文），但我们的
  封装层接口尚未暴露——用之前先查 `sau_publisher.py` 是否已有 note 接口，
  没有则走 `vendor/social-auto-upload` 的 `sau` CLI：
  `python -m sau_cli xiaohongshu upload-note --account test --images a.jpg b.jpg --title "标题" --note "正文"`
- 登录态（cookie）在 `vendor/social-auto-upload/cookies/`，用户扫码后生成；
  **cookie 是敏感凭据**：不读内容、不贴聊天、不入 git（已在 gitignore）。

## 3. 依赖（项目 venv）

需要：`playwright`（含 chromium）、`opencv-python-headless`、vendor 的
requirements。缺依赖时报错要说人话并装齐（走 requirements 提报，勿随手
`pip install` 弄坏共享 venv）。

## 4. 红线与纪律（所有 profile 一致）

1. **发布前必过用户**：图文包/视频先给用户过目，用户明确说"发"才执行；
2. 发布失败说人话（平台拒绝/登录过期→提示重新扫码）；
3. 登录过期就重新引导扫码，**不代替用户输密码**；
4. 定时发布同样属于对外动作，设定时也要用户确认。

## 5. 产品形态（开发中，S6）

产品内的正式用法是「设置页 → 发布账号 → 连接账号（App 内弹窗扫码）→
结果页发出去」——用户零安装零终端。本文的 Python/CLI 用法是**内部/Agent
通道**，不要让商家用户走这条路。
