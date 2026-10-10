# 引知智影 UI 重构任务书：Electron + React + FastAPI（交 Muse 执行）

> 2026-10-09 产品负责人拍板：客户端 UI 从 Streamlit 换成 Electron + React，
> 中间加本地 FastAPI 接口层；**视频引擎一行不动**。本文档写给独立执行的
> AI 编码代理（Muse），24 小时无人值守。文档即任务全权说明——聊天记录
> 不算数，一切以本文与 docs/ 六件套为准。

---

## 0. 任务一句话

把桌面客户端的界面层从 Streamlit（webui/Main.py，约 1.5 万行）替换成
**Electron + React 18 + TypeScript + Tailwind CSS + shadcn/ui**，数据与
生成能力通过**本地 FastAPI 服务**暴露；`app/services/` 引擎（视频管线、
导演方案、素材库、任务层）**禁止改动**。运营后台（admin_api/admin-web）
不动。3 周工期压缩执行，本文给出 24 小时首推节奏（W1+W2 为主，W3 收尾）。

**为什么要换**（背景，帮助理解优先级）：
1. 迭代税太重：Streamlit 改一个小控件要 30~60 分钟（巨石文件 + 13 语种
   + CSS 军备 + 真机验证链），产品负责人实测不可接受；
2. 视觉天花板：Streamlit 控件外观被框架锁死，产品"卖相不够"；
3. WKWebView（pywebview 壳）合成怪癖：蒙版闪屏修了四轮、点击穿透等，
   Chromium 一致性可根除。

---

## 1. 仓库现状盘点（接手前先读）

| 子系统 | 位置 | 本次处置 |
|---|---|---|
| 视频引擎 | `app/services/`（task 管线、llm、director、voice、material、video、local_library、packaging/output/text/style 模板注册表） | **禁区，一行不改** |
| 数据模型 | `app/models/schema.py`（VideoParams 等） | 禁区（新增可选字段可以，改语义不行） |
| Streamlit 客户端 | `webui/Main.py` + `webui/components/` + `webui/styles.css` + `webui/i18n/` | **替换目标**；迁移期并存，W3 末退役 |
| 运营后台 | `admin_api/`（FastAPI）+ `admin-web/`（React18+TS+AntD5） | 不动；**参考实现**（登录/媒体签名 URL/构建管线可复刻） |
| 桌面打包 | `packaging/macos/`（uv 内嵌运行时、bundle_launcher、native_window、build_bundle.sh） | W3 扩展：Electron 壳进包 |
| 测试 | `test/`（pytest 全量，约 1642 passed / 17 skipped）、`test_admin/`（独立） | 引擎测试必须保持全绿；Streamlit 专属测试随退役处置 |
| 文档 | `docs/`（PRD/ARCHITECTURE/DEVELOPMENT_LOG/IMPLEMENTATION_PLAN/PENDING_CONFIRMATIONS/ADMIN_*） | 每批同步更新（见 §10） |

日常命令：

```bash
.venv/bin/python -m pytest test/ -q        # 全量 ~7 分钟，必须全绿
.venv/bin/python -m ruff check app webui test   # 或限定改动文件
git diff --check
# 运行中的桌面 App：/Applications/引知智影.app（数据在 ~/Documents/引知智影/）
# 服务端口约定：Streamlit 8501（App）/ 8502（dev）；新 FastAPI 建议 8765
```

---

## 2. 目标架构（拍板结论，不要再选型）

```
┌─ Electron 桌面壳（替换 pywebview）────────────────────┐
│  ┌─ React 18 + TS + Vite + Tailwind + shadcn/ui ────┐ │
│  │  四步向导 / 素材弹窗 / 全屏进度 / 结果区 /        │ │
│  │  我的作品 / 我的素材 / 我的店铺 / 音色 / 设置     │ │
│  └──────────────┬──────────────────────────────────┘ │
│                 │ REST + SSE（127.0.0.1:8765）        │
│  ┌─ FastAPI 本地接口层（新增，薄）─────────────────┐  │
│  └──────────────┬─────────────────────────────────┘  │
└─────────────────┼────────────────────────────────────┘
      ┌─ app/services 引擎（进程内 import）───┐  ← 禁区
      └─ SQLite（storage/library/inzir-video.db）
         + storage/tasks、storage/local_videos ─┘  ← 数据格式不变
```

| 层 | 技术 | 说明 |
|---|---|---|
| 壳 | Electron（electron-builder 打包、electron-updater 自动更新） | 调试=用户内核（Chromium），根治 WKWebView 类怪病 |
| 前端 | React 18 + TypeScript + Vite + Tailwind CSS + shadcn/ui | 组件源码在仓库内（shadcn 模式），AI 可直接改 |
| 前端状态/路由 | TanStack Query + zustand + react-router | 服务端状态与本地状态分离 |
| 接口 | FastAPI + uvicorn（复刻 admin_api 模式：异常信封、审计、媒体签名可选） | 引擎进程内直调，零 RPC 转换 |
| 进度推送 | SSE（`/api/tasks/{id}/events`）兜底 1s 轮询 | 全屏进度页实时 |
| 引擎/数据 | **不动** | 任务目录、script.json、SQLite 表结构全部兼容 |

**明确不选**（别再纠结）：Tauri（macOS 系统 WebView=把 WKWebView 的坑请
回来）；Vue/Element（可行但 React+TS 是 AI 语料最厚、admin-web 资产可复刻
的一档）；Flutter（桌面 Web 生态弱）。

---

## 3. 硬约束（违反=返工）

1. **引擎零改动**：`app/services/**`、`app/models/**` 不许改。需要新能力
   就在接口层包装。唯一例外：为接口层新增纯辅助函数（不改既有函数签名）。
2. **数据兼容**：`storage/` 目录、SQLite 表、任务 `script.json` 快照格式
   不变——旧任务要能在新 UI 里查到、播放、下载。
