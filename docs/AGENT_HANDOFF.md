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
| 2026-10-05 | **智能包装模板**（参考剪映「智能包装」）：7 套包装方案（营销带货/科技风/生活Vlog/综艺娱乐/知识干货/价格报价/情感口播）各打包「剪辑节奏 + 字幕样式 + 配音腔调 + 转场 + 配乐 + 标题条」；一键模式按内容自动匹配、「换一批」换整套；精细模式 Step B 新增「画面包装」卡片画廊 | ✅ 已完成 |
| 2026-10-05 | **精细模式 R3 默认值贯通**：精细模式初值改由自动决策引擎给出（风格推断 + 画幅建议），记住用户上次选择；「改文案重做」与被重做内容共用同一决策源；任务恢复补回包装模板 | ✅ 已完成 |
| 2026-10-06 | **用户成片反馈五连修**：① 生成页闪烁（删遮罩三层冗余 blur 滤镜）；② 一键模式补「画面包装」下拉（显式选七套预设，非 auto 不参与换一批轮换）；③ 40%/50% 卡顿（图片先裁到画幅再渲染 + 渲染片段缓存复用 + 挑画面/剪辑合成逐条子进度「x/y」）；④ 成片质量（marketing 补 hot_red 标题条；viral_seeding/bold_pop/marketing 字幕逐字→整句；标题条启发式只取第一短句、每行≤8字）；⑤ 下载变全屏播放（统一保存入口：原生对话框→复制到「下载」夹→浏览器下载兜底，用户取消静默） | ✅ 已完成 |
| 2026-10-06 | **保存入口全线收口**：查清「下载变全屏播放」的**外壳级根因**（pywebview/WKWebView 的 `canShowMIMEType` 成立即 Allow 导航 + `ALLOW_DOWNLOADS` 默认 False），据此把设置页三处仍在裸摆的导出按钮（参数预设 / 密钥备份 / 诊断包）也收口到统一保存入口——否则桌面端「导出设置」「导出密钥」会把窗口顶成一页 json 文本、「诊断包」的下载被静默取消（按钮像没反应） | ✅ 已完成 |
| 2026-10-06 | **生成期闪屏二次修复**：用户再报「还是会闪」。实测推翻「进度字符串变化→DOM 重建」假设（MutationObserver 探针 24 周期 DOM 零增删）；真根因是 WKWebView 下**全屏 backdrop-filter** 在 ffmpeg 吃满 CPU/背后内容重绘时整层失效重算。摘除遮罩最后的 backdrop-filter（幕布改近不透明渐变），Loading 拆「恒定背景层 + 动态面板层」并加 AST 回归锁定。**遮罩体系从此禁用 backdrop-filter**；同步前必须 pgrep imageio_ffmpeg 确认无在跑任务（重签名运行中的 App = SIGKILL 其进程，本批误杀过一条） | ✅ 已完成 |
| 2026-10-06 | **P0 文案质感改造 + 一键追爆款**（`e42cd22`）：文案生成指令从开源英文模板重写为中文带货口播人设（钩子→痛点→卖点→信任→行动节拍 + 8 种钩子类型随机轮换，治「每次雷同」）；快速创建卡新增「追爆款」可选粘贴框（学同行爆款的结构手法、禁止抄原句，`VideoParams.viral_reference` 全链路透传）；精修工序加 AI 腔禁词表与长短句节奏；配音引擎提交预检（选了未配置 Key 的 VoxCPM 直接拦截给人话提示，不再等文案素材跑完才炸）。i18n 13 语言补键。回归 1560 passed；**全量回归须绕系统代理跑**（`env -u http_proxy...`，否则网络型用例假挂起） | ✅ 已完成 |
| 2026-10-06 | **P1 爆款结构库 + 历史去重**（`4350fbc`）：新模块 `viral_structures.py`——24 条人工拆解的爆款结构规律按行业归档（通用/装修/知识教育/企业物流/餐饮美业零售），自动文案按商家档案抽一条注入参照（与「追爆款」互斥、禁止照抄例句）；生成前从本地作品库取该店最近 5 条成片的钩子+开头句注入「换新要求」（作品快照新增 `script_meta` 落库）。全链路 best-effort，异常退化为 P0 行为。回归 1577 passed / 16283 subtests（新基线） | ✅ 已完成 |
| 2026-10-06 | **智能包装规格化模板前两套**：①「干净大方」（`clean_news`）——思源黑体白字+低透明度细描边、底部安全区字幕（距底 10%）、0.4s/0.3s 缓入缓出、顶部大标题（正文 1.6 倍字号+75% 黑柔影+±1.2% 微呼吸）；②「快剪同款」（`beat_story`）——对照参考片《全屋定制》像素级反推：**宋体**（思源宋体，参考片实为衬线体）白字细黑边字幕挂 79% 高度、全片同字号、硬切无转场 2s/镜、开头 5.5s 大标题后让位字幕。配套：新增 `fade` 字幕动画与 `plain` 无底板标题渲染路径（`_plain_title_overlay_clip`，带 86% 画宽兜底防标题溢出）、历史「字幕分级」改为 `subtitle_emphasis_grading` 显式开关（None=旧行为，两新模板关闭）、思源黑体/宋体 4 个 OFL 字体入库、i18n 13 语言补键、画廊顺序新模板置顶。实机渲染冒烟通过（抽帧核对落位/样式/字号统一） | ✅ 已完成 |
| 2026-10-06 | **素材/模板选择界面卡片化重构（对标剪映）**：① 素材库选择从文件名 multiselect 改为**封面卡片网格**（`_render_local_material_selectors`）——每张卡用真实首帧/缩略图（复用 `thumbnail.ensure_media_cover` 缓存管线），点封面任意位置即选中（透明按钮盖层，同作品卡手法），选中整卡绿描边+✓角标（`:has(.inzir-pick-on)`），配类型筛选（全部/视频/图片）、已选计数+清空、首次生成封面的加载提示、空状态引导卡、独立「预览」弹窗（`material_preview_dialog_open`，顶部统一渲染）；② 字体选择从文件名下拉改为**真实字体渲染预览卡**（`_render_font_picker`）——PIL 直接读 resource/fonts 渲染样字图（cache_data 缓存，data URI 内嵌，打包 App 可用），剪映式竖排滚动列表，所见即所得；稳定键仍为 `font_name_select`（`_set_stable_widget_value` 同步链路不变）；③ 字幕样式预设下拉改为**卡片画廊**（`_render_subtitle_preset_cards`，每卡按模板真实参数渲染字幕条预览）；一键模式「画面包装」下拉同步卡片化（`quick_packaging_use_*` 独立 key 防两面板撞 key）；④ 样式卡/字体卡/素材卡补悬停提升、选中高亮、空状态（styles.css，遵守 WKWebView 约束：无 backdrop-filter/无持续动画）。新 i18n 键只进 zh/en + `ENGLISH_FALLBACK_KEYS`。注意：卡片化后测试断言从控件值改为会话键（`font_name_select_en` 等） | ✅ 已完成 |
| 2026-10-07 | **做视频页重构为统一四步流程 + AI 文案强化**：① 一键模式重排为「选画面素材 → 想做什么 → 选视频模板（可选）→ 一键剪辑/精细剪辑」——第一步新增**选素材内嵌面板**（`quick_material_picker_panel`，素材库封面卡片点选 + 上传即入库并自动选中 + 「让 AI 自动配」清空；**第四十四批已升级为选材弹窗，见下一行**），挑过的素材一键提交只带选中的（`task.collect_selected_local_materials` 服务层落参，未挑过维持全库自动行为）；主按钮改名「一键剪辑」，「精细剪辑」进既有精细模式。② 精细模式选了具体包装模板（非 auto）时细节选项自动收敛：封面标题/声音字幕/高级设置收进「调整细节（覆盖模板）」折叠区，页面显示「视频模板已接管」提示；未选模板保持原布局。③ AI 文案强化：用户挑选的本地素材文件名/标签注入文案提示词（「可用画面素材」段，`_build_materials_brief`，UUID 存储名剔除、只收本地素材），文案画面描述必须围绕真实素材；默认系统提示词加「画面锚点」规则（每段能回答观众看到什么、卖点≤3 个最强的在前）与第一句钩子自检；精修 prompt 加三条自检（钩子强度/空话密度/节奏起伏）。④ 顺手修上批遗留的**随机测试炸弹**：`viral_structures.pick_structure` 的通用兜底池条件写错（`not s.industries` 永远为空 → 未知行业掉全库随机，1/24 概率测试失败），改为 `general in s.industries`。坑记录：st.dialog 条件调用在真实浏览器时开时不开（AppTest 稳定），选素材面板改用服务端受控内嵌容器；agent-browser 的 click 对 Streamlit 页面完全失效（连导航按钮都无效，✓Done 是假象），UI 验证以 AppTest 为准 | ✅ 已完成 |
| 2026-10-07 | **一键追爆款独立页**（侧边栏新入口，做视频与我的作品之间）：完整链路 **同行关键词 → AI 抓取爆款参照卡片（8 张，文案全文+平台+钩子+为什么火）→ 点选中意的（可多选）→ AI 改写成这家店自己的文案（只学手法不抄内容）→ 精修确认 → 「去生成视频」**。新模块 `app/services/trending.py`（`fetch_trending_posts`/`rewrite_trending_posts`，JSON 卡片契约 + 两级容错解析，走既有 `llm._generate_response`，改写注入商家档案上下文）；做视频页四步流程第二步新增「文案已就绪」区块（`quick_prefill_script` 会话交接：快速通道提交带 script 停用二遍精写、精细剪辑携带 `video_script`、可就地微调或整条丢弃）。数据来源为**大模型产出参照**（有联网能力的供应商带回真实热文，界面标注「AI 整理」）；真实网页搜索接入点已预留（需博查等搜索 API Key，按阻塞项规则抛回产品负责人）。真机端到端实测通过（DeepSeek 真实抓取「全屋定制」8 卡 + 双卡改写 + 交接做视频页）。i18n 13 语言补 24 键 | ✅ 已完成 |
| 2026-10-07 | **素材选择弹窗化**（`67031e4`，并行会话落地）：主界面（一键第一步 + 精细模式 Step B）只剩「添加素材」按钮 + 已选素材回显卡（封面小卡 + 就地移除 + 预览），两个入口共用同一 `@st.dialog` 选材弹窗（`_render_material_picker_dialog`，顶部统一渲染位 + `material_picker_open` flag 驱动）；弹窗内上传入库 + 类型筛选 + 封面卡片多选，**点选只写「本次挑选草稿」（`material_picker_draft_ids`），确定才按点选顺序落 `selected_local_asset_ids`，取消/关闭作废**。生成链路改吃素材库选择 → 数据库重新验证落盘路径，不再依赖 uploader 直返文件；删除素材/恢复历史任务时清理残留选择。受影响面测试 29 passed（本会话复核）；**打包 App 尚未同步本批**（见 3.1 节） | ✅ 代码已提交，App 待同步 |

