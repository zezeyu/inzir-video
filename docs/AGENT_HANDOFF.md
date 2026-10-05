# 引知智影 · 智能体交接文档

> 本文档用于切换 AI 开发助手时，让接手者立即知道：项目目标、当前做到哪一步、
> 卡在什么地方、下一步该做什么、缺少什么资源。本文件与代码库一起维护，每次
> 重大进度更新后必须同步修改。

## 1. 项目目标一句话

把引知智影从"给程序员用的开源工具包装版"改造成**普通商家老板不用看说明、
10 分钟做出第一条视频的 C 端产品**。当前聚焦桌面客户端（macOS 销售包），
移动伴侣端并行但不阻塞主线。

## 2. 当前阶段：M1/M2 交叉

- **M1 直播演示版**：基本完成，已能稳定生成 22.5 秒~30 秒带字幕+配音+BGM 的
  成片（真实回归视频已产出）。
- **M2 首批付费测试版**：商家档案、本地素材、素材中心、快捷发布、一键安装
  试用包已交付；正式销售版自包含包、商业 TTS、云端登录授权待完成。

## 3. 最近完成项（截至 2026-10-05）

| 时间 | 事项 | 状态 |
|---|---|---|
| 2026-10-04 | 修复打包 App TCC 权限归属（签名失效导致封面读取被拒，38→172 张） | ✅ 已合并 |
| 2026-10-04 | P1「一句话出片」快速通道：输入一句话 → 自动决策 → 阶段化进度 → 结果闭环 | ✅ 已合并 |
| 2026-10-04 | 精写 pass（去 AI 化逐字稿） + 任务 `current_stage` 阶段字段 | ✅ 已合并 |
| 2026-10-05 | CSS 设计令牌化、组件一致性、响应式断点（≤768px/≤480px） | ✅ 已合并 |
| 2026-10-05 | 精细模式简化 R1：出片设置拆层（声音 22→3 控件、字幕 10→2 预设+自定义，引擎凭证迁设置页「声音引擎」分区，新增白描边模板） | ✅ 已完成 |
| 2026-10-05 | 精细模式简化 R2：步骤合并（①③④ 并入 Step A 写文案，⑤ → Step B 定画面与声音，五步路由条改两步） | ✅ 已完成 |
| 2026-10-05 | 生成中全屏 Loading（磨砂遮罩 + 阶段步骤条 + 大号百分比，可最小化回内联进度） | ✅ 已完成 |
| 2026-10-05 | P2 智能决策：风格推断（style_inference）、自动标题+话题标签（title_tags，任务产物带 social_metadata，作品库/发出去页直接用）、画幅按平台建议、素材源提交期降级 | ✅ 已完成 |
| 2026-10-05 | 做视频页模式 Tab（一键自动剪辑 / 精细模式，默认一键）：两个面板不再上下堆叠；修掉 Tab 切换导致整页炸开几秒才恢复的 BUG | ✅ 已完成 |

> 对应 Git 提交：
> - `445ee70` docs + 改造方案
> - `323f6ee` P1 一键全自动模式
> - `1c7cd1a` 打包签名修复
> - `f4844de` voice_display 服务
> - `07fce93` 品牌净化（去上游推广链接）
> - `6b7a2c5` 精细模式简化 R1
> - `c45e8e8` 精细模式简化 R2
> - `de6b174` 全屏 Loading 遮罩 + P2 智能决策（含 style_inference / title_tags 新服务）
> - `d128b99` 做视频页模式 Tab 切换炸页 + 残留节点修复

## 3.1 交接时的实际落地状态（2026-10-05 20:2x 核对，可直接采信）

| 项目 | 状态 | 证据 |
|---|---|---|
| 源码工作区 | **干净**，无未提交改动（`git status --short` 为空） | 全部落在 `d128b99`（最新功能提交） |
| 全量回归 | **1463 passed / 17 skipped / 15513 subtests**（4m06s，独占环境） | R2 基线 1415 → P2 加 37 → 做视频页 Tab 加 11 |
| 打包 App | **已同步 + 已重签名**（`codesign --verify --deep --strict` 通过） | `webui/`（Main.py / styles.css / i18n 全语种）逐文件 diff 一致 |
| App 实测（8501） | 模式 Tab 满宽（两枚各 457px、标签不截断）；快速通道决策行「换一批」换组生效（简洁专业→轻快活力）；「调整」正确跳精细模式 | 截图 `/tmp/app-tab-quick.png`、`/tmp/app-tab-fine.png` |
| 做视频页模式 Tab | 一键自动剪辑 / 精细模式，默认一键；未激活面板**折叠但仍在布局里**（列宽不失真） | 现场 DOM 探针：切换后 240ms 内列宽即为 393,393,383… |
| 遗留缺陷 | **NameError 隐患已排除**：`Main.py:3572` 调 `_toast_quick_submission_feedback()`（定义在 7700 行）在真实脚本流中安全（所有 `def` 先于底部 `_render_application` 执行），测试侧已在该用例命名空间补 stub | `test_completed_task_actions_redo_resubmits_with_edited_script` 通过 |

