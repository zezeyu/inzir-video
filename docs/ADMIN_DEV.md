# 引知智影 · 运营后台管理系统 开发文档

| 项目 | 内容 |
|---|---|
| 文档版本 | v1.0（2026-10-06） |
| 读者 | 开发者 Hermes |
| 关联文档 | `docs/ADMIN_PRD.md`（需求文档，功能编号 F-xx/T-xx/C-xx 与本文对应） |
| 实施策略 | P0 一次交付最小可用后台；P1 按里程碑迭代；移动端仅预留（第 7 章） |

---

## 1. 技术选型与架构

### 1.1 选型（建议，可按团队熟悉度替换同类）

| 层 | 选型 | 理由 |
|---|---|---|
| 前端 | React 18 + TypeScript + Vite | 生态成熟；组件方案配 Ant Design 5（`@ant-design/pro-components` 加速后台 CRUD），主题 token 定制能力满足 PRD 第 6 章 |
| UI 组件 | Ant Design 5（定制主题） | 表格/表单/抽屉开箱即用；用 ConfigProvider 覆盖 token 对齐设计规范 |
| 状态/请求 | TanStack Query + Axios | 列表缓存、乐观更新、重试，天然匹配后台 CRUD |
| 后端 | Python FastAPI | 与主仓 `app/` 技术栈一致，桌面端团队可维护；自动 OpenAPI 文档 |
| ORM/DB | SQLAlchemy 2.0 + MySQL 8（开发期可 SQLite） | 模板/素材字段结构化 + 全文检索（name/tags 前 LIKE 后 FULLTEXT） |
| 对象存储 | S3 兼容（腾讯云 COS/OSS）+ CDN | 素材与缩略图分发；开发期可用本地磁盘 + Nginx 静态服务 |
| 媒体处理 | ffmpeg（服务端子进程） | 视频抽帧封面、时长/分辨率探测（ffprobe） |
| 鉴权 | JWT（access 2h + refresh 7d），RBAC | 简单够用；预留多端 token（第 7 章） |
| 部署 | Docker Compose（web / api / worker / mysql / nginx） | 与主仓 docker-compose 风格一致 |

### 1.2 架构

```
浏览器（React SPA，Nginx 托管静态资源 + /api 反代）
        │ HTTPS / JWT
        ▼
FastAPI（admin-api）
   ├── Auth/RBAC 中间件
   ├── 素材 / 分类 / 标签 / 模板 / 日志 REST API
   └── 上传入口（小文件中转；大文件 P1 预签名直传 COS）
        │                │
        ▼                ▼
   MySQL          媒体处理 Worker（队列：Celery/RQ，P0 可用 FastAPI BackgroundTasks）
                        │ ffmpeg 抽帧 / Pillow 压缩 / 卡片渲染
                        ▼
              对象存储（ originals / covers / thumbs / cards ）→ CDN
```

- **上传-处理解耦**：API 只负责接收落盘与登记记录（状态 `processing`），封面/缩略图/元信息提取由 worker 异步完成，完成后写回并把状态置 `active`（前端轮询或 SSE 刷新，P0 用 5s 轮询）
- **模板卡片渲染**：P0 用前端共用 React 组件渲染（后台与未来桌面 WebView 同构）；服务端卡片图（供桌面端原生列表直接用）为 P1，按 `template_id + version` 缓存

### 1.3 前端目录建议

```
admin-web/
├── src/
│   ├── api/            # Axios 实例 + 各资源 API 模块
│   ├── components/     # AssetCard / TemplateStyleCard / MediaPreviewDrawer / UploadZone
│   ├── pages/          # assets / templates / categories / tags / dashboard / login / audit
│   ├── styles/tokens.css   # 全部设计令牌（CSS 变量），组件一律引用变量禁裸值
│   ├── hooks/          # useAssetsQuery / useTemplateMutation ...
│   └── router.tsx
└── vite.config.ts
```

---

## 2. 数据模型与字段定义