3. **本地优先**：素材/成片留在客户电脑；新 UI 不上传内容；登录/权益是
   未来层（不在本任务范围）。
4. **零技术词汇**：界面文案禁止出现 API/JSON/Token/参数/渲染/日志等词
   （产品红线，历史上因此返工过）。技术日志不得出现在客户界面。
5. **视觉规范**（产品负责人审美，验收项）：主题色 `#2563EB`；卡片式布局、
   大圆角 16~20px、柔和阴影、留白充足；拒绝企业后台风（密集表格/紧凑
   间距）；侧边栏不要 emoji 图标（用 lucide 图标）；**任何子页面必须能
   返回上一页**；启动期不得弹引导/调试面板。
6. **中英双语**：zh 为主、en 兜底（次要语种已冻结，别翻译）。
7. **付费不自动扣费**：生成前展示用量/报价，用户确认才执行（全 AI 广告档）。
8. **每批收口**：代码+测试+`docs/DEVELOPMENT_LOG.md` 条目（六段式：需求/
   修改的主要模块/用户可见结果/验证/已知限制及下一步/文档同步）+ 中文
   约定式提交 + `git push origin main` + `git ls-remote origin main` 核对
   远端 HEAD == 本地 HEAD。
9. **并行安全**：动共享文件前 `git status --short` 看脏区；`git add` 只加
   显式路径，禁 `git add -A`；工作区可能有他人 WIP（勿动 `docs/ADMIN_*` 未
   完成条目、`storage/`）。
10. **不动用户真实数据**：`~/Documents/引知智影/`（已装 App 的数据目录）
    只读验证，不许写坏；测试用临时目录。

---

## 4. 引擎 API 清单（接口层要调的真实函数名）

提交与任务：

| 函数 | 用途 |
|---|---|
| `app.services.webui_task.submit_generation(task_id, params, **kw)` | 登记并后台启动生成（立即返回） |
| `app.services.state.get_task(task_id)` / `patch_task(...)` | 任务快照查询/更新（`sm.state`） |
| `app.services.webui_task.get_task_logs(task_id)` | 任务日志（**内部排查用**，不进客户 UI） |
| `utils.task_dir()` / `utils.storage_dir(name)` | 任务目录/存储目录 |

业务数据（SQLite，`local_library.LocalLibrary()`）：

| 方法 | 用途 |
|---|---|
| `list/get/add_local_asset(s)` / `remove_local_asset` | 素材库（含文件路径、封面、标签） |
| `list/get/upsert/remove/rename_local_work(s)` | 作品库 |
| `list/get/create/update/delete_merchant_profiles` | 店铺档案 |

生成能力：

| 函数 | 用途 |
|---|---|
| `app.services.llm.generate_script(...)` | 写文案（支持 `prefer_fast_model=True` 快档） |
| `app.services.director.generate_director_plan(...)` | 一次调用出「标题+文案+逐句剪辑指导」方案（内部 JSON，不给用户看）；`plan_to_script/plan_to_search_terms/sync_plan_sentences/order_local_materials` |
| `app.services.voice.*` | 音色列表/试听/克隆（细节读源码） |
| `app.services.packaging_templates/output_templates/text_templates/style_packs` | 包装/字幕配音/标题/风格包注册表（前端选项从接口拿，禁硬编码 id） |
| `app.services.thumbnail` / 封面工具 | 素材封面（软依赖，缺失降级） |

参数装配参考 `webui/Main.py::_submit_quick_generation`（一键通道默认值
都在那里，**照抄它的参数装配语义**，别自创）。
素材导入信任边界：只收 `storage/local_videos`（上传）与素材中心索引内
文件——照抄 `video.resolve_local_material_path` 的约束，别开新口子。

---

## 5. UI 页清单（Streamlit 现状 → React 目标）

| 页面 | 现状（webui/Main.py） | React 目标 |
|---|---|---|
| 首页 | 快捷入口三卡 + 最近作品 + 正在制作 | 保持信息架构，视觉重做 |
| **做视频四步向导** | 第①画面来源三档（用我的素材/AI 自动配/AI 生成）+ 素材弹窗；第②文案确认（AI 写好/自己写，可改）；第③包装模板（封面卡）/风格包；第④确认出片（汇总行/版本数/报价卡/一键剪辑） | 核心页，W2 完成；步骤条+分步卡照 `docs/design/desktop-prototype-v3.html` |
| 素材弹窗 | 多选草稿、类型筛选、吸顶操作条、点卡即选 | 独立组件；点卡即选（无「使用这个」按钮） |
| 全屏进度 | 六阶段（写文案→精修→配音→对字幕→挑画面→剪辑合成）+ 百分比 + 后台运行 | 保留现有视觉语言（用户点名保留）；SSE 驱动 |
| 结果区 | 成片播放/下载、文案可编辑重做、发出去、轻反馈重做、「再做一条」 | 保留；技术日志不出现 |
| 我的作品 | 卡片网格、发布、重做 | 保持 |
| 我的素材 | 封面卡网格、导入、标签 | 保持 |
| 我的店铺 | 档案表单（预设选项+示例占位） | 保持 |
| 音色选择 | 音色浏览器/试听/克隆 | 保持 |
| 设置 | 弹窗七页签（只渲染当前页签——性能坑） | 普通设置页 |
| 一键追爆款 | 独立模块（抓取→改写→去生成） | 后置（W3 或砍到第二批） |
| 精细模式 | 长表单（五步） | 后置为「高级模式」，第二期 |

---

## 6. 24 小时首推节奏（W1+W2 为主）