> 历史坑：这个 NameError 是**测试抽取单函数执行**（`_exec_webui_function` 只 exec 一个函数体）造成的假阳性，
> 不是生产缺陷。判断此类问题先看调用链是否真的早于定义执行，别急着搬函数。

> 交接时功能提交：`d128b99`（做视频页 Tab 修复）← `de6b174`（全屏 Loading + P2）；`c45e8e8` R2 → `6b7a2c5` R1。
> 本文件的收尾提交紧随其后，用 `git log --oneline -3` 查看当前 HEAD。

## 4. 接下来可选的推进项（优先级由上到下）

1. **R3 默认值贯通**（**下一个就该做这个**，P2 已把原料备齐）：精细模式各控件初值
   全部来自自动决策引擎（风格推断 `style_inference` / 画幅建议
   `quick_publish.detect_aspect_hint` 已就绪，见 `docs/一键全自动模式改造方案.md`
   P2 实施记录），含用户上次选择记忆；"改文案重做"闭环与快速通道共用同一决策源。
   方案细节见 `docs/精细模式简化改造方案.md` R3 章节。
2. **P3 质量闭环**：违禁词预检 + 自动改写、素材不足换词重搜、轻反馈一键重做。
3. **卡点剪辑**：BGM 节拍检测 + 素材切换对齐节拍。需要引入音频分析库
   （重量级依赖，须先确认技术选型：librosa vs 自研轻量 onset 检测）。
4. **数字人**：引入 HeyGem 等口型方案。必须先做许可证/商业授权审计，**不能先写代码**。
5. **多平台直发**：抖音/视频号/小红书官方接口。公司资质 + 开放平台申请阻塞，
   当前只做「复制文案 + 打开平台」。
6. **商业 TTS 接入**：正式 Edge/Azure/火山等商业音色。被账号/Key 阻塞。
7. **销售版打包**：自包含 runtime + 自动更新。详见 `docs/IMPLEMENTATION_PLAN.md` M2。

## 5. 已知的卡点和阻塞项

| 阻塞项 | 影响 | 当前状态 | 需要谁提供什么 |
|---|---|---|---|
| 商业 TTS 账号/Key | 正式配音、声音克隆上线 | 没有可用商业 Key | 公司提供/购买 Edge/Azure/火山 TTS 账号 |
| 抖音/视频号/小红书官方发布权限 | 多平台一键直发 | 未申请 | 公司营业执照 + 开放平台资质申请 |
| HeyGem/类似数字人许可证 | 数字人功能合规 | 未审计 | 法务/采购确认商业授权与许可证 |
| 首发真实行业素材（装修/物流/门店） | 替换演示项目占位素材 | 占位素材已用 | 产品/运营提供可商用实拍素材 |
| 销售版自包含包 + 自动更新 | M2 交付 | 试用包已出，销售版构建中 | 优先推进打包脚本；自动更新需要云端更新服务 |
| 登录/授权/套餐云端服务 | M2 付费闭环 | 方案已定，未接入 | 后端服务接口与账号体系 |

## 6. 当前源码关键位置

- **WebUI 入口**：`webui/Main.py`（约 1.25 万行 Streamlit 单体）
- **样式唯一事实来源**：`webui/styles.css`（`:root` 设计令牌 + 组件层）
- **任务管线**：`app/services/task.py`
- **脚本生成/精写**：`app/services/llm.py`（`polish_script`）
- **视频参数模型**：`app/models/schema.py`
- **测试回归**：`test/`（当前基线 **1452 passed / 17 skipped**，3m54s，必须独占环境）
- **打包 App 同步**：`/Applications/引知智影.app/Contents/Resources`，
  任何热更新后必须 `codesign --force --deep --sign -` 重签名。

## 7. 开发约定（请遵守）

- **文档先行**：改动前先更新方案/日志/本文件，改完再补实现记录。
- **小步提交**：每个逻辑变更单独 commit，message 中英文混合、动词开头，
  写明影响面。
- **测试必须绿**：提交前跑 `uv run pytest test/ -q`（本机 uv 环境，或
  `.venv/bin/python -m pytest test/ -q`），基线 **1452 passed / 17 skipped**；
  跑之前必须退出打包 App，否则会拖到 30 分钟以上并产生假失败。
