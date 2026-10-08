"""引知智影桌面客户端本地接口层（FastAPI）。

Electron + React 前端通过 127.0.0.1:8765 与本层通信；本层进程内
import 引擎函数直调（app/services），不经过 RPC。引擎目录零改动。
"""
