# 引知智影系统架构基线

> 最近更新：2026-09-25

## 1. 架构目标

MoneyPrinterTurbo 作为可替换、可同步的视频生成引擎，而不是承担全部商业系统职责。账号、租户、套餐、额度、任务、资产和审计由引知商业平台控制。

```text
Web / ERP / 运营后台
        │
        ▼
引知商业 API
├─ Identity：用户、租户、成员、SSO
├─ Entitlement：套餐、额度、功能权限
├─ Asset：上传、品牌资产、成片
├─ Job：任务、状态、重试、成本
└─ Audit：操作、调用、扣费审计
        │
        ▼
任务队列 ──→ Video Worker
               ├─ Script Provider
               ├─ Footage Provider
               ├─ TTS Provider
               ├─ Subtitle Provider
               ├─ Music Provider
               └─ MoneyPrinterTurbo Engine
```

销售版增加本地客户端边界：

```text
引知智影 Desktop（客户电脑）
├─ Client UI：小白创建流程、素材、任务、作品
├─ Desktop Host：安装、更新、进程、文件选择、系统集成
├─ Local API：Python/FastAPI，绑定 127.0.0.1 和随机鉴权令牌
├─ Local DB：SQLite，保存档案、素材索引、任务和作品元数据
├─ Video Engine：MoneyPrinterTurbo 适配层
├─ FFmpeg：剪辑、字幕、混音、转码
└─ Workspace：客户本地素材、缓存和成片
             │
             ├─→ 第三方 AI / TTS / 素材 Provider（用户 Key 或平台点数）
             ├─→ 引知控制服务（登录、授权、模板、更新）
             └─→ 内容平台（官方 API、分享能力或用户确认上传）
```

本地客户端不等于把开发 WebUI 直接暴露给客户。首发可以复用现有页面逻辑验证业务，
正式安装包必须隐藏终端、自动管理依赖和服务，并逐步由商业客户端页面替换内部
Streamlit 页面。

桌面宿主从第一天保持跨平台边界：共享客户端界面、本地 API、SQLite 和视频引擎，
macOS 与 Windows 只分别实现签名、公证/代码签名、系统凭证库、路径、安装器与硬件
编码适配。开发机先产生 macOS 测试包，Windows 构建和最终验收必须在 Windows 环境
完成，不能用跨平台编译成功代替真实安装验证。

## 2. 代码边界

目标目录（随实现逐步迁移，不在首次导入时大规模重写）：

```text
engine/       上游视频生成能力及最小适配层
backend/      商业 API
worker/       异步生成任务
web/          用户产品界面
admin/        引知运营界面
deploy/       容器、网关、环境模板
docs/         产品、架构、合规和运维文档
```

客户端化目标目录在实施时按最小改动逐步建立：

```text
desktop/      桌面宿主、安装、更新与客户端界面
app/          保留并适配 MoneyPrinterTurbo 领域能力
local_api/    仅本机可访问的任务和资产接口
storage/      开发期工作区；发行版迁移到系统应用数据目录
```

短期可以保留上游原目录运行，先通过适配器调用；完成回归测试后再做物理迁移，避免第一轮改造破坏生成能力。

### 2.1 创建页适配层

当前 Streamlit WebUI 在不改动生成引擎接口的前提下增加“小白化五步创建层”：

```text
行业模板 + 内容风格（稳定业务 ID）
              │
              ▼ 仅在用户主动切换时应用推荐值
页面 session_state / 高级设置
              │
              ▼
         VideoParams
              │
              ▼
现有校验、任务提交、历史参数快照与恢复
```

- 五步流程是参数编排层，不建立第二套生成模型；
- 行业模板负责文案方向，风格负责画幅、转场和镜头节奏等推荐值；
- 推荐值写入现有控件状态后即与普通参数相同，页面重绘不得反复覆盖用户修改；
- 专业控件延迟到“高级设置”展示，但仍在提交前完整构造 `VideoParams`；
- 付费 Provider 的询价、确认和幂等保护保持在原有边界内，不因简化 UI 绕过；
- 历史任务继续保存完整参数快照，行业模板和风格属于辅助创建元数据，不作为
  Worker 正确执行的必要条件。

## 3. 核心模型

### 3.1 当前本地业务库

开发版使用 `storage/library/inzir-video.db`（可用
`INZIR_LOCAL_LIBRARY_PATH` 覆盖）保存客户端业务数据：