> 字段与主仓桌面端模型（`app/models/local_library.py` 的 `LocalAsset`、
> `app/services/packaging_templates.py` 的 `PackagingTemplate`）**同名对齐**，
> 保证云端下发后桌面端可零转换消费。类型标注为 MySQL 列型。

### 2.1 `asset` 素材表

| 字段 | 类型 | 约束/默认 | 说明 |
|---|---|---|---|
| id | CHAR(36) | PK | UUID，与桌面端 LocalAsset.id 同构 |
| name | VARCHAR(255) | NOT NULL | 展示名，默认=文件名去扩展名 |
| kind | VARCHAR(10) | enum('video','image') | 类型（云端库不含 audio，与桌面区分） |
| category_id | CHAR(36) | FK category.id, NULL | 所属分类 |
| tags | JSON | `[]` | 标签数组（≤50），P0 用 JSON 列，量大后迁关联表 |
| file_key | VARCHAR(512) | NOT NULL | 对象存储 key（原始文件） |
| file_size | BIGINT | NOT NULL | 字节 |
| format | VARCHAR(10) | NOT NULL | mp4/mov/webm/jpg/png/webp |
| cover_key | VARCHAR(512) | NULL | 预览封面（宽≤1280） |
| thumb_key | VARCHAR(512) | NULL | 列表缩略图（宽 480，4:3，webp） |
| cover_time | FLOAT | NULL | 视频封面抽帧时间点（重选封面用） |
| width / height | INT | NULL | 像素 |
| duration | FLOAT | NULL | 秒（视频） |
| merchant_profile_id | CHAR(36) | NULL | 归属商家档案；NULL=公共素材库（F-13，P1 与主仓商家档案打通） |
| source_type | VARCHAR(20) | enum('local','uploaded','online','ai_generated') default 'uploaded' | 对齐 LocalAsset.source_type |
| license_note | VARCHAR(1000) | `''` | 授权/版权说明 |
| status | VARCHAR(10) | enum('processing','active','disabled') | processing=转封面中 |
| created_by | CHAR(36) | FK admin_user.id | 上传人 |
| created_at / updated_at | DATETIME | | UTC |
| deleted_at | DATETIME | NULL | 软删除（回收站 P2） |

索引：`(kind,status,updated_at)`、`(category_id)`、`FULLTEXT(name, tags)`（MySQL；SQLite 退化为 LIKE）。

### 2.2 `category` 分类表 / `tag` 标签表

| 表 | 字段 |
|---|---|
| category | id CHAR(36) PK；name VARCHAR(50) NOT NULL；parent_id CHAR(36) NULL（≤2 级，服务端校验深度）；kind_scope VARCHAR(10) NULL（仅视频/仅图片/全部）；sort_order INT default 0；deleted_at NULL |
| tag | id CHAR(36) PK；name VARCHAR(50) UNIQUE NOT NULL；usage_count INT default 0（冗余计数，合并/删除时校验）；created_at |

> 素材 tags 存字符串数组，tag 表做字典与计数；夜间任务或写入时对账 usage_count。

### 2.3 `template` 包装模板表（核心）

六要素列名与桌面端 `PackagingTemplate` dataclass 字段**一字不差**：