| 时段 | 交付 | 验收 |
|---|---|---|
| 0~6h | **FastAPI 接口层**（`client_api/` 或 `app/api/`，uvicorn 起在 8765）：任务提交/进度 SSE、素材/作品/店铺 CRUD、选项注册表、文件媒体（本地路径直读或签名 URL） | 进程内 httpx 冒烟：提交→查进度→查任务列表全通 |
| 4~8h | **设计系统**：Tailwind + shadcn 定制（主题令牌 #2563EB、圆角/阴影/字体），组件库（卡片/步骤条/封面卡/按钮/表单） | Storybook 可免；首页+向导第一屏视觉过目 |
| 8~18h | **做视频四步向导 + 素材弹窗 + 全屏进度 + 结果区**（React） | 一条真实出片全流程走通（引擎测试依旧全绿） |
| 18~24h | 作品/素材/店铺页 + Electron 壳（electron-builder、打包脚本并入 packaging/macos）+ 自动更新骨架 | `open` 新壳能走完出片；遗留清单落 PENDING_CONFIRMATIONS |

**并存策略**：迁移期 Streamlit 照跑（8501），新前端独立端口；W3 末 Electron
窗口指向新前端，Streamlit 退役。**每个 slice 独立收口**（代码+测试+日志+
提交推送），砍半也要交完整的。

---

## 7. 设计规范（验收对照）

- 主题：主色 `#2563EB`（Blue-600），导航可用 `#1e40af→#2563eb` 渐变；
- 卡片：圆角 16~20px、阴影柔和（`0 8px 24px rgba(35,55,110,.08)`类）、内边距充足；
- 字体：系统中文字体栈（PingFang SC 等）；标题最多两行省略；
- 图标：lucide-react（禁 emoji 当图标）；
- 反馈：任何点击有状态反馈（选中态=描边+对勾角标）；操作有 loading；
- 错误文案：说人话（发生了什么+下一步做什么），禁栈追踪；
- 原型对照：`docs/design/desktop-prototype-v3.html`（四步向导金样）。

---

## 8. 已知坑（2026-10 月实战换来的，别重新踩）

1. **WKWebView 合成怪癖**（蒙版闪屏/图层被回收/点击穿透）——Electron 换
   Chromium 根治，但迁移期 pywebview 还在跑旧 UI，动 styles.css 要同步。
2. **Streamlit 控件键机制**（widget key 写入时机、pending 中转、僵尸键）
   ——只影响旧 UI；读 Main.py 时别被绕进去。
3. **AST 抽取测试**：`test/` 里多处测试把 Main.py 的函数抽出来执行
   （`_exec_webui_function`），改 Main.py 常要补抽取命名空间桩；新 React
   代码不受此约束，但**别删这些测试**（并存期保护旧 UI）。
4. **i18n**：只维护 zh/en；`test_webui_i18n.py` 两条次要语种覆盖测试已
   skip（2026-10-09 拍板）。新前端的文案直接写组件内 i18n（zh/en）即可。
5. **时间字段是 UTC aware**（`utc_now_iso` 带 `+00:00`）：比较前归一，
   与 naive `datetime.now()` 比会 TypeError。
6. **SQLite/JSON 中文**必须 engine 级 `json_serializer(ensure_ascii=False)`。
7. **认证类 HTTP 测试用进程内 httpx**：token 过终端输出会被脱敏成占位符
   （误以为 401）。
8. **gitee push 假 IP 劫持**（Clash TUN 把 gitee 解析进 198.18.x）：症状
   `Connection closed by 198.18.x port 22`；解法见
   `docs/DEVELOPMENT_LOG.md` 历史条目（DoH 取真实 IP + HostKeyAlias 路由）。
9. **打包半同步 = 白屏**：rsync 同步代码到已装 App 要整树（app/ + webui/
   + resource/）；新 Electron 包同理，冒烟脚本必须 import 全部新模块。
10. **不要动**：`~/Documents/引知智影/`（客户数据）、`storage/`（开发数据）、
    工作区他人 WIP、`resource/fonts` 授权替换表（admin_api/fonts.py）。
11. **改一个按钮 ≠ 一件事**：老 UI 的税（i18n×13、测试桩）大多随迁移消亡
    ——新 UI 上别再引入同类全局同步义务。

---

## 9. 验证门（每批都要过）

```bash
.venv/bin/python -m pytest test/ -q        # 全量必须 0 failed（后台跑，别前台）
.venv/bin/python -m pytest test_admin -q   # 碰 admin_api 才需要
.venv/bin/python -m ruff check <改动文件>
git diff --check
cd <新前端目录> && npm run build            # tsc + vite build 必须过
```

真机验收：**已安装的 App 才算数**（用户只认 `/Applications/引知智影.app`）。
新壳验收至少：启动→首页→四步向导→真实出一条片→结果区下载。
UI/视觉改动要真截图过目（工具验不了审美）。

## 10. 无人值守纪律

- **别等拍板**：显而易见的决策直接做并记入 `docs/PENDING_CONFIRMATIONS.md`
  的决策记录；真正歧义/高风险才提问，且给出你已采用的默认。
- 每批写 `docs/DEVELOPMENT_LOG.md`（六段式，插在最新条目之前 = 新在上）；
  同步 `IMPLEMENTATION_PLAN.md` 当前执行项。
- 收尾报告给产品负责人：可点击的验收路径（点什么、按什么顺序）+ 遗留
  清单（诚实，不要"基本完成"式形容词）。
- 提交规范：`feat|fix|docs|chore(范围): 中文标题` + 要点列表 + 测试计数。

## 11. 交付物清单（24h 后对表）

1. FastAPI 接口层（含冒烟脚本）+ 新前端工程（React/TS/Tailwind/shadcn）；
2. 四步向导+素材弹窗+进度+结果区可走通真实出片；
3. Electron 壳可启动（打包脚本可后补）；
4. 全量测试 0 failed；开发日志条目；`PENDING_CONFIRMATIONS` 遗留清单；
5. 本文档的「执行记录」附录（Muse 追加：做了什么/没做什么/为什么）。

