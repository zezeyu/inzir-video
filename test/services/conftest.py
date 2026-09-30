"""services 层测试的全局隔离夹具。

背景（2026-09-30 事故）：AppTest 驱动的测试会真实渲染 Main.py，页面渲染
会调用 ``update_config_nonblocking``；配置锁被占用时延迟刷盘线程最终会
直接调用 ``save_config``——绕过各测试对 ``try_save_config`` 的 patch，
把测试会话里的 ui 配置（如 enterprise 文案要求）写进开发者真实的
``config.toml``。当晚即造成 ``test_five_step_flow`` 等测试连锁失败。

这里把 ``config_file`` 重定向到每个测试自己的临时文件：真实
``config.toml`` 对测试永远只读。没有任何测试断言真实配置文件的内容。
"""

import pytest


@pytest.fixture(autouse=True)
def _redirect_config_writes(tmp_path, monkeypatch):
    from app.config import config as config_module

    monkeypatch.setattr(
        config_module, "config_file", str(tmp_path / "config-test.toml")
    )