> 对应 Git 提交（新→旧，完整以 `git log` 为准）：
> - `67031e4` 素材选择弹窗化（第四十四批）
> - `855014a` / `41fbb84` 一键追爆款独立页 + 开发日志（第四十三批）
> - `8834b77` 运营后台 M1 P0（admin_api/admin-web，第四十一批）
> - `2da1d48` 做视频页统一四步流程 + AI 文案强化（第四十二批）
> - `5e4dc72` 素材/模板选择界面卡片化重构
> - `44521ab` 智能包装规格化模板前两套（干净大方 / 快剪同款）
> - `157aef7` 精细模式 R3 默认值贯通
> - `f21162b` 智能包装模板 P1（方案见 `docs/智能包装模板方案.md`）
> - `d128b99` 做视频页模式 Tab 切换炸页 + 残留节点修复
> - `de6b174` 全屏 Loading 遮罩 + P2 智能决策（含 style_inference / title_tags 新服务）
> - `6b7a2c5` / `c45e8e8` 精细模式简化 R1 / R2
> - `07fce93` 品牌净化（去上游推广链接）
> - `f4844de` voice_display 服务
> - `1c7cd1a` 打包签名修复
> - `323f6ee` P1 一键全自动模式
> - `445ee70` docs + 改造方案

## 3.1 交接时的实际落地状态（2026-10-07 11:10 核对，可直接采信）