## 12. 参考文档索引

- `docs/PRODUCT_REQUIREMENTS_V1.md`（功能与验收，§4.2 向导/全 AI 广告/导演方案）
- `docs/design/director-json-spec.md`（方案 JSON=内部合同）
- `docs/design/desktop-prototype-v3.html`（UI 金样）
- `docs/ARCHITECTURE.md`（§10 组件化约束）
- `docs/ADMIN_PRD.md` / `docs/ADMIN_DEV.md`（后台规格，接口风格参照）
- `docs/DEVELOPMENT_LOG.md`（历史实现与坑的编年史，**先读最近 10 批**）

---

## 附录 E：Muse 自助区授权清单（2026-10-09 产品负责人拍板）

> 目的：清单内的事**直接干、不用请示**；清单外的事一句话报备
> （"我要做 X，超出自助区"），批准后本清单扩编。模糊大权限不给——
> 边界清晰比权限大更重要。

### E-1 自助区（免请示）

| 项 | 范围 | 状态 |
|---|---|---|
| 服务器部署区 | `/www/wwwroot/inzir-video-admin`、`/www/wwwroot/inzir-video-assets` 及以后 `inzir-video-*` 命名目录 | 已开通 |
| 服务进程 | 自己账号的 pm2：起/停/重启，端口 **8760~8799** 段 + 8088 | 已开通 |
| nginx 自己的站点 | 可编辑 `inzir-video-admin.conf`（该文件已归 muse）；`sudo /www/server/nginx/sbin/nginx -t` 与 `-s reload` 两条白名单命令（sudoers 已配，实测通过） | 已开通 |
| 数据库 | `inzir_video` 库内**建表/改表全自由**（表名带模块前缀，如 `trending_*`、`bgm_*`）；**不建新库**——确需新库时报备，产品负责人 Navicat 两行 SQL 就开 | 已开通（建表实测通过） |
| 依赖安装 | 自己沙盒/虚拟环境里的 pip / npm 随便装 | 已开通 |
| 前端构建部署 | 构建产物上传部署区，部署后 `chmod -R o+rX`（nginx 读权限，教训见 D/批注） | 已开通 |

### E-2 云 API 额度规则（产品负责人拍板）

- **充值永远由产品负责人做**：Muse 不自动消费、不自动续费、不绑支付方式；
- 余额告急（低于 20% 或约 5 元）→ **停下该功能 + 报备**，并附服务商控制台的
  **充值链接**给产品负责人，等充值到位再续；
- 云 API key 只进服务器配置文件（muse 可读、600 权限），**不进聊天、不进仓库、
  不进日志**。

### E-3 三样打死不放（永久边界）

1. **root / sudo 全家桶**——这台服务器跑着多个线上项目（ERP/物流/设计等），
   无人值守代理拿 root = 一条错误命令全员陪葬，没有撤销键；
2. **腾讯云主账号 / 宝塔面板 root / DNS 管理**——等于交出整台服务器和域名；
3. **支付商户密钥**（微信支付等）——只进服务器密文配置 + 人工确认流程。

### E-4 操作纪律

- 清单内：干完在开发日志记一笔即可；
- 清单外：一句话报备（做什么、为什么、影响面），批准后扩清单再动手；
- 出事故（服务挂、数据异常）：**先停手、立即报备**，不自行"修到好"。

## 附录 D：今晚冲刺清单——链路打通优先（2026-10-09 深夜下发）

> 产品负责人睡前拍板：**现阶段重点=①软件里能配 key ②能克隆 ③全流程
> 打通。商业手段（时长套餐/定价/赠送额度/账号）全部后议**——附录 C-1
> 降为后置，别花时间雕定价逻辑。Muse 云端开发，做完一批推一批，
> 明早产品负责人真机验收。

### D-1（P0）设置页配 key——明早第一件事

B-1 里的「AI 服务」和「声音引擎」两张卡提前做，其余页签后置：

- 填写：服务商选择 + 服务口令 + 模型档位；**口令输入框打码显示**（保存后
  只显示尾 4 位），不进日志、不回显全文；
- 「测试连接」按钮：通=绿勾+成功文案；不通=**说人话的错误**（"口令不对或
  已过期，请检查后重试"，禁技术词）；
- 保存生效：写 config.toml 现有键（llm_provider / <provider>_api_key /
  <provider>_model_name 等），重启服务后仍在（持久化验证）；
- 连通后打通链路：设置页配好 key → 向导里「AI 帮我写好」立刻能用真服务。

### D-2（P0）音色试听（B-2 提前，配套克隆用）

预录样本秒开 + 无样本走即时合成兜底 + 失败说人话。

### D-3（P0）克隆全链「我的声音」

1. **录音组件**：麦克风授权引导（macOS 权限弹窗前给一句"需要麦克风权限
   才能录你的声音"）、实时波形或时长计数、**最短 10 秒/最长 30 秒**提示、
   重录、录完试听自己的样本；
2. **克隆**：样本送服务端克隆（B-3 成本档：VoxCPM 云 API 配置 base_url
   即用 / Fish/MiniMax 备份），克隆中状态反馈（排队中→克隆中→完成）；
3. **落地**：音色列表新增「我的声音」分组置顶，克隆音色可试听、可设为
   默认、**可用于出片**（向导第③步选它配音）；
4. 一条视频用「我的声音」出片=本条验收通过。

### D-4（P0）模拟服务 + 端到端联调（云端沙盒没 key 也能全链验证）

沙盒没有真 LLM/TTS/克隆服务——**造一套开发用模拟服务**（仅测试环境启用）：
假 LLM（回固定文案）、假 TTS（生成静音/蜂鸣 wav 占位）、假克隆（返回样本
本身）。用模拟服务把「提交→写文案→配音→(克隆音色)→BGM→合成→结果页」
端到端自动联调跑通并留测试——**明早换真 key 就是真出片**。