- **打包 App 同步验证**：WebUI 或 app/services 改动后，使用
  `~/.workbuddy/skills/inzir-app-sync-verify` 技能把资源同步到
  `/Applications/引知智影.app`，重签名，重启 8501 实测。
- **CSS 禁裸值**：新增样式必须引用 `:root --inz-*` 变量，参见
  `docs/DESIGN_DESKTOP_UI.md` §2.5。
- **界面用语**：禁用 JSON/API/Token/TTS/渲染/参数等词，参见
  `docs/DESIGN_DESKTOP_UI.md` §3。
- **不要删除 .workbuddy 文件夹**。

## 8. 常见陷阱

- **Streamlit session 在浏览器刷新后重建**：`current_generation_task_id`
  这类 session_state 切页保留、刷新丢失；不要假设它在 URL 参数里。
- **打包 App 签名**：TCC 条目如果显示成 `python3.11` 而不是「引知智影」，
  说明签名坏了，立即跑 `codesign --verify --deep --strict` 检查。
- **nohup + & 在沙箱里会随 shell 退出被杀掉**：长时后台任务请用 Bash 工具的
  `run_in_background=true`。
- **全量回归必须独占环境**：打包 App（8501 三件套）在跑时执行 `pytest test/`
  会把 3m48s 拖到 30 分钟以上，并制造大量超时型假失败（voice_preview /
  voices_page / task_retry / controller_video）。跑全量前先退出 App，之后
  再 `open` 做实测。
- **WebUI 验收要验「内容归属」**：只断言「控件存在」抓不到标签页串页
  （标签写 A、内容是 B，控件照常渲染）。设置弹窗已改为按业务 ID 映射面板；
  新增标签页时必须同步新增归属断言（参考
  `test_settings_tabs_host_their_own_controls`）。
- **代理变量会污染 agent-browser**：使用 `env -u http_proxy ...` 启动浏览器。
- **不要用 `display:none` 隐藏一个还要露出来的 Streamlit 面板**（2026-10-05 血案）：
  这一版 Streamlit 的**列宽是按容器实测宽度算出来的**，`display:none` 期间面板内
  所有 `stColumn` 都测成 0；切回该 Tab 时旧 DOM 先以 0 宽露出来，整页文字竖排炸开，
  要等重测完成才恢复（用户报「切到这一页就炸，几秒后恢复」就是这个）。
  正确写法是「折叠但仍在布局里」：`flex:0 0 0 + height:0 + min-height:0 +
  overflow:hidden + visibility:hidden + margin:-1rem`（最后一项抵消父级 1rem gap）。
  注意 **Streamlit 纵向块的子节点是 `flex:1 1 0%`，只写 `height:0` 会被 grow 撑回来**，
  必须同时把 flex 归零；`overflow:hidden` 顺带把 `min-height:auto` 降为 0。
- **分段控件（`st.segmented_control`）拉不满宽**：Streamlit 给 radiogroup 设了
  `max-width:fit-content`，只写 `width:100%` 会被夹回内容宽度（实测整条只有 210px，
  标签被截成「一键自动…」）。要同时给容器 → `[data-testid="stButtonGroup"]` →
  内层 div → `[role="radiogroup"]` 整条链补 `width:100%; max-width:none`。
- **两个模式面板都渲染时，任何「按任务渲染」的 UI 必须全页只渲染一处**：
  面板未激活只是被样式隐藏，代码照样执行。`_render_current_generation_task()` 若在
  面板内和页面级各渲染一次，带 key 的按钮会直接抛 `StreamlitDuplicateElementKey`
  崩页（`test_webui_task_retry` 抓的就是这个）。现在由 `_active_create_mode()`
  判定「谁在前台谁渲染」。
- **改了 `webui/styles.css` 必须重启进程才生效**：styles.css 是 Main.py 模块导入时
  读进 `<style>` 的，改 CSS 不会触发 Streamlit 重载（改 Main.py 才会）。验证样式前
  先重启服务，否则会误判「改了没用」。
- **定位 WebUI 布局问题用 agent-browser 现场探针**，别靠猜：装一个 `setInterval`
  采样目标元素的 `getBoundingClientRect()`/`getComputedStyle()`，点一下触发动作，
  再读回采样数组，就能看到「哪一帧、什么宽度、什么时候恢复」。本文档里几个坑都是
  这么定位的。

## 9. 本文件更新责任

每次完成用户交付后，最后一个动作必须是：检查并更新本文档 + README 引用 +
DEVELOPMENT_LOG 批次记录。如果某个阻塞项有进展，必须同步到本文档第 5 节。

## 10. 给下一个智能体的开工指令（复制即用）

> 用法：新开一个会话，把下面整段（或按需裁剪）原样发给智能体即可。它自带
> 上下文，不需要你再复述项目背景。