| 字段 | 类型 | 约束/默认 | 说明 |
|---|---|---|---|
| id | CHAR(36) | PK | UUID |
| code | VARCHAR(50) | UNIQUE NOT NULL | 稳定英文标识（如 `marketing`），下发与桌面端 `PACKAGING_TEMPLATES` key 对齐 |
| name | VARCHAR(100) | NOT NULL | 中文名（如「营销带货」） |
| description | VARCHAR(200) | `''` | 一句话场景描述 |
| icon | VARCHAR(16) | `''` | 表情图标（对齐桌面端 icon 字段） |
| accent | CHAR(7) | `'#4F46E5'` | 主题强调色（对齐桌面端 accent） |
| cover_key | VARCHAR(512) | NULL | 封面图（发布前必填校验） |
| **subtitle_template** | VARCHAR(50) | NOT NULL | 字幕样式 id → 桌面端 `output_templates.SUBTITLE_TEMPLATES` |
| **voice_template** | VARCHAR(50) | NOT NULL | 配音腔调 id → `VOICE_TEMPLATES` |
| **transition** | VARCHAR(30) | `''` | 转场（VideoTransitionMode 值；空=硬切） |
| **clip_duration** | INT | NOT NULL | 单镜基准秒数（节奏） |
| **clip_speed** | FLOAT | NOT NULL | 素材倍速 |
| **bgm_type** | VARCHAR(30) | NOT NULL | 配乐类型 |
| **bgm_volume** | FLOAT | NOT NULL | 配乐音量 0–1 |
| **title_style** | VARCHAR(50) | `''` | 标题条样式 id（`TEXT_TEMPLATES`）；空=不加 |
| keywords | JSON | `[]` | 自动匹配关键词（对齐 `recommend_packaging_template` 计分词表，运营可维护） |
| rhythm | VARCHAR(10) | 生成列/应用层 | fast/medium/slow（由 clip_duration 推导，应用层计算） |
| status | VARCHAR(10) | enum('draft','published','offline') default 'draft' | 上架状态 |
| version | INT | default 1 | 发布递增 |
| sort_order | INT | default 0 | 画廊排序（T-09） |
| created_by / created_at / updated_at / deleted_at | | | 同 asset |

约束：`code` 唯一且不可改；`subtitle_template/voice_template` 必须存在于桌面端枚举（服务端维护枚举字典表，接口 `/api/v1/enums` 下发，避免硬编码漂移）；发布时校验 `cover_key` 非空、六要素完整、`name` 唯一（在同 status=published 集合内）。

### 2.4 `admin_user` / `audit_log`

| 表 | 字段 |
|---|---|
| admin_user | id CHAR(36) PK；username VARCHAR(50) UNIQUE；password_hash VARCHAR(255)（bcrypt）；role enum('admin','operator')；status enum('active','locked')；last_login_at DATETIME |
| audit_log | id BIGINT PK；user_id FK；action VARCHAR(50)（login / asset.create / asset.delete / template.publish / template.offline …）；resource_type VARCHAR(20)；resource_id CHAR(36)；detail JSON（字段级 diff）；ip VARCHAR(45)；created_at |

---

## 3. 枚举字典（与桌面端对齐的权威来源）

服务端维护并随 `/api/v1/enums` 下发（前端下拉数据源，同时为桌面端同步接口复用）：

- `subtitle_templates`：字幕样式（id、名称、字体、描边、色块参数——卡片渲染所需全量字段）
- `voice_templates`：配音腔调（id、名称、情绪描述）
- `transitions`：转场（id、名称、图标）
- `title_styles`：标题条样式（id、名称、底色、描边、字体）
- `bgm_types`：配乐类型

> 来源：从主仓 `app/services/output_templates.py`、`text_templates.py` 导出 JSON。
> **维护约定**：主仓模板能力升级时同步更新字典，后台做只读消费，不允许后台自造 id。

---

## 4. 接口需求概要

### 4.1 通用约定

- Base：`/api/v1`；JSON；统一响应 `{ "code": 0, "message": "ok", "data": … }`，非 0 为业务错误
- 分页请求 `?page=1&page_size=24`，响应 `data: { items: [...], total, page, page_size }`
- 排序 `?sort=-updated_at`（- 前缀为降序）
- 鉴权：`Authorization: Bearer <jwt>`；除 login/enums 外全部需要
- 错误码：40101 未登录 / 40301 无权限 / 40401 资源不存在 / 40901 唯一性冲突 / 42201 参数校验失败 / 42901 锁定限流 / 50001 服务端错误

### 4.2 素材库