### D-5（P1）错误路径说人话 + 打包

- 全链错误提示统一规范：发生了什么+下一步做什么，禁栈追踪禁技术词
  （key 无效/网络断/克隆失败/生成失败各一条友好文案）；
- `npm run dist` 出 macOS 安装包（打包脚本已在），装到 /Applications 冒烟：
  配 key→试听→克隆→出片全链在**已安装的 App** 里走一遍。

### 后议清单（今晚不做）

时长套餐/定价/赠送额度（C-1 能力部分后置）、账号体系（B2/B3）、
官方曲库入库（30~50 首免版权音乐，产品负责人自采）、支付通道。

### 明早验收清单（产品负责人照着点）

1. 设置→AI 服务/声音引擎→填 key→测试连接变绿→重启后配置还在；
2. 音色页→试听有声；
3. 录 15 秒→克隆→「我的声音」出现→试听像自己；
4. 用「我的声音」+ 选一首 BGM 做一条完整视频→结果页播放；
5. 全程任何报错必须是"人话"。

## 附录 C：时长套餐 + BGM 曲库（2026-10-09 产品负责人拍板下发）

> 商业模式拍板：**卖软件送配音时长、用完购买时长，用户永不自己配 API 口令**。
> 功能先开发，定价是后台配置不是代码（改价=改数字，不发版）。
> 本附录依赖账号体系（B2/B3）——挂在登录上做，无账号不消费。
>
> **优先级拍板（2026-10-09）：功能与链路优先——赠送额度、克隆是否含在
> 送的额度里、具体定价数字，全部后议。现阶段唯一总目标=五条链路端到端
> 走通**：①配音（选音色→试听→进成片）②克隆（录样本→服务端克隆→列表→
> 试听→出片）③BGM（曲库/上传→选择→成片配乐）④时长（预估→确认→扣减→
> 失败退时→余额显示）⑤设置（AI 服务/声音引擎配置→保存→生效）。
> 总验收：一条视频从头到尾含①~④全链不掉链子。定价逻辑做到"配置可改"
> 即可，别雕花。

### C-1 时长套餐（计费账本）

**统一计费口径：配音分钟数**（一条 1 分钟视频 ≈ 扣 1 分钟；克隆次数单独计
或折算分钟，由套餐配置决定）。

功能面（先把能力做出来，数字全走配置）：

1. **账本**：账户时长余额（分钟），入账两条线——购买 / 赠送（新机激活送
   时长）。后台可手动赠送。
2. **扣减流程**（付费铁律落进流程）：生成前按文案字数**预估扣时 + 显示余额
   → 用户确认 → 才开工** → 完成后按真实配音时长结算（预估锁定、多退少补）
   → **失败退时**。永不自动扣费。
3. **后台管理**（admin_api/admin-web，运营用）：套餐配置表（价格/时长/
   有效期/是否赠送档）——**定价改这里，不改代码**；订单/兑换记录；手动
   赠送；账本流水导出。
4. **用户端**：余额显示（设置页「我的额度」卡片 + 向导第④步报价行）、
   购买入口（先留接口和占位按钮「购买时长」，支付通道后接）。
5. 接口面：`GET /api/credits`（余额+流水）、`POST /api/credits/estimate`
   （预估扣时，可并入现有 quote/estimate）、购买回调预留。

**成本参照（估算，签约后校准）**：VoxCPM 云 ≈¥4/小时 → 10 元卖 1.5~2 小时；
自部署后 ≈¥0.5/小时 → 10 元卖 5~10 小时。**定价做成配置，随时可调。**

### C-2 BGM 曲库（官方曲库 + 用户上传双轨）

1. **官方曲库（我们运营）**：
   - **版权红线：只收免版权/可商用授权音乐**（CC0、免费商用授权类目），
     每首入库留**授权凭证存档**（来源链接+许可截图）。**严禁热门歌曲翻版/
     搬运**——侵权是产品事故。"热门"落地为**热门风格分类**：轻快/温暖/
     节奏/大气/国风/抒情等。
   - 首批入库目标：30~50 首，覆盖各分类。
   - **下载来源清单（2026-10-09 补，按此采买）**：
     | 站点 | 授权 | 用途 |
     |---|---|---|
     | Pixabay Music（pixabay.com/music） | 免版权可商用、无需署名 | **主力**，轻快/节奏/大气都有 |
     | Mixkit Free Music（mixkit.co/free-music） | 免费可商用 | 主力，风格全 |
     | YouTube Audio Library（YouTube 工作室音频库） | 免费可商用 | 备选 |
     | Free Music Archive（freemusicarchive.org） | 筛 CC0 / CC-BY 商用类目 | 备选 |
     | 爱给网（aigei.com） | **只下"可商用"类目**（部分素材仅限个人用） | 国风/中文向 |
     - 每首下载时**存授权凭证**：曲名、来源页 URL、许可名称、下载日期
       → 填进 BGM 管理页的授权信息字段（C-2 元数据已含）。
     - 自动抓取受限的站点（反爬/条款禁止批量）：改为产出「清单+直链」
       交人工下载，别硬爬。
     - **再钉一次红线**："热门 BGM"=热门**风格**（轻快/节奏/国风/大气），
       不是热门歌曲——抖音热歌的翻版/搬运=侵权事故，绝对禁止。
   - 后台管理（admin-web 新「BGM 管理」页 + admin_api 接口）：上传/下架/
     分类打标/试听/导出下载（方便我们自己搬运维护）。
2. **用户侧**：
   - 选曲库：向导第③步包装区（或精剪模式）加「背景音乐」选择器——按分类
     浏览、试听、点选、可"无 BGM"；选择进任务参数（现有 bgm 链路）。
   - 上传自己的音频：精剪模式可上传自己的 BGM/录音（`app/services/bgm.py`
     上传已有，30MB 上限，直接复用）。