- `merchant_profiles`：商家内容档案；
- `local_assets`：本地素材索引、商家归属、标签、来源和版权备注；
- `local_works`：作品库记录（按任务 + 版本唯一），保存标题、文案、生成
  参数快照、商家归属和成片路径。登记只做索引，不复制视频文件；成片文件
  丢失时读取标记为不可用。任务流水线在每个版本生成成功后幂等登记。

`local_assets.file_path` 使用规范化绝对路径并保持唯一。读取时重新检查文件
是否存在；移除索引不删除磁盘文件。通过浏览器上传的素材先以随机安全
文件名保存到 `storage/material_library/`，再写入索引；用户已有本地文件的原地
导入能力留给桌面宿主的系统文件选择器实现。

该 SQLite 不保存 Provider Key、平台 Token 或密码。发行版由桌面宿主将数据库
和素材目录映射到 macOS/Windows 的应用数据目录。

- `global_users`：跨产品统一用户；
- `tenants`：企业主体；
- `tenant_members`：用户与企业的角色关系；
- `plans` / `entitlements`：套餐与功能权益；
- `credit_accounts` / `credit_ledger`：额度账户和不可变流水；
- `video_jobs`：生成任务、状态、参数快照和成本；
- `video_artifacts`：脚本、音频、字幕、素材和成片；
- `brand_kits`：Logo、品牌色、片尾和联系方式；
- `provider_configs`：加密后的 Provider 凭证；
- `audit_logs`：敏感操作与管理操作审计。

业务数据必须包含 `tenantId`，资源访问同时校验 `tenantId + resourceId`，禁止只凭可枚举 ID 下载文件。

## 4. 任务状态机

```text
draft
 → queued
 → scripting
 → sourcing
 → voicing
 → subtitling
 → rendering
 → succeeded

任一执行状态 → failed → retrying → 原阶段
queued/执行中 → cancel_requested → cancelled
```

- 同一幂等键只创建一个有效任务；
- 成功后扣除最终额度，失败释放预占额度；
- 重试复用已有合格产物，避免重复产生 API 成本；
- Worker 不信任前端传入的租户、价格或 Provider 密钥。

客户端首版允许本地任务执行器代替远程队列，但必须继续使用明确状态机和持久化快照。
应用异常退出后，任务至少能够恢复为“可重试”，不能永久停留在处理中。

批量生成采用“批次 + 子任务”模型：批次保存公共文案和配置，子任务保存各自素材
组合、状态和产物。单个子任务失败不回滚已经成功的成片。

当前本地执行器先在父任务中持久化 `video_versions`子记录，每条包含序号、
`queued/processing/complete/failed` 状态、进度、成片、中间文件和失败
原因。子记录的一次失败只会记录警告并继续下一版本；全部失败时父任务
才进入失败。桌面本地 API 落地后，这些子记录迁移到 SQLite 专用表，以支持
进程重启后单版本重试。每个成功版本同时幂等登记进本地 `local_works`
作品库（客户端业务层），供预览、下载和再次生成；登记失败只降级为警告，
不影响任务完成状态。

## 5. Provider 设计

所有外部能力通过适配器：

- 文案：OpenAI-compatible / DeepSeek / 通义 / Kimi / 本地模型；
- 素材：Pexels / Pixabay / Coverr / 企业素材；
- 语音：Azure Speech 等具备明确商用条款的服务；
- 字幕：Whisper 或经审计的云服务；
- AI 图片/视频：后续按成本和许可证逐个接入；
- 存储：本地开发，生产对象存储。

Provider 配置包含超时、重试、熔断、用量、成本与可用地区，不把特定供应商逻辑写入业务页面。

## 6. ERP 集成

- 用户身份由统一用户中心映射；
- ERP 通过服务端签发一次性、短时效、单用途票据；
- 票据只包含必要标识，不在 URL 中携带客户隐私和永久 Token；
- ERP 创建视频任务时传项目资料快照或受控资源引用；
- 视频服务不得直接查询整个 ERP 数据库；
- 成片通过签名回调或服务端 API 回写 ERP。

## 7. 安全基线

