"""异常信封：复刻 admin_api 的 code/message/data 三段式约定。

业务码按 HTTP 状态码×100+序号编排，与 admin_api 错开号段：
- 404xx：资源不存在
- 422xx：请求不合法 / 提交被拦下
- 500xx：服务端问题
"""

from __future__ import annotations


class BizError(Exception):
    """可预期的业务异常，转成统一信封返回。"""

    def __init__(self, code: int, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def ok(data=None) -> dict:
    return {"code": 0, "message": "ok", "data": data}


def envelope(code: int, message: str) -> dict:
    return {"code": code, "message": message, "data": None}


# 常用业务异常（消息一律说人话，禁技术词汇）
NOT_FOUND = lambda what: BizError(40401, f"找不到{what}，可能已被删除", 404)
BAD_PARAM = lambda msg: BizError(42201, msg, 422)
BLOCKED = lambda msg: BizError(42202, msg, 422)