3. 引擎侧（2026-10-09 产品负责人更正：**曲库不进安装包、不进 git 仓库**——
   30~50 首 ≈150MB 会撑爆包体和仓库）：
   - **云端曲库 + 用时下载缓存**：音乐文件托管在后台服务器存储（admin_api
     的存储目录/对象存储），git 里加 `.gitignore` 排除音频大文件（测试用
     几秒蜂鸣小样除外，KB 级可进仓库）；
   - 后台「BGM 管理」上传/下架的文件直传服务器；曲库元数据（名称/分类/
     时长/来源/授权）走数据库/索引；
   - 客户端：曲库列表接口只拉元数据（轻）→ 试听走流式或小样 → **选中才
     下载整首**到本地缓存（`storage/bgm_cache`，已下载不重复下；缓存上限
     + 设置页「缓存管理」可清理）→ 进成片；
   - 离线兜底：用户自己上传的音乐本地直用；应急无服务器时曲库可放网盘/
     OSS 直链（base_url 进配置）；
   - 任务侧走既有 `_BGM_SERVICES` 链路，不改引擎语义。

### C-3 验收

1. 时长链路：激活赠送入账 → 生成前预估+余额显示 → 确认才扣 → 失败退时
   → 账本流水对得上（后台可见每笔）；
2. BGM 链路：后台上传一首 → 前台可选可试听 → 成片有配乐；用户上传自己的
   音频 → 同样进成片；
3. 红线测试：曲库每首有授权凭证记录；无自动扣费路径；
4. 纪律照旧：全量 0 failed、日志、中文约定式提交推送。

## 附录 B：补全清单（2026-10-09 产品负责人验收后下发，优先级从高到低）

> 背景：四切片交付验收通过（引擎零改动、全量绿），但对表旧界面发现**功能
> 面缺失**：旧设置弹窗七个页签整体没进新 UI、音色试听做成了占位。本附录
> 是补全任务书，逐项照做，纪律沿用正文 §3/§9/§10。

### B-1（P0）设置页补全——对表旧设置弹窗七页签

旧位置：`webui/Main.py::_render_settings_dialog`（`settings_tab_specs`）。
新位置：`desktop-web/src/pages/Settings.tsx` + `client_api/routers/settings.py`（新建）。

| 旧页签 | 新 UI 落点 | 要点 |
|---|---|---|
| llm（AI 模型） | 设置页「AI 服务」卡片 | 服务商选择（选项来自 `app.models.llm_provider.get_llm_provider` 注册表 + 说明文案 `llm_provider_tips.<id>`）、服务口令、模型档位、测试连接按钮、保存；**文案零技术词**：不叫 API Key/Token，叫「服务口令/授权码」 |
| voice_engine（声音引擎） | 设置页「声音引擎」卡片 | 配音引擎选择（EdgeTTS 默认免费档 + 付费档置灰标注「即将开放」或按附录 B-3 接入）、口令、试音按钮 |
| material（素材服务） | 设置页「素材服务」卡片 | stock 素材源口令（Pexels 等） |
| interface（界面） | 设置页「界面」卡片 | 语言（已做）+ 主题/字号等旧界面有的项 |
| key_backup（口令备份） | 设置页「口令备份」卡片 | 导出/导入口令配置（旧实现 `_render_settings_transfer`） |
| cache（缓存管理） | 设置页「缓存」卡片 | 清理缓存/查看占用 |
| diagnostics（诊断） | 设置页「诊断」卡片 | 版本号、日志导出（内部排查用） |

接口面：`GET /api/settings`（分组返回全部配置）、`PUT /api/settings/{group}`、
`POST /api/settings/test-connection`（给「测试连接」按钮）。写配置落
`config.toml` 现有键（`llm_provider`、`<provider>_api_key`、`<provider>_model_name`
等，键名以 `app/config/config.py` 为准），**不新增配置格式**。

### B-2（P0）音色试听补回

旧实现参考：`webui/Main.py::_get_voice_preview_sample`（预录样本，秒开）+
完整试听（TTS 生成短句，真实语速）。新落点：

1. `client_api/routers/voice.py` 加：
   - `GET /api/voices/{voice_id}/sample` → 预录样本音频（无样本回落 404，前端降级为即时合成）
   - `POST /api/voices/{voice_id}/preview` body `{text?}` → 调引擎 TTS 生成 3~5 秒音频，走 media 路由播放
2. `desktop-web/src/pages/Voice.tsx`：音色卡上加「试听」按钮（播放态圆形动画反馈），删「暂未开放」占位注释。

### B-3（P1）音频能力接入（已拍板方案）

- **配音默认免费档**：EdgeTTS（现管线默认）；付费档（MiniMax/Fish Audio/
  ElevenLabs）接口预留、UI 置灰标注「即将开放」。
- **克隆音色「我的声音」**（2026-10-09 产品负责人更正：**克隆全走云端，
  永不让商家的电脑跑模型**）：录音/上传 10~30 秒样本 → 服务端克隆 →
  落到音色列表并可试听。服务端成本三档（2026-10-09 补充 VoxCPM 云 API 行情）：①起步档=VoxCPM
  云 API（面壁官方 cloud 或第三方转售，配音+克隆成本≈分/毛级，比
  Fish/MiniMax 便宜 10~50 倍；引擎已接 ModelBest 云，配置 base_url 即用）
  ②备份档=Fish Audio/MiniMax 付费云（中文效果口碑好，防单点）③降本档=
  自部署 VoxCPM（声纹不出自家服务器，可写进隐私承诺当卖点；量大再切，
  用户无感）。注意：克隆样本是客户声纹数据，第三方服务要评估合规。
  引擎能力都在（`app/services/voice.py`），链路按"服务端托管"设计，
  别做成本机推理。