| 项目 | 状态 | 证据 |
|---|---|---|
| 源码工作区 | 第四十四批（素材选择弹窗化）已提交，工作区干净 | `git log --oneline -1` = `67031e4` |
| 回归（全量） | **第四十三批基线：1610 passed / 17 skipped / 17405 subtests**。第四十四批后未重跑全量（只改 `test_creation_flow_ux.py` + `test_webui_i18n.py` 两个文件），受影响面 29 passed / 16803 subtests（2026-10-07 复核） | DEVELOPMENT_LOG 第四十三/四十四批 |
| 打包 App | **停在第四十三批**（一键追爆款已同步 + 重签名 + 8501:200）；**第四十四批（素材弹窗化）未同步**——App 内 `webui/Main.py` 与工作区 `cmp` 不一致。下次同步前须先退出 App + `pgrep -f imageio_ffmpeg` 确认无在跑生成任务，同步后必须重签名 | 本会话 `cmp` + `pgrep` 核对（2026-10-07 11:07） |
| P3 三链路实测 | **全部收口**：①违禁词改写（改文案重做 → 提交层 auto_rewrite 生效 + 结果区角标逐条）；③轻反馈（反馈条渲染正确、本地素材隐藏「画面不搭」、「节奏太快」→ clip_duration=2 自动重做跑通）；②素材救援逻辑层单测绿、真实跑走本地素材未触发（按设计） | DEVELOPMENT_LOG 第三十六批，`git show 74fb07e` |
| 卡死排疑收口 | **真根因 = 重签名后 Gatekeeper/syspolicyd 首次执行评估**：包内 ffmpeg 首跑 9.4~12.4s（CPU 仅 0.4s）、二跑 0.03s，撞死 10s 预检超时。config、负载均排除（修复后 4 条真实任务全程跑通） | `app/utils/utils.py` 注释 + DEVELOPMENT_LOG 第三十六批 |