```text
继续开发 /Users/heze/github/inzir-video（引知智影，macOS 桌面客户端，Streamlit 单体 WebUI）。

第一步先建立上下文，别急着写代码：
1. 读 docs/AGENT_HANDOFF.md —— 项目状态、阻塞项、开发约定、常见陷阱都在里面，
   尤其第 3.1 节（交接时的实际落地状态）和第 10 节（本指令）。
2. 读 docs/一键全自动模式改造方案.md 的「P2 实施记录」和 docs/精细模式简化改造方案.md，
   了解快速通道 + 两步流程的设计意图。
3. git log --oneline -5 与 git status 确认工作区状态（交接时干净，HEAD=d128b99）。

本次任务：**R3 默认值贯通**（做法见 docs/精细模式简化改造方案.md R3 章节）。
目标：精细模式各控件的初值全部由自动决策引擎给出（风格/画幅/音色/字幕预设/素材源），
并记住用户上一次的选择；"改文案重做"闭环与快速通道共用同一决策源。
可复用已有能力：app/services/style_inference.py（风格推断）、
app/services/quick_publish.py 的 detect_aspect_hint / detect_platform_hint（画幅）、
app/services/title_tags.py（标题标签）。

硬性纪律（违反会返工）：
- 全量回归必须独占环境：先退出打包 App（kill 三件套）再跑 uv run pytest test/ -q；
  当前基线 1463 passed / 17 skipped，任何新增失败都要查清是本次引入还是存量。
- 改完 WebUI 或 app/services 后，用 ~/.workbuddy/skills/inzir-app-sync-verify 技能
  把资源同步进 /Applications/引知智影.app、**重签名**、重启 8501 实测；
  不重签名会毁掉 TCC 权限（素材封面全变色块）。
- 界面文案不准出现「五步」这类过时表述，也不准出现 JSON/API/Token/TTS/渲染/参数
  等程序员词汇；改流程后 grep 全量界面文案里的步骤数。
- 小步提交，动词开头的中文 commit message，写明影响面；文档先行（改前更新方案/日志/交接文档）。
- 测样式/串页问题要验「内容归属」，不能只断言控件存在。
- 不要删除 .workbuddy 文件夹。

完成后：更新 docs/DEVELOPMENT_LOG.md 批次记录 + docs/AGENT_HANDOFF.md 第 3/3.1/4 节，
把新 commit hash 和回归数字写进去，再向用户汇报。
```

## 11. 本会话自主决策记录（接手者请勿反复翻烧饼）

以下决策已由产品负责人授权自主拍板，除非用户明确要求改，否则保持不变：

| 决策 | 结论 | 理由 |
|---|---|---|
| 字幕模板卡片 | **删除**，只保留 R1 的样式预设位（唯一入口，含 `custom` 哨兵值） | 与预设位是同一状态的两个 UI，同屏会互相覆盖 |
| 配音风格模板 | 放「高级配音设置」折叠区顶部（widget key 原样保留） | 属偶用-专业项，不占主流程决策点 |
| `create_step` | 收窄取值域（兼容旧值 1~4→Step A、5→Step B），不改键名 | 任务恢复/快速通道/既有测试零破坏 |
| 跳转按钮 + 4 个失效渲染函数 | 删除（编辑框与生成按钮同屏后跳转失去意义） | 避免死代码 |
| 4 条过时文案（"五步"/"五个小步骤"/"第五步"） | 修正为两步表述 | 超出方案文档范围，按一致性标准补齐 |
| 完成态打勾颜色 | **保持品牌蓝**（`--inz-*` 令牌），不用剪映绿 | 与整套设计令牌统一；单点改动即可切绿，用户若要再说 |
| `Main.py:3572` 的 `_toast_quick_submission_feedback()` 调用 | **保留**（不删、不上移函数） | 它是素材降级 toast 的功能组成部分；真实脚本流无 NameError 风险 |
| 卡点剪辑 | **未做** | 需引入音频分析依赖（librosa/自研 onset），属独立工程，待技术选型确认 |
| 做视频页两个模式 | 改成**顶部 Tab**（`st.segmented_control` 当 Tab 条），默认「一键自动剪辑」；不用 `st.tabs`（服务端无法切换，而「调整」要跳模式） | 两种模式上下堆叠布局差；面板用「折叠但仍在布局里」隐藏，不做 `display:none`（会毁列宽测量） |
| 任务进度渲染点 | 由 `_active_create_mode()` 决定「谁在前台谁渲染」，全页恒定一处 | 两面板都渲染时双份渲染会抛 `StreamlitDuplicateElementKey` 崩页 |
| 「换一批」语义 | 真轮换（风格/音色/素材源各换下一个候选），不是空 rerun | 空 rerun 用户观感就是「点了没反应」 |