| 方法 | 路径 | 说明 | 对应需求 |
|---|---|---|---|
| POST | /assets/uploads | multipart 批量上传（≤20 文件），同步返回登记记录（status=processing） | F-01/02 |
| GET | /assets | 列表：keyword/kind/category_id/tags/source_type/status/merchant_profile_id + 分页排序 | F-04/07/08 |
| GET | /assets/{id} | 详情（含预览签名 URL） | F-09 |
| PUT | /assets/{id} | 编辑 name/category/tags/license_note | F-10 |
| POST | /assets/{id}/cover | 重选封面：视频传 time（秒），图片传 crop {ratio} | F-10 |
| POST | /assets/{id}/status | {action: 'enable'\|'disable'} | F-11 |
| POST | /assets/batch | {ids, action: 'recategorize'\|'tag_add'\|'tag_remove'\|'disable'\|'enable'\|'delete', payload} | F-11 |
| DELETE | /assets/{id} | 软删除 | F-12 |
| GET | /assets/{id}/references | 被哪些模板/商家档案引用（P1） | F-12 |
| GET | /assets/status?ids=… | 批量查处理状态（processing→active 轮询） | F-01 |

上传校验（服务端）：白名单扩展名 + magic number（mp4=`ftyp`、jpg=`FFD8FF`、png=`89504E47`、webp=`RIFF....WEBP`、mov=`ftyp qt`、webm=`1A45DFA3`）；大小上限视频 500MB/图片 20MB。

### 4.3 分类 / 标签

| 方法 | 路径 | 说明 |
|---|---|---|
| GET / POST | /categories | 树查询（含每分类素材计数）/ 新增（校验 ≤2 级） |
| PUT / DELETE | /categories/{id} | 改名/排序；删除需无子分类且提示素材数（素材移入未分类） |
| GET / POST | /tags | 列表（联想搜索 q 参数）/ 新建 |
| PUT / DELETE / POST | /tags/{id} · /tags/{id}/merge | 重命名 / 删除（提示 usage_count）/ 合并到目标标签 |

### 4.4 模板

| 方法 | 路径 | 说明 | 对应需求 |
|---|---|---|---|
| GET | /templates | 列表：status/sort 排序；返回渲染卡片所需全量字段 | T-01 |
| POST | /templates | 新建草稿（六要素 + keywords + cover） | T-02 |
| GET | /templates/{id} | 详情 | T-03 |
| PUT | /templates/{id} | 保存（published 模板 → 产生草稿版本） | T-03 |
| POST | /templates/{id}/publish | 校验+发布，version+1，写审计 | T-05 |
| POST | /templates/{id}/offline | 下架（二次确认由前端交互承担） | T-05 |
| POST | /templates/{id}/duplicate | 另存副本（code 自动加后缀，status=draft） | T-03 |
| DELETE | /templates/{id} | 软删除（仅 admin；前端要求输入名称确认） | T-04 |
| PUT | /templates/sort | {ordered_ids[]} 批量排序 | T-09 (P1) |
| POST | /templates/{id}/preview-video | 生成 5s 示例成片（P1，入队渲染） | T-08 |
| GET | /enums | 枚举字典（字幕/配音/转场/标题条/配乐） | §3 |

**桌面端同步接口（P1，本期仅预留）**：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | /sync/templates | 已上架模板清单（含卡片图 URL、sort_order、version），支持 If-None-Match/etag 增量 |
| GET | /sync/assets | 公共素材清单（桌面端按需增量拉取） |

### 4.5 其他

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | /auth/login · /auth/refresh · /auth/logout | 登录（锁定策略 5 次/10 分钟）/ 换发 / 注销 |
| GET | /me | 当前用户与角色 |
| GET | /audit-logs | 操作日志查询（user/action/date 筛选，P1） |
| GET | /stats/overview | 概览统计（P1） |

---

### 4.8 账号（仅管理员，C-05）

| 方法 | 路径 | 说明 | 功能 |
|---|---|---|---|
| GET | /accounts | 账号列表（username/role/status/last_login_at） | C-05 |
| POST | /accounts | 新建账号 {username, password, role: 'admin'\|'operator'}；用户名唯一、密码 ≥8 位 | C-05 |
| POST | /accounts/{id}/password | 重置密码 {new_password} | C-05 |
| POST | /accounts/{id}/status | {action: 'enable'\|'disable'}；不可停用自己、不可停用最后一个可用管理员 | C-05 |

全部动作写操作日志（audit）。运营访问返回 40303 无权限。

## 5. 关键实现要点

### 5.1 封面缩略图管线（worker）

