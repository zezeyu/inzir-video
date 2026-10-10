# 引知智影（Claude Code 等智能体请先读）

**本仓库的智能体必读须知统一写在根目录 `AGENTS.md`——请先完整读它再动手。**

最重要的一条：**Streamlit 已退役（2026-10-09）**，`webui/` 目录冻结禁止修改；
当前架构 = Electron + React（desktop-web）+ FastAPI（client_api）+ Python 引擎（app/services，禁区）。
