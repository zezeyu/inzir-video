"""本地接口层配置。"""

HOST = "127.0.0.1"
PORT = 8765

# SSE 进度事件：轮询引擎任务快照的间隔（秒）
SSE_POLL_INTERVAL = 0.5
# SSE 心跳注释间隔（秒），防止中间代理掐断空闲连接
SSE_HEARTBEAT_INTERVAL = 15.0