```
视频：ffprobe -v quiet -print_format json -show_format -show_streams → duration/w/h
      ffmpeg -ss <cover_time 默认 1.0s；若平均亮度 < 20 则 +1s 重探，≤3 次>
             -i in.mp4 -frames:v 1 -vf scale=1280:-2 cover.jpg
             -vf "scale=480:-2,crop=480:360" thumb.webp
图片：Pillow 打开 → EXIF 转正 → cover(≤1280) + thumb(480×360 cover-crop, webp q=80)
      ↑ 检测真实格式（防 jpg 后缀的 png）
完成：回写 cover_key/thumb_key/width/height/duration，status=active；失败 3 次重试后 status=active 且 thumb 用类型图标兜底（不让单文件卡死列表）
```

- 同名幂等：cover_key = `covers/{asset_id}.jpg`，thumb 覆盖写；CDN key 加 `?v={updated_at}` 破缓存
- worker 并发：ffmpeg 进程池 ≤ CPU 核数；队列积压 >100 告警

### 5.2 大列表性能

- 缩略图全部走 CDN + 前端 `loading="lazy"` + IntersectionObserver 预载下一屏
- 列表接口只返回卡片所需字段（不含 license_note 长文本）
- 500+ 素材：分页硬上限 page_size ≤ 96

### 5.3 模板实时预览（T-07）

- 预览画布与样式卡片（后台/桌面端）共用一个 React 组件 `<TemplatePreview>`，props：template + 枚举字典
- 字幕/标题条样式按字典中的字体参数用 CSS 复刻（font-family/描边 text-shadow 多层/圆角色块/关键词高亮块）；字体文件从桌面端 `resource/fonts` 子集化后托管（注意字体版权，商用字体需确认授权）
- 服务端卡片图（P1）：同一逻辑用 Playwright 截图落 `cards/{template_id}_v{version}.webp`

### 5.4 上下架与版本

- published 模板编辑不直接生效：PUT 保存到草稿字段（或 shadow 行），publish 时合并 + version+1 + 审计 diff
- 下架是状态位，不删数据；桌面端 sync 接口只吐 published

### 5.5 安全

- 上传目录不执行、静态域名与 API 域分离；文件名服务端重写（UUID），保留原名仅存 name 字段
- 所有用户输入（素材名/标签/模板描述）渲染转义，防 XSS
- CORS 白名单；速率限制：登录 10/min、上传 60/min
- RBAC 在路由依赖层统一声明（`require_role('admin')`），不散落在 handler

---

## 6. 非功能性需求

### 6.1 性能

| 指标 | 目标 |
|---|---|
| 页面首屏（生产，CDN） | ≤ 2s（LCP），SPA bundle gzip ≤ 300KB（首屏 chunk） |
| 列表/筛选接口 | P95 ≤ 500ms（含 500 素材、20 模板量级） |
| 缩略图展示 | 列表滚动时可见卡片缩略图 300ms 内开始加载（CDN 命中） |
| 上传 | 100MB 视频在 20Mbps 上行 ≤ 90s；处理（封面+元信息）≤ 60s |
| 并发 | 20 运营并发操作无互踩；批量操作幂等（重试不重复） |
| worker | 封面生成吞吐 ≥ 60 个/小时/2C |

### 6.2 浏览器兼容

- 支持：Chrome ≥ 90、Edge ≥ 90、Safari ≥ 15、Firefox ≥ 90（近两年主流版本）
- 不支持：IE 全系、国产 XP 环境内核
- 使用特性需带 fallback：`webp`（Safari 14 前不支持 → 服务端按 Accept 头回退 jpg）、`dialog` 元素、CSS `:has()`（降级不破坏布局）
- 最低分辨率 1280×720 无横向滚动

### 6.3 响应式布局（断点）

| 断点 | 行为 |
|---|---|
| ≥ 1440 | 标准布局：侧栏 220px + 内容区，卡片网格 4–6 列 |
| 1280–1439 | 侧栏 220px，网格 4 列 |
| 1024–1279 | 侧栏折叠为 64px 图标栏，网格 3 列 |
| 768–1023 | 侧栏隐藏（汉堡抽屉），网格 2–3 列，表格横向滚动 |
| < 768 | 单列；管理操作降级（见第 7 章），预览抽屉改全屏 |