- 密钥仅保存在服务端并加密；
- 下载使用鉴权接口或短时效签名 URL；
- 上传校验 MIME、扩展名、大小和解码结果；
- FFmpeg、字幕、文件名及命令参数不得由用户字符串直接拼接；
- Webhook 和素材 URL 获取需防 SSRF；
- 日志脱敏，不记录脚本中的敏感客户数据和完整密钥；
- 管理员调整额度必须写不可变流水和审计记录；
- 自动发布必须取得用户对平台、账号、内容和可见性的逐次明确确认。
- 本地 API 只监听回环地址，使用每次启动生成的随机令牌鉴权；
- Provider Key 优先使用 macOS Keychain / Windows Credential Manager，SQLite 只保存引用；
- 桌面页面不得开启 Node 集成，系统能力通过受限 IPC 白名单暴露；
- 更新包必须校验签名和哈希，禁止运行未验证的远程脚本；
- 第三方视频、音乐和字体进入安装包前必须通过发行审计。

## 8. 发布集成分级

1. `export`：导出视频、复制标题/正文/话题；
2. `share`：使用平台官方分享 SDK 或拉起平台发布页，由用户确认；
3. `api_publish`：取得平台权限后通过 OAuth 和官方 API 发布；

客户端不得以浏览器 Cookie、账号密码托管或非公开协议作为标准发布能力。每个平台
适配器独立维护权限、令牌刷新、频率限制和审核状态。

### 8.1 移动伴侣端

移动端通过引知控制服务与桌面任务进行受控协作，不直接访问桌面本地回环 API：

```text
手机伴侣端 → 引知控制服务 ← 桌面客户端
              │
              ├─ 账号与设备关系
              ├─ 轻量任务状态和作品元数据
              └─ 经用户确认的素材/成片传输凭证
```

手机端不托管桌面 Provider Key，不默认同步全部本地素材和成片。大文件传输需要用户
明确选择，并在后续版本通过对象存储短时凭证完成。

手机端不运行 FFmpeg/本地渲染（性能热节流、iOS/安卓后台限制、x264 的 GPL
许可证风险、双渲染栈维护成本）；渲染始终在桌面客户端，确有需求时评估云
渲染。具体论证见 `PRODUCT_REQUIREMENTS_V1.md` 第 11 节。

## 9. 上游同步策略

1. `upstream/main` 只用于获取 MoneyPrinterTurbo 更新；
2. 自有开发进入产品分支和自有远程仓库；
3. 上游更新先进入集成分支，执行生成回归与许可证差异检查；
4. 尽量通过适配层扩展，不在上游核心文件中散落商业逻辑；
5. 每次升级记录上游 commit、数据库变化、Provider 变化和资源许可证变化。

## 10. WebUI 分层架构与组件化（2026-10-07 立项）

`webui/Main.py` 已膨胀到约 14.7k 行（634KB）：导航、页面、弹窗、设置、
任务 UI 全部挤在一个模块里，改动互相牵连，AST 守护测试的锁面也越来越宽。
目标结构（渐进迁移，每步跑全量验证门后落地）：

    webui/
      Main.py        # 装配层：配置加载、session 初始化、弹窗挂载、页面调度
                     # （目标 ≤ 2000 行，不再放页面实现）
      core/          # 基础设施：tr/i18n、runtime config 保存、session 注册、
                     # flash、任务状态、媒体探测、封面 data-URI
      components/    # 纯渲染组件：步骤条、素材回显卡、模板卡、声音条、
                     # 进度层、弹窗壳（只吃参数与回调，不 import Main）
      pages/         # 页面：home / create / trending / works / assets /
                     # shop / voice / settings

迁移硬约束（每条都踩过坑）：

1. 组件与页面**禁止 import webui.Main**——Main.py 末尾的 ` _render_application()`
   裸调用会让 import 变成递归执行；共享能力一律进 `core/`，由装配层与
   组件共同 import。
2. 守护测试经 `_exec_webui_function` 从 Main.py AST 抽函数执行
   （`test_quick_create_intelligence.py`）；函数迁出 Main 时同步把测试的
   抽取源指向新文件，锁行为不锁位置。
3. i18n 键发现（`test_webui_i18n.py`）目前只扫 Main.py 的 `tr()` 字面量；
   组件/页面模块里的 tr() 键要同步登记进键集断言（扫描面随迁移扩展）。
4. `@st.dialog` 渲染位统一在 `_render_application` 顶部挂载、flag 驱动；
   弹窗实现可迁 components/dialogs/，挂载点留装配层。
5. 迁移顺序按「被引用最少 → 最多」：纯渲染组件 → 任务 UI → 页面 → 设置
   （设置最重，最后动）。

当前进度：第一批 = 做视频向导组件化（见实施计划「做视频向导改造与
WebUI 组件化专项」）。
