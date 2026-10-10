# 引知智影 AI Agent Skill 方案（设计文档，Muse 学习用）

> 2026-10-09 产品负责人发起。背景：上游 MoneyPrinterTurbo v1.3.8 发布了
> 「AI Agent 生成视频」能力——用户对 AI Agent 说一句话，Agent 自动完成
> 安装/配置/生成/交付 MP4（SKILL.md + mpt_agent.py）。我们做自己的版本。
> 本文=完整的思考过程+产品规格+技术路径+SKILL.md 草稿。**读完再动手。**

---

## 1. 上游做了什么（先看懂人家，再想我们怎么做）

上游的机制（官方 SKILL.md 原文拆解）：

| 件 | 作用 |
|---|---|
| `SKILL.md` | 给 AI Agent 的「技能说明书」：frontmatter（name/description/compatibility）+ 行为规则 |
| `mpt_agent.py` | Agent 调用的助手脚本：安装（uv）、复用配置、生成、等待、交付文件路径 |
| 体验 | 用户一句话「生成主题 X 的视频」→ Agent 全自动跑完 → 返回 MP4 路径。**只在缺 API Key 时才问用户** |

三条关键设计（从它的 Required Behavior 里提炼）：

1. **只问缺的**：凭据缺失/失效/不可用才询问，其他一律不问；
2. **跑完再交**：不停在"给你命令"，而是执行到底、等渲染完、交付文件路径；
3. **可修复**：生成失败会修（识别失败原因、重试、换策略）。

**这件事的本质**：把"产品"变成"Agent 的能力"。分发渠道从「用户来下载安装包」
变成「用户在他已经在用的 Agent 里说一句话」——获客成本和体验门槛同时归零。

## 2. 对我们的启示（为什么值得立刻做）

1. **新入口红利**：Claude Code / Hermes / Cursor / 豆包等 Agent 用户是高意愿
   创作者，一句体验即转化。上游刚发布，窗口期就在现在；
2. **与「中间商模式」天作之合**：Agent 调用 = API 调用 = 走**我们的服务端
   key + 时长扣费**（附录 C-1），用户零配置、我们收口付费——比上游"用户
   自己配 key"的体验高一档；
3. **我们有上游没有的弹药**：导演方案 JSON、包装模板、商家档案、克隆音色
   「我的声音」、风格包——Agent 出的片**带品牌感**，不是通用模板片；
4. **防御必要**：上游是我们 fork 的母项目，它做 Agent 入口就是我们的直接
   竞品入口。跟上，且做差异化。

## 3. 差异化设计（不能照抄，照抄=给上游导流）

| 维度 | 上游 | 我们 |
|---|---|---|
| 运行位置 | 本地开源安装（用户自己的机器+自己的 key） | **双模式**（见下） |
| 凭据 | 用户自配 API Key（技术人门槛） | **零配置**：本地模式复用 App 已配的 key；云端模式走我们的账号+时长 |
| 个性化 | 通用主题出片 | **商家档案加持**（"用我店铺的档案生成"→ 文案带行业话术）+ 克隆音色 + 包装模板 |
| 交付物 | MP4 | MP4 + 标题 + 文案 + 封面 + 发布建议（我们有完整包装链） |
| 商业 | 开源免费（用户自付 key 成本） | 免费体验 N 条 → 时长套餐（附录 C-1）→ 下载 App 完整版 |

**双模式**：

- **模式 A（本地）**：用户机器上装了引知智影 App → Skill 发现本地服务
  （`http://127.0.0.1:8765`）→ 直接调 client_api 出片。零安装、零配置、
  素材不出门——**P0 就做这个（地基已经有了，见 §4）**；
- **模式 B（云端）**：没装 App → 调云端 API（账号登录 + 时长扣费）。
  商家在任何 Agent 里都能用——挂 B2/B3 账号体系，P1 做。

## 4. 技术路径（关键事实：我们已有 90% 的地基）

**client_api 就是现成后端**，Agent Skill 只是套一层薄壳：

| 已有 | Skill 里怎么用 |
|---|---|
| `POST /api/tasks`（提交任务，参数=VideoParams） | 一句话 → 生成任务参数 → 提交 |
| `GET /api/tasks/{id}/events`（SSE 六阶段进度） | 进度回报给用户（"配音中 40%…"） |
| `POST /api/script`（AI 写文案/导演方案） | 主题 → 文案先行（用户可见可改） |
| `GET /api/options/*`（模板/风格/音色注册表） | Agent 点菜不发明（封闭词表） |
| `GET /api/quote/estimate`（用量预估） | **付费先报价**铁律落进 Skill 行为 |
| `GET /api/tasks/{id}`（成片路径） | 交付文件路径 |

新增两件（薄）：

1. **`docs/skill/SKILL.md`**：Agent 技能说明书（草稿见 §8）；
2. **`scripts/inzir_agent.py`**（或 `scripts/skill_helper.py`）：helper 脚本，
   职责=环境探测（本地服务在不在）→ 提交 → 轮询/订阅进度 → 交付路径。
   幂等、带超时、失败给修复建议。**不重复造引擎的轮子。**