- **BGM**：①内置免版权曲库（按情绪分类：轻快/温暖/节奏/大气）②用户上传
  （`app/services/bgm.py` 已有，30MB 上限）③AI 生成（ElevenLabs Music/
  Sonilo 已有接入，付费档进报价）。默认走 ①②，③进「AI 广告档」报价行。
- 付费铁律不变：任何付费生成先报价确认，永不自动扣费。

### B-4（P1）其余页签与遗留接续

按附录 B-1 表格把 material/interface/key_backup/cache/diagnostics 补齐；
「发出去」「音色试听→克隆」与自动更新源配置按 A 的遗留清单接续。

### 验收（每项都要真机走一遍）

1. 设置页七个卡片齐全，改口令→保存→重启服务后配置生效；
2. 音色页试听：预录样本秒开、无样本走即时合成、失败给"说人话"提示；
3. 克隆链路走通一条（录 10 秒→新音色出现在列表→试听）；
4. BGM 上传→任务参数带上→成片有配乐；
5. 全量测试 0 failed + 前端 build 过 + 开发日志 + 中文约定式提交推送。

## 附录 A：执行记录（Muse 追加，倒序）

### 2026-10-10（第七十九批）：模板体系 + 字幕规范 + 引擎转场

**背景**：产品负责人要求"像剪映一样完美"，解除引擎冻结，彻夜优化。

#### F.1 字幕/标题规范 v1（附录 G 需求）
- **文件**：`app/services/output_templates.py`、`app/services/text_templates.py`
- **字幕模板** `furniture_bottom`：
  - 字体：`SourceHanSansCN-Medium.otf`（叙黑体，项目自带）
  - 位置：`safe_bottom`（距底边 10%，规范 8-12%）
  - 动画：`fade`（0.4s 淡入 / 0.3s 淡出）
  - 字号：36px，描边 0.8（细）
- **标题模板** `furniture_title`：
  - 字体：`SourceHanSansCN-Bold.otf`
  - 渲染：`banner="plain"` 走 `_plain_title_overlay_clip`
    - 顶部 18%（规范 15-22%）
    - 字号 58px（字幕 1.6 倍）
    - 白字 + 75% 黑柔和阴影（非厚重描边）
    - 轻微呼吸（1.2%）或淡入
- **教训**：`NotoSansCJK-*.ttc` 在 `resource/fonts/` 不存在，必须用 `SourceHanSansCN-*.otf`

#### F.2 新增 4 热门包装模板
- **文件**：`app/services/packaging_templates.py`
- `price_crash` 💥：`hot_quote` 字幕 + `hot_red` 标题，2s 快剪，BGM 0.25
- `story_emotional` 💧：`emotional` 居中字幕 + `cream_sweet` 标题，5s 慢节奏
- `product_fast` ⚡：`marketing` 字幕 + `blue_bubble` 标题，2s 快剪
- `tutorial_pro` 📚：`furniture_bottom` 字幕 + `furniture_title`，无 BGM（`bgm_type="none"`）
- 另：`PACKAGING_ORDER` 补齐 4 模板，否则偏好链静默丢弃

#### F.3 引擎转场新增（第七十七批）
- **文件**：`app/models/schema.py`、`app/services/utils/video_effects.py`、`app/services/video.py`
- 新增：`FlashIn` / `FlashOut` / `BlurIn` / `BlurOut`
- `flashin_transition`：开头白闪 1→0；`blurin_transition`：高斯模糊 8px→清晰
- `combine_videos` 接入（闪白 0.6s、模糊 1s），`shuffle` 池 6→10 种
- 测试：`test_video_effects.py` 15 passed

#### F.4 LLM 快档接线（db87323）
- **规范**：量产型 `_generate_response` 调用一律带 `model_override=fast_model_override()`，不留"半途通道"
- 9 处调用点 + director 默认 llm_fn + trending 两处

#### F.5 标题质量收敛（第八十三批 2026-10-10）
**根因**（用户用反推视频 2 模板剪了一条视频，发现两个具体问题）：
1. 标题被一字不差切成「北美黑胡桃木的讲解不要超过20秒」→ 包装链路**只走启发式、不调 AI**，启发式还不剥指令文字
2. 大字报样式（hot_red 等）整片挂满 25.8 秒 → 该路径根本没 display_seconds 概念

**修复**：
- **`template_matcher.refine_title_lines_with_llm()`**（新）：包装链路过标题时优先调 LLM
  提 1-2 行 8 字内标题，失败回落启发式。LLM Key 缺失时零拖累。
- **`template_matcher.strip_command_phrases()`**（新，被 `match_template` 和
  `packaging_templates._heuristic_title_lines` 共享）：三轮迭代剥
  - 尾部：`不要超过 X 秒/控制在 X 秒/30 秒以内/简短一些`
  - 前缀：`请帮我写/麻烦给我/帮我做一个`
  - 残留中文标点兜底
- **`_title_overlay_clip` 显示窗口**：参数优先 → 模板兜底 → 默认 5s（之前是无上限）
- **新模板 `home_vlog`**：宋体标题+4s 显示窗口+`beat_plain` 字幕+`friendly_owner` 配音，
  进 `PACKAGING_ORDER` 末尾。对标用户反推的剪映参考片。

**回归**：
- 新增 4 项单测（`test_packaging_templates.py`）：指令剥离/启发式无残片/home_vlog 注册/规格
- 顺手补 Muse `a060a01` 漏改的 `test_output_templates.py` 稳定 ID 期望列表
- 定向回归 9 文件 **250 passed / 1 skipped / 73 subtests**
- 配置：`llm_fast_model_name=deepseek-flash`（config.toml 不入库，本地写）

### 2026-10-09（执行代理，Linux 云端无人值守，约 18h）

