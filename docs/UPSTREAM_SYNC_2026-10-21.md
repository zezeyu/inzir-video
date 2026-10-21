# MoneyPrinterTurbo 近期更新核对（2026-10-21）

来源：[上游仓库](https://github.com/harry0703/MoneyPrinterTurbo)，按 `main` 最近 70 条提交核对，查询时 HEAD 为 `90f7701`。本项目已从上游分叉，以下是按现有 Electron + React + FastAPI 架构筛选的结果，不整批合并上游。

| 上游更新 | 本项目判断 | 本批处理 |
|---|---|---|
| [e25326e](https://github.com/harry0703/MoneyPrinterTurbo/commit/e25326e37d15002404778973e48215afaa57fde8)：中日文兜底标题按句末标点断开 | 本项目仍用旧的“标点后必须有空格”规则，中文常连成超长标题 | 已同步；英文小数仍不被拆开 |
| [b87b794](https://github.com/harry0703/MoneyPrinterTurbo/commit/b87b794)：清除只有闭合 `</think>` 的模型推理前缀 | 本项目只清理完整或未闭合的 `<think>` 块，网关省略开标签时会漏出思考内容 | 已同步 |
| [ff2a91c](https://github.com/harry0703/MoneyPrinterTurbo/commit/ff2a91c)：脱敏 URL 中只有单段密钥的凭据 | 本项目此前只匹配 `用户名:密码@`，单段密钥可能进错误提示 | 已同步 |
| [0ffe3ae](https://github.com/harry0703/MoneyPrinterTurbo/commit/0ffe3ae)：格式清理后空稿重试 | 本项目 `generate_script` 已按清理结果判空并重试 | 无需重复改动 |
| [c6d0af9](https://github.com/harry0703/MoneyPrinterTurbo/commit/c6d0af9)、[0b8af70](https://github.com/harry0703/MoneyPrinterTurbo/commit/0b8af70)：忽略分隔行和纯符号行，避免字幕时轴偏移 | 本项目配音字幕路径有相似调用，值得单独验证 | 另起字幕批次，配真实成片 A/B 后移植 |
| [403ea7d](https://github.com/harry0703/MoneyPrinterTurbo/commit/403ea7d)：旧 `webui/` 删除状态 | 本项目旧界面冻结，作品删除在新界面与本地接口维护 | 不移植旧界面代码 |
| [90f7701](https://github.com/harry0703/MoneyPrinterTurbo/commit/90f77011d7e3b46d382e6d0180dabfb6725ffee4)：静态图片运动选项 | 会改变视频渲染行为与用户可见画面，需要独立 A/B 出片验证 | 本批不夹带 |
| [0dc4e20](https://github.com/harry0703/MoneyPrinterTurbo/commit/0dc4e20)：新增模型服务商 | 用户已要求按实际配置和保存顺序调用，新增服务商须有接入与计费需求 | 暂不增加入口 |

本批同时完成写稿去模板腔：去掉强制五段式与无事实价格钩子；轻量清理只删除独立的空话行，保留档案数字与正文。验证结果记在 `docs/DEVELOPMENT_LOG.md`。