触控目标 ≥ 44×44px（为触屏设备顺手操作预留）。

### 6.4 其他

- **可维护性**：全部设计令牌落地 `styles/tokens.css` CSS 变量（命名同 PRD 6.2），组件内禁止硬编码色值/字号；组件库 token 覆盖集中在主题配置一处
- **可观测**：结构化日志（请求 id 贯穿）；上传/处理失败率监控；操作审计不可删改
- **备份**：MySQL 每日全量 + binlog；对象存储版本化开启
- **国际化**：文案集中管理（P0 仅中文，抽出 i18n key 结构，远期多语言不返工）

---

## 7. 移动端配套扩展方案（预留说明，本期不实施）

**定位**：管理动作（上传、批量编辑、模板六要素配置）留在 PC 网页端；移动端未来做「查看/审核伴侣端」，而非全功能后台。

已在本期埋好的预留：

1. **API 资源化**：全部接口按 REST 资源设计（§4），移动端 H5/小程序可直接复用，无需 BFF 适配层
2. **鉴权多端就绪**：JWT access/refresh 分离，refresh token 可按 device 维度签发与吊销（表加 device 字段即可）
3. **素材卡片移动适配**：缩略图/卡片组件基于 CSS 变量 + 弹性网格（断点已定义到 <768），未来 H5 列表可直接复用组件
4. **模板样式卡片成图**：服务端卡片图（§5.3，P1）产出后，移动端不需要自带渲染组件即可展示同款卡片
5. **触控目标与字体**：最小触控 44px、最小字号 12px 已入规范，移动端可用性不返工

未来扩展路径（建议）：P2 阶段以微信小程序/H5 实现「素材审核流 + 模板预览 + 上下架快捷操作」，复用本套 API 与卡片图资源；届时新增 `POST /assets/{id}/approve` 类审核语义接口即可，数据模型无需变更。

---

## 8. 里程碑建议

| 里程碑 | 内容 | 验收 |
|---|---|---|
| M1（P0，约 2 周） | 登录/RBAC + 素材上传/封面/列表/筛选/预览/编辑/批量 + 分类标签 + 模板 CRUD/上下架/样式卡片 + 操作日志 | PRD 第 7 章验收标准 1–5、7 |
| M2（P1，约 1.5 周） | 大文件直传、封面时间轴选帧、模板预览视频、排序、概览首页、桌面端同步接口、账号管理 | 同步接口在桌面端 demo 拉通 |
| M3（P2） | 回收站、暗色主题、视频悬停自动播放、移动伴侣端立项 | — |

## 9. 测试要求

- 单测：API 层（校验/权限/发布状态机）覆盖率 ≥ 80%；封面管线用固定样本视频/图片金样对比
- E2E（Playwright）：上传→列表出卡→预览→编辑；模板新建→发布校验→发布成功两条主链路
- 兼容性：Chrome/Edge/Safari/Firefox 各最新版 + Safari 15 实测一轮（重点 webp/字体）
- 性能：500 素材 + 20 模板数据集下压测列表接口 P95；弱网（3G 模拟）首屏表现
- 安全：上传恶意文件（伪造扩展名/超大文件）、越权访问（operator 调 admin 接口）、XSS payload 注入素材名

---

## 附：与主仓的对齐清单（Hermes 实施前必读）

1. `app/services/output_templates.py` → `SUBTITLE_TEMPLATES` / `VOICE_TEMPLATES`（枚举字典数据源）
2. `app/services/text_templates.py` → `TEXT_TEMPLATES`（标题条样式）
3. `app/services/packaging_templates.py` → `PackagingTemplate` 字段与七套官方模板初始数据（后台上线时以脚本导入为初始 published 记录）
4. `app/models/local_library.py` → `LocalAsset` 字段（同步接口的桌面端消费侧）
5. 字体版权：`resource/fonts` 中商用字体用于云端卡片渲染前需确认授权范围