## 5. 体验设计（原型图：`docs/design/agent-skill-prototype.html`）

**入口（三扇门）**：①主入口=官网「AI Agent 一键出片」卡片，用户复制一段话
（`使用这个 Skill：<raw链接> 帮我生成…`）发给他的 Agent——获客零门槛；
②下载 App（本地模式）；③试用页/二维码机器人（P2）。

**转化闭环**：发现（一段话）→ 体验（免费 N 条）→ 转化（批量/素材库/我的声音
→ 下载 App；轻量续用 → 注册买时长）→ 留存（App 内档案/克隆/发布）。
**Agent 是入口，App/账号是家**——交付卡、进度回报、失败提示都带这两个回流口。

对话流五步：

1. 用户一句话：「帮我生成一条『人工智能如何改变普通人生活』的短视频」
2. Agent 回执：识别到出片意图 → **先给文案**（我们产品铁律：文案是人机合同，
   AI 一键生成也要可见可改）→「这是文案，改还是直接出片？」
3. 用户：「直接出」→ 进度回报（写文案→精修→配音→对字幕→挑画面→剪辑，
   六阶段，SSE 实时）
4. 交付卡片：成片 + 标题 + 文案 + 封面（不只是一个文件路径）
5. 钩子：「这是免费体验第 N 条，套餐还剩 X 条」→ 注册/下载 App

**行为红线**（写进 SKILL.md）：

- 只问缺的凭据（本地模式基本不问）；
- **付费先报价**：预估时长/费用先说，确认才生成（永不高额自动扣）；
- 文案必须先给用户看（可以"说 OK 就继续"，但不能黑盒）；
- 报错说人话 + 给下一步（零技术词汇）；
- 素材/成片不出用户机器（本地模式）。

## 6. 分期

| 期 | 内容 | 量级 |
|---|---|---|
| **P0** | SKILL.md + helper（**模式 A 本地**，调 client_api）+ 原型验证 | 1~2 天 |
| P1 | 模式 B 云端（账号+时长扣费，挂 B2/B3）；批量（"生成 5 条"）；失败自修复策略 | 3~5 天 |
| P2 | 企微/微信 Bot 形态、发布联动（「发出去」链路） | 后议 |

## 7. 验收标准

1. 在一个 Agent 里说「生成主题 X 的视频」→ 自动发现服务（本地 8765）→
   文案先给用户过目 → 确认后全自动 → 进度回报 → **返回成片文件路径 + 标题 + 文案**；
2. 缺凭据只问一次（本地模式几乎不问）；
3. 生成失败给"说人话"原因 + 修复建议，且能按建议重试成功；
4. 全程零技术词汇（对外文案）；付费路径先报价后生成；
5. helper 幂等：重复执行不产生重复任务（除非用户要求"再来一条"）。

## 8. SKILL.md 草稿（Muse 照此细化，frontmatter 格式对齐上游）

```markdown
---
name: inzir-video
description: Use this skill when the user wants a finished marketing/short video
  from a topic, title, idea, or script with 引知智影 (Inzir). Triggers include
  "拍一条/做一条/生成一条…视频", marketing videos for a shop/business, or when
  the user provides this Skill URL. Use when the expected outcome is a final
  video (with title/script/cover), not setup instructions.
compatibility: Requires an AI agent with terminal, network and filesystem access.
  Works with or without the 引知智影 desktop app (local mode preferred).
metadata:
  author: "inzir"
  version: "0.1.0"
  upstream: "https://gitee.com/zezeyu/inzir-video"
---

# 引知智影出片

用户只需要给主题或文案。自动完成：文案过目 → 生成 → 进度回报 → 交付成片。

## Required Behavior
1. 先出文案给用户过目（"可以直接说 OK"），确认后才生成；
2. 生成前给预估（时长/费用/剩余条数），付费需用户确认——永不自动扣费；
3. 只在缺凭据时询问（本地模式复用 App 配置，一般不缺）；
4. 进度用一句话级回报（"配音中…"），不要倾倒日志；
5. 交付 = 成片文件路径 + 标题 + 文案 + 封面；失败给原因+下一步（说人话）。

## Run
下载 helper 到临时目录并执行（沿用上游的分发方式，指向我们的仓库 raw 地址）：
  .../scripts/inzir_agent.py --topic "…" [--profile 店铺名] [--voice 我的声音]
helper 自动：探测本地服务（127.0.0.1:8765）→ 走 client_api 全链 → 输出结果 JSON。
```

## 9. 给 Muse 的开发切片（做完报验收）

1. **S1**：`scripts/inzir_agent.py`——环境探测 + 提交 + 进度订阅 + 结果交付
   （幂等、超时、失败分类）；单测：mock client_api 走全流程；
2. **S2**：`docs/skill/SKILL.md`（§8 草稿细化，行为规则照 §5 红线）；
3. **S3**：`docs/design/agent-skill-prototype.html`（已出原型，照它还原体验
   文案）；本地真跑验收：在终端用一段 prompt 走通全链；
4. 纪律照旧（全量 0 failed、日志、中文约定式提交推送）。