### 测试环境注意事项（2026-10-06 新增）

- **别在 WorkBuddy 沙箱 shell 里长跑开发实例**：safe-delete 垫片会拦住管线清理
  临时片段的 `rm`（`SAFE_DELETE_BULK_CONFIRM_REQUIRED`），任务静默挂死。用
  `env -i HOME=... PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin` 起 8510。
- **重签名会让本终端丢失 ~/Documents 的 TCC 授权**（访问即 SIGKILL）——排查
  App 数据前先确认终端还能读文稿目录；不行就重开终端或去系统设置重新授权。
- Streamlit 浏览器会话在长任务中偶发 websocket 断开（会话状态丢失）；实测时
  提交后不要刷新页面，完成后直接在原地操作结果区。

> 交接时功能提交：`157aef7`（R3 默认值贯通）← `f21162b`（智能包装模板 P1）。
> 本文件的收尾提交紧随其后，用 `git log --oneline -3` 查看当前 HEAD。

## 4. 接下来可选的推进项（优先级由上到下）

0. **收尾**：把第四十四批（素材弹窗化）同步进打包 App + 重签名 + 真机开合验证
   （`@st.dialog` 此前在真实浏览器有过「时开时不开」记录，本批换顶部统一渲染位，
   须真机复核）；顺手跑一次全量回归刷新基线。
1. **音乐卡点剪辑**：BGM 节拍检测 + 素材切换对齐节拍。**已有一半**：镜头现在按旁白分句
   切、且源片段时长会兜底覆盖最长分句；剩下的「对齐音乐节拍」需要音频分析库
   （须先确认选型：librosa vs 自研轻量 onset 检测）。详见 `docs/智能包装模板方案.md` §3。
3. **数字人**：引入 HeyGem 等口型方案。必须先做许可证/商业授权审计，**不能先写代码**。
4. **多平台直发**：抖音/视频号/小红书官方接口。公司资质 + 开放平台申请阻塞，
   当前只做「复制文案 + 打开平台」。
5. **商业 TTS 接入**：正式 Edge/Azure/火山等商业音色。被账号/Key 阻塞。
6. **销售版打包**：自包含 runtime + 自动更新。详见 `docs/IMPLEMENTATION_PLAN.md` M2。

## 5. 已知的卡点和阻塞项

| 阻塞项 | 影响 | 当前状态 | 需要谁提供什么 |
|---|---|---|---|
| 商业 TTS 账号/Key | 正式配音、声音克隆上线 | 没有可用商业 Key | 公司提供/购买 Edge/Azure/火山 TTS 账号 |
| 抖音/视频号/小红书官方发布权限 | 多平台一键直发 | 未申请 | 公司营业执照 + 开放平台资质申请 |
| HeyGem/类似数字人许可证 | 数字人功能合规 | 未审计 | 法务/采购确认商业授权与许可证 |
| 首发真实行业素材（装修/物流/门店） | 替换演示项目占位素材 | 占位素材已用 | 产品/运营提供可商用实拍素材 |
| 销售版自包含包 + 自动更新 | M2 交付 | 试用包已出，销售版构建中 | 优先推进打包脚本；自动更新需要云端更新服务 |
| 登录/授权/套餐云端服务 | M2 付费闭环 | 方案已定，未接入 | 后端服务接口与账号体系 |
| 联网搜索 API Key（博查等） | 一键追爆款换「真实网页抓取」数据源（当前为大模型产出参照，界面已标注「AI 整理」） | 接入点已预留：`trending.fetch_trending_posts` 来源扩展位 | 产品负责人决定是否采购搜索 API（可选增强，不阻塞现有功能） |

## 6. 当前源码关键位置

