# 引知智影 —— 给 AI 编码智能体的必读须知

> 进仓库先读完这份再动手。这份是"当前事实"，与任何旧文档冲突时以本文为准。

## ⚡ 最重要的一条（2026-10-09 架构变更）

**Streamlit 已退役。** 旧客户端 `webui/`（含 Main.py 一万五千行）已冻结：

- **禁止修改 `webui/` 下任何文件**——只读考古可以，改它=白改，产品已经不走它了
- **唯一例外：`webui/i18n/*.json` 是活着的文案仓库**（新界面的界面文案经引擎
  从这里解析），改界面文案改这些 json 是允许且必要的；改完记得 zh/en 都补
- 看到"改 Main.py / 改 Streamlit 样式 / 改 i18n 旧键"类需求 → 先停下来想：这属于新界面（desktop-web）的事

## 当前架构（唯一事实）

| 层 | 技术 | 位置 | 权限 |
|---|---|---|---|
| 桌面壳 | Electron | `desktop-shell/` | 可改 |
| 界面 | React 18 + TS + Vite + Tailwind + shadcn | `desktop-web/` | 可改 |
| 本地接口 | FastAPI（127.0.0.1:8765） | `client_api/` | 可改 |
| 视频引擎 | Python 管线/导演方案/素材/配音 | `app/services/`、`app/models/` | **可改，但有门槛（见「引擎改动规矩」）** |
| 运营后台 | FastAPI + React | `admin_api/`、`admin-web/` | 可改（独立线） |
| 数据 | 本地 SQLite + storage/；后台 MySQL | — | 不动格式 |

功能落点速查：**改界面 → `desktop-web/src/`；改接口 → `client_api/`；新能力 → 先接口后界面。**

## 引擎改动规矩（2026-10-10 产品负责人拍板：引擎可以优化，不是禁区）

**引擎达不到想要的效果时，允许改引擎**（`app/services/`、`app/models/`）——
"禁区"防的是顺手乱改，不是防优化。每次引擎改动必须：

1. **先写一行目标**：要达到什么效果/修什么问题（无目标的重构禁止）；
2. **评估影响面**：动了管线哪些环节、参数、任务契约、兼容性；
3. **全量测试 0 failed + 真机出片对比**：改前改后各出一条片，效果达标才算完；
4. **架构级改动**（管线结构/数据格式/任务契约）→ 先报备（`docs/PENDING_CONFIRMATIONS.md`）再动手；
5. **禁止夹带**：UI/接口任务里别顺手改引擎；效果优化单独立项单独立测。

## 工作纪律（每批必做）

1. 先读 `docs/REFACTOR_ELECTRON_REACT.md`（开发约定 + 任务书 + 附录 A~E）和
   `docs/DEVELOPMENT_LOG.md` 最近 10 条——历史坑都记在那里
2. 每批收口：全量测试 **0 failed**（`.venv/bin/python -m pytest test/ -q`）+
   ruff 检查改动文件 + 中文约定式提交 + `git push` 后 `git ls-remote` 核对
3. UI 文案**零技术词汇**（禁 API/JSON/Token/日志等词）；中英双语（zh 主 en 兜底）
4. 选项/清单一律**从引擎注册表动态取**，禁止硬编码
5. 付费相关：生成前先报价，用户确认才执行，永不自动扣费
6. `git add` 只加显式路径，禁止 `git add -A`

## 已知事实与坑（别重新踩）

- 试听 = 出厂样本（`resource/voice_samples/`，本地秒开）+ 云端合成兜底，两层
- 配音默认国产通道（mimo-tts，口令在配置 `mimo_api_key`）；微软 Edge 免费通道
  国内网络不稳，别当默认
- 大模型量产型调用（写稿/方案/改写）一律带 `model_override=fast_model_override()`（快档）
- 克隆音色全走服务端，不让用户电脑跑模型
- 时间字段是 UTC aware；SQLite/JSON 中文要 `ensure_ascii=False`
- AI Agent 出片 Skill 的设计在 `docs/AGENT_SKILL_PLAN.md`