**做了什么（按 §6 切片，全部提交+推送+远端核对通过）：**

1. **Slice A**（`0be67a8`）：新建 `client_api/`——FastAPI 本地接口层
   （127.0.0.1:8765），§4 接口全覆盖：任务提交/查询/改名/列表/SSE 进度事件
   （六阶段+15s 心跳+终态断流）、素材/作品/店铺 CRUD、选项注册表
   （id 与文案全部来自引擎注册表 + `webui/i18n/zh.json`）、`/media` 五区直读
   （Range 206+防穿越）、AI 写文案/导演方案（`llm_fn` 注入点，失败降级只出文案）、
   音色列表。VideoParams 装配照抄 `webui/Main.py::_submit_quick_generation`。
   引擎 `app/services/`、`app/models/` 一行未改。
2. **Slice B**（`528bb1b`）：新建 `desktop-web/`（仓库内）——React 18.3 +
   TS 5.6 + Vite 5 + Tailwind 3 + shadcn 风格组件（源码在仓库内）；主题令牌
   （主色 #2563EB、圆角 18~20px、柔和阴影、中文字体栈）；基础组件
   （按钮/卡片/输入框/徽标/步骤条/封面卡/侧边栏/返回栏）；`lib/api.ts`
   （信封解包+SSE 订阅+1s 轮询兜底）；中英双语（zh 主）；首页 + 向导第①步。
3. **Slice C**（`aae94f7`）：向导第②步（主题+口气+AI 写文案可精修）、
   第③步（包装模板/风格包/声音）、第④步（汇总行/版本数/报价卡/一键剪辑调
   `POST /api/tasks`）；新增 `GET /api/quote/estimate`（AI 档用量预估，
   纯本地估算）；结果视频转 `/media` 直读（`video_url`/`video_urls`）；
   素材弹窗（筛选/多选/吸顶条/点卡即选）；全屏进度页（六阶段+百分比，
   SSE 优先/轮询兜底）；结果页（播放/保存/发出去占位/重做/再做一条）。
4. **Slice D**（`597a67d`）：我的作品（详情弹窗播放/改名/删除）、我的素材
   （筛选/上传/删除）、我的店铺（新建/修改/删除表单）、音色页
   （点卡即设默认，向导第③步自动带）、设置（中英切换+快捷入口+关于）；
   新建 `desktop-shell/`——Electron 33 主进程（启动即拉起
   `python -m client_api.main`，自动找 `.venv/bin/python`；轮询
   `/api/health` 后开窗加载 `desktop-web/dist`；`INZIR_DEV=1` 走 vite dev）；
   electron-builder 打包配置（mac dmg/win nsis）；electron-updater 骨架
   （仅打包后生效，更新源待配置）。

**验证数字：**

- 新增冒烟 `test/services/test_client_api_smoke.py`：**8 passed**
  （提交→查进度→查列表→改名→SSE→选项注册表→报价接口全通）。
- `npm run build`（tsc -b + vite build）：每次切片均通过。
- 全量 `pytest test/`（Slice C 收口时）：**1631 passed / 23 failed /
  19 skipped**（17311 subtests passed）。23 个失败全部是基线环境问题
  （`test_webui_*`/`test_trending_page` 等 Streamlit 界面测试：本 Linux 容器
  渲染英文与断言期望中文不一致；干净树复跑同样失败；已抽查确认根因未变）。
- 真实管线验证：ffmpeg 生成 2 段测试视频 → `POST /api/materials/upload`
  登记 → `POST /api/tasks`（自带文案、local 档）→ 任务真实进入引擎管线：
  写文案阶段直接通过（自带文案免 LLM 精修）→ 进入配音阶段。
- Electron 壳 xvfb 真机冒烟：`electron .` 启动后自动拉起 client_api
 （`ps` 见 `.venv/bin/python -m client_api.main`，`/api/health` 返回 ok），无报错。
- `ruff check` 改动文件全清；`git diff --check` 通过；四次推送均
  `git ls-remote` 核对远端 HEAD == 本地 HEAD。

**没做什么 / 为什么（遗留）：**

1. **完整出片（配音→字幕→挑画面→剪辑合成）未在沙盒走通**：本机无 LLM Key、
   EdgeTTS 网络不通、无 AI 画面 Key——配音是强制阶段，管线在配音阶段等待
   TTS 而无法继续。提交→写文案→配音的真实链路已验证，剩余阶段需在用户
   Mac 真机（有真实配置）验收。
2. **全量测试 23 个基线失败**：`test_webui_*`/`test_trending_page` 的 Streamlit
   界面测试在本 Linux 容器因语言渲染环境失败，干净树复现，与本批改动无关；
   0 failed 的验收场是用户 Mac 真机。
3. **占位功能**：「发出去」「精细剪辑」「从电脑上传」（向导内）、音色试听、
   自动更新源配置——需 TTS/更新服务或后续迭代。
4. **`npm run dist` 打包未执行**：electron-builder 打 Mac 应用需在 Mac 上跑；
   打包脚本已就位（`desktop-shell/package.json` 的 `dist`）。
5. **BGM 付费 Key 预检未搬入 client_api**（默认 bgm_type=random 不触发），
   前端开放配乐选择时再补。
6. 真机视觉（Chromium 实际渲染）待 Mac 上截图过目；Linux 字体/编解码与 Mac
   不完全一致。

**决策记录**：见 `docs/PENDING_CONFIRMATIONS.md`「决策记录（2026-10-09，
重构 Slice A，开发自行拍板）」7 条；另：`vite.config.js` 转译产物与
`*.tsbuildinfo` 加入 `.gitignore`；音色默认存本机 localStorage（未新增
服务端设置接口）；electron 二进制经 npmmirror 安装（代理直连 GitHub 超时）。

（执行中在此追加：日期 / 做了什么 / 验证数字 / 遗留）