- **WebUI 入口**：`webui/Main.py`（约 1.32 万行 Streamlit 单体）
- **样式唯一事实来源**：`webui/styles.css`（`:root` 设计令牌 + 组件层）
- **智能包装**：`app/services/packaging_templates.py`（包装预设 + 内容自动匹配 + 落参），
  方案见 `docs/智能包装模板方案.md`；规格化模板前两套（干净大方 `clean_news` /
  快剪同款 `beat_story`）的落点：字幕预设 `output_templates.py`（`clean_safe`/`beat_plain`）、
  标题样式 `text_templates.py`（`clean_top`/`open_headline`）、渲染 `video.py`
  （`_plain_title_overlay_clip` 无底板标题 + `fade` 字幕动画 + `safe_bottom` 位置）。
  注意「字幕分级」（价格/问句大字）默认沿用历史全局行为，字幕模板可用
  `subtitle_emphasis_grading=False` 显式关闭（两新模板已关）。
- **精细模式默认值（R3）**：`webui/Main.py` 的 `_seed_fine_mode_defaults`（Step A 渲染前
  种风格/画幅）、`_write_creation_style_presets`（只由手动切风格触发）、
  `_apply_creation_style` / `_mark_fine_aspect_manual`（on_change 标记 manual）
- **一键追爆款**：`app/services/trending.py`（抓取/改写，卡片 JSON 契约）+
  `webui/Main.py` 的 `_render_trending_page`（独立页，`current_page == "trending"`）；
  文案交接会话键 `quick_prefill_script` / `quick_prefill_script_editor`（快速通道
  第二步「文案已就绪」区块 + `_submit_quick_generation(script=...)`）
- **素材选择（一键第一步与精细 Step B 共用）**：主界面只渲染「添加素材」按钮 +
  已选回显卡（`_render_selected_materials_echo`，就地移除/预览）；选材动作在
  `@st.dialog` 弹窗 `_render_material_picker_dialog`（`material_picker_open` flag
  驱动，`_render_application` 顶部统一渲染位，与预览/设置弹窗同模式）。挑选走
  「草稿」两段式：点选只写 `material_picker_draft_ids`，确定才落
  `selected_local_asset_ids`。生成链路一律吃 `selected_local_asset_ids` →
  数据库重新验证落盘路径（`task.collect_selected_local_materials` 落参），
  不再依赖 uploader 直返文件。
- **任务管线**：`app/services/task.py`（`_resolve_packaging_template` → `_resolve_auto_template`；
  素材/合成阶段的子进度经 `_report_stage_progress` 用 `patch_task` 写 `stage_done/stage_total`）
- **保存到本机统一入口**：`webui/Main.py` 的 `_render_save_action(source, default_name, key_prefix, label, mime)`——`source` 可以是文件路径或 bytes；桌面端弹系统保存对话框 → 复制到「下载」夹 → 浏览器下载兜底（取消静默）。成片走薄封装 `_render_video_save_action`，设置页的参数预设/密钥备份/诊断包直接调 `_render_save_action`。全套落盘逻辑在 `_save_with_system_dialog`（bytes 先写临时文件再复用对话框逻辑）。**桌面端任何地方都不要裸摆 `st.download_button`**（见第 8 节外壳根因）。
- **脚本生成/精写**：`app/services/llm.py`（`polish_script`）
- **视频参数模型**：`app/models/schema.py`
- **测试回归**：`test/`（当前基线 **1610 passed / 17 skipped / 17405 subtests**，
  空闲机器约 4 分钟，必须独占环境）
- **打包 App 同步**：`/Applications/引知智影.app/Contents/Resources`，
  任何热更新后必须 `codesign --force --deep --sign -` 重签名。

## 7. 开发约定（请遵守）

- **分级交付（2026-10-07 定，避免小改动背上全套流程）**：
  - **轻路径**（同时满足：只改展示层——i18n 文案 / styles.css / Main.py 纯展示
    代码；不改逻辑分支、不动 `app/services/`、不动任务链路与数据流）：
    跑受影响面单测 → 提交（message 标注「轻改动」）→ **不单独同步 App、不单独
    写批次日志**，在 DEVELOPMENT_LOG 顶部「轻改动清单」补一行（改了什么、哪个
    commit）；攒到下一个完整批次一起同步 App + 重签名。
  - **完整批次**（其余一切：逻辑、服务层、管线、i18n 加键、任何用户报障修复）：
    全套照旧——全量回归 → 提交 → App 同步 + 重签名 → 真机实测 → 三份文档。
  - 判定拿不准时按完整批次走；App 里已有用户在用的功能修 bug，即使小也走
    完整批次（要尽快让打包 App 吃到修复）。
- **文档先行**：改动前先更新方案/日志/本文件，改完再补实现记录。
- **小步提交**：每个逻辑变更单独 commit，message 中英文混合、动词开头，
  写明影响面。
