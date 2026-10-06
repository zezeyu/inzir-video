"""初始化脚本：``.venv/bin/python -m admin_api.seed``。

1. 确保初始管理员存在；
2. 把主仓 PACKAGING_TEMPLATES 官方模板导入为已上架记录（PRD 上线要求）。
"""

from __future__ import annotations

import logging

from sqlalchemy import select

from admin_api import config, enums_data
from admin_api.db import SessionLocal, init_db
from admin_api.models import Template

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("admin_api.seed")


def seed_templates() -> None:
    db = SessionLocal()
    try:
        rows = enums_data.packaging_seed_rows()
        existing = {t.code for t in db.scalars(select(Template)).all()}
        next_order = len(existing)
        for row in rows:
            if row["code"] in existing:
                continue
            db.add(
                Template(
                    **row,
                    status="published",
                    version=1,
                    sort_order=next_order,
                )
            )
            next_order += 1
            logger.info("imported template: %s (%s)", row["code"], row["name"])
        db.commit()
    finally:
        db.close()


def main() -> None:
    config.ensure_dirs()
    init_db()
    from admin_api.main import _seed_admin

    _seed_admin()
    seed_templates()
    logger.info("seed complete")


if __name__ == "__main__":
    main()
