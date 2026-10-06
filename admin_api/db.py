"""SQLAlchemy engine / session / Base。"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from admin_api import config


class Base(DeclarativeBase):
    pass


def _json_dumps(value) -> str:
    import json

    # ensure_ascii=False：中文以原文落库，服务端 LIKE 标签筛选才能命中
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value):
    import json

    return json.loads(value)


def _make_engine():
    kwargs: dict = {
        "future": True,
        "pool_pre_ping": True,
        "json_serializer": _json_dumps,
        "json_deserializer": _json_loads,
    }
    if config.DATABASE_URL.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(config.DATABASE_URL, **kwargs)


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    # P0 用 create_all；MySQL 阶段引入 alembic 迁移。
    from admin_api import models  # noqa: F401

    config.ensure_dirs()
    Base.metadata.create_all(engine)