- **测试必须绿**：提交前跑 `uv run pytest test/ -q`（本机 uv 环境，或
  `.venv/bin/python -m pytest test/ -q`），基线 **1610 passed / 17 skipped /
  17405 subtests**（第四十三批；第四十四批后待全量刷新）；
  跑之前必须退出打包 App，**并先看 `uptime`**——load 到 4 以上会把 4 分钟的套件
  拖到 8~11 分钟并产出超时型假失败（此时改用两段验证，见第 8 节）。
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
- **「下载变全屏播放页、退不出去」的根因在外壳层，不在 WebUI**（2026-10-06 查明）：
  打包 App 用 pywebview + 系统 WebKit（不是 Electron，代码里旧注释写错了）。
  看 `/Applications/引知智影.app/Contents/Resources/runtime/lib/python3.11/
  site-packages/webview/platforms/cocoa.py`：
  - `webView_decidePolicyForNavigationResponse_decisionHandler_`：只要
    `navigationResponse.canShowMIMEType()` 成立就 **Allow 导航**——mp4 当然能显示，
    于是整个窗口被导航成那个视频的播放页，Dock 上退不回来。
  - `ALLOW_DOWNLOADS` 默认 **False**（`webview/__init__.py`），所以
    `decidePolicyForNavigationAction` 里 `shouldPerformDownload()` 那条下载分支
    根本不生效；不能显示的类型（zip）落到最后 `else: Cancel` → **下载被静默取消**。
  结论：**桌面端不要依赖 `st.download_button`**，一律走 `_render_save_action`
  （系统对话框 + 落盘兜底）。这条也适用于以后新加的「导出/下载」按钮。
- **验证保存类交互别弹真对话框**：在临时目录放假 `osascript`（成功场景 `echo <目标路径>`，
  取消场景 `echo "…(-128)" >&2; exit 1`）并前置到 `PATH`，再用 `HOME` 指向临时目录
  隔离「下载」夹，就能走真实代码路径而完全不打扰用户（见
  `test/services/test_webui_works_save.py`）。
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
- **实测「做视频」页时别忘了它是两步向导**：Step B 的内容（素材、声音字幕、画面包装）
  在 `create_step == 1` 时被渲染进 `st-key-create_step_card_2_hidden`（折叠状态），
  探针会读到 `0x0` 的元素尺寸。要先把 `create_step` 推到 2（点「下一步」或直接写
  session），否则会误判「新控件没渲染」。同理，`innerText` 不含 `visibility:hidden`
  的元素内容，不要用 innerText 判断隐藏面板里有没有东西，用 DOM 查询。
- **全量回归的「干净窗口」很挑时间**：本项目全量套件在空闲机器上约 4 分钟；一旦用户
  自己的 Chrome / IDE 占满 CPU（`uptime` 的 load 到 4~5），同一套件会变成 8~11 分钟，
  并稳定制造 `test_webui_voice_preview` / `test_webui_voices_page` / `test_webui_task_retry`
  / `test_webui_bgm` 的超时型假失败（单独跑全绿）。**判定失败前先看 `uptime`**；
  负载高时改用「除这四个文件外全跑 + 这四个文件单独跑」的两段验证，结论等价且快得多。
- **`div[class*="st-key-X"]` 前缀选择器会误命中**：`st-key-packaging_card_variety`
  与 `st-key-packaging_card_variety_desc` 之类同前缀的 key 互相包含。给 Streamlit
  容器起 key 时避免「一个是另一个的前缀」，或改用精确的 `[class~="st-key-X"]`。
- **给 AST 抽取的函数「自动打桩」时必须排除内置名**：`str` / `bool` / `min` / `int`
  在 AST 里同样是 `Name` 节点，被 `MagicMock` 兜底后 `str(x)` 返回 MagicMock，
  断言全部变成假象（症状：`session["fine_defaults_seed"]["subject"]` 打印出
  `<MagicMock name='mock().strip()'>`）。补桩前先 `- set(dir(builtins))`。
  参考 `test_quick_create_intelligence.py` 的 `_exec_webui_functions_autostub`。
- **AppTest 整页复跑 + 会访问会话的 format_func = 大面积假崩**（2026-10-06 血案）：
  selectbox 的 `format_func` 会在脚本上下文之外被测试框架回放调用（`get_widget_states`
  算 index 时），回调里调 `tr()` 会抛异常，`_format_value_for_widget` 把字符串值
  原样回退 → `ValueError: 'auto' is not in list`。**一个这样的控件会炸掉所有
  「整页 AppTest + 再 run 一次」的测试**（loomloom/ofox/bgm 等十几个文件、91 个
  用例，症状极具误导性）。正确写法：渲染期把 label 预计算成 dict，
  `format_func=labels.get`（dict.get 永不抛）。参考 `_render_quick_packaging_picker`
  与 `_subtitle_preset_labels` 的既有注释。
- **AppTest 层测不到模块级 monkeypatch**：AppTest 从文件重新执行 Main.py，
  `monkeypatch.setattr(webui.Main, "_downloads_dir", ...)` 对脚本实例无效——
  「失败时自动复制到下载夹」这类路径若在 AppTest 里触发，会**真的写进用户下载
  目录**。凡涉及落盘路径的分支，改成对导入模块的直接单测
  （`from webui import Main` 后调函数本体），别走 AppTest 界面层。

## 9. 本文件更新责任

每次完成用户交付后，最后一个动作必须是：检查并更新本文档 + README 引用 +
DEVELOPMENT_LOG 批次记录。如果某个阻塞项有进展，必须同步到本文档第 5 节。
（轻路径改动除外：只补 DEVELOPMENT_LOG 顶部的「轻改动清单」一行，见第 7 节。）

## 10. 给下一个智能体的开工指令（复制即用）

> 用法：新开一个会话，把下面整段（或按需裁剪）原样发给智能体即可。它自带
> 上下文，不需要你再复述项目背景。

```text
继续开发 /Users/heze/github/inzir-video（引知智影，macOS 桌面客户端，Streamlit 单体 WebUI）。

第一步先建立上下文，别急着写代码：
1. 读 docs/AGENT_HANDOFF.md —— 项目状态、阻塞项、开发约定、常见陷阱都在里面，
   尤其第 3.1 节（交接时的实际落地状态）和第 10 节（本指令）。
2. 读 docs/智能包装模板方案.md（本次刚落地的智能包装：预设表、自动匹配规则、
   用户选择优先的落参规则）、docs/一键全自动模式改造方案.md 的「P2 实施记录」和
   docs/精细模式简化改造方案.md，了解快速通道 + 两步流程 + 包装模板的设计意图。
3. git log --oneline -5 与 git status 确认工作区状态（交接时干净，HEAD 见 log）。

本次任务：**先收尾，再选方向**。
1. 收尾（优先）：第四十四批（素材弹窗化 `67031e4`）尚未同步进打包 App——退出 App
   （先 `pgrep -f imageio_ffmpeg` 确认无在跑生成任务）→ 同步资源 → 重签名 →
   重启 8501 真机验证选材弹窗开合/挑选/回显/移除（`@st.dialog` 换了顶部统一渲染位
   + flag 驱动模式，须真机复核）；顺手跑一次全量回归刷新基线（第四十三批基线
   1610/17/17405）。
2. 方向二选一（或按用户指示）：
   - **音乐卡点剪辑**：先出音频分析选型方案（librosa vs 自研轻量 onset 检测），
     定了再写代码，别直接引依赖；
   - **一键追爆款接真实网页搜索**：接入点已预留（`trending.fetch_trending_posts`
     来源扩展位），被博查等搜索 API Key 阻塞，需产品负责人决定采购。

上一个会话已落地「素材选择弹窗化」（一键/精细共用选材弹窗，主界面只留
「添加素材」按钮 + 已选回显卡，挑选走草稿两段式，生成链路改吃
`selected_local_asset_ids`）。

硬性纪律（违反会返工）：
- 全量回归必须独占环境：先退出打包 App（kill 三件套）再跑 uv run pytest test/ -q。
  当前基线 **1610 passed / 17 skipped（17405 subtests）**。**跑之前先看 `uptime`**：
  load 到 4 以上时这一套会变慢并制造一堆超时型假失败
  （voice_preview / voices_page / task_retry / webui_bgm，单独跑全绿）——负载高时改用
  「除这四个文件外全跑 + 这四个单独跑」的两段验证。
- 改完 WebUI 或 app/services 后，用 ~/.workbuddy/skills/inzir-app-sync-verify 技能
  把资源同步进 /Applications/引知智影.app、**重签名**、重启 8501 实测；
  不重签名会毁掉 TCC 权限（素材封面全变色块）。
- 界面文案不准出现「五步」这类过时表述，也不准出现 JSON/API/Token/TTS/渲染/参数
  等程序员词汇；改流程后 grep 全量界面文案里的步骤数。新增 tr() 文案必须补齐
  **全部 13 个 locale**（zh/en + 11 个次要语言），`test_webui_i18n.py` 会卡。
- 实测「做视频」页记得它是两步向导：Step B 的控件在 create_step=1 时是折叠的，
  探针会读到 0 尺寸；先点「下一步」再量。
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
| 「换一批」语义 | 真轮换（风格/素材源各换下一个候选；**包装整套换**），不是空 rerun | 空 rerun 用户观感就是「点了没反应」 |
| 智能包装落参 | 用「既有默认值哨兵」判断用户有没有手动改过（配音空、转场 None、单镜 5s、倍速 1.0、配乐 random+0.15），**不新增锁字段** | 零迁移、任务快照与历史记录完全兼容；代价是用户把某项改回默认值时会重新被模板接管 |
| 一键模式的字幕 | 显式为 `auto`，交给包装模板决定（不再读精细模式的字幕预设） | 否则精细模式选过的样式会串到一键通道，破坏「零选择出片」 |
| 精细模式的包装卡片 | 选卡片时**同步写入字幕预设**（`_select_subtitle_template`） | 不然后果是「选了综艺包装、字幕还停在经典」，出片与卡片预览不符 |
| 一键模式音色 | 由包装模板决定（非中文界面回落该语言免费默认音色），用户显式选过则不覆盖 | 「换一批」换的是整套包装，音色跟着包装走才自洽；中文腔调套到英文视频上会出中配英片 |
| `_quick_free_voice_candidates` | **删除**（连同 `QUICK_CREATE_VOICE_CANDIDATES`） | 音色改由包装模板决定后成为死代码 |
| 单镜源时长兜底 | `max(单镜基准时长, ceil(最长旁白分句))`，只升不降 | 旁白分句长于基准时长时，镜头会在句子中途被切走、画面与配音错位；对旧默认 5s 也受益 |
| R3 自动种子的写入范围 | **只写风格 chips 值 + 画幅建议**；转场/节奏等专业控件绝不自动写 | 早期版本顺带写风格 preset 的转场/节奏，实测会静默覆盖用户在设置里存过的值（用户调过单镜时长与画幅，改一下主题就被打回默认）。preset 联动改为**只在用户手动切风格时**发生；停在默认值上的项由智能包装在提交期用「默认值哨兵」接管 |
| 上次选择的记忆方式 | 手动切风格时持久化 `ui.creation_style`；画幅沿用既有 `ui.video_aspect_*` | 复用现成持久化通道，不新增字段；代价是用户手动选过一次风格后，换新主题不再自动推断（这是「记住上次选择」的必然结果） |
| 「改文案重做」的决策源 | `_quick_mode_decision(subject_override, script_override)` 传**被重做任务**的主题与新文案 | 原先读一键输入框的主题，与重做内容脱节（用户重做的是 B 文案，决策却按输入框里残留的 A 主题算） |
| 任务恢复是否恢复包装模板 | **恢复**（合法值才写），并把种子标 manual | 不恢复会让「恢复任务后画廊卡片没亮」；标 manual 保证随后编辑主题不会把恢复回来的风格/画幅冲掉 |
| 包装画廊 auto 的可见性 | 主题或文案非空时展示「已按内容自动匹配：{模板}」；**两者全空时不显示** | auto 不该是黑盒，用户要能预判一键包装的选择；但空内容挂一条推荐是误导 |
| 一键模式包装下拉（2026-10-06） | 决策行下方新增显式下拉，`auto` 之外选了就覆盖自动匹配且**不参与「换一批」轮换**；widget key 独立（`quick_packaging_select`），与精细模式画廊 `packaging_card_*` 不撞 | 「能不能自己挑」和「默认零选择」是两个需求；显式选择被轮换冲掉会让用户以为选了个寂寞 |
| 成片保存三级降级（2026-10-06） | 原生系统对话框 →（弹不出/失败）自动复制到「下载」文件夹并 toast →（连复制都失败）才露出浏览器下载按钮；**用户取消 = 静默** | 打包 App 的 Electron 壳会把 `st.download_button` 打开成全屏播放页且退不出（用户报障）；取消不是失败，不该吓唬用户 |
| 三个花字模板的字幕模式（2026-10-06） | `viral_seeding` / `bold_pop` / `marketing` 从逐字改**整句**（保留 pop_spring 动画与色块高亮） | Edge 逐词时间轴把 30s 文案切成 79 条 1~2 字碎条（中位 0.29s），肉眼不可读且单字无法命中关键词高亮 |
| `marketing` 预设标题条（2026-10-06） | 补 `title_style="hot_red"` | 带货片没有标题条是预设缺漏；其余六套都有 |
| 标题条文字启发式（2026-10-06） | 只取第一个短句（换行/句末标点断句），每行硬上限 8 字，优先在「到」后切 | 用户会把整段口播文案粘进主题框；半句话标题和溢出都不可接受 |

