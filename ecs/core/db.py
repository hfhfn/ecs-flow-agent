# -*- coding: utf-8 -*-
"""MySQL 连接与会话工厂。

业务层统一从这里获取 SessionLocal / engine。
连接参数可用 ECS_MYSQL_* 环境变量覆盖，默认值与现有 Demo 保持一致。
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

DB_HOST = os.getenv("ECS_MYSQL_HOST") or os.getenv("MYSQL_HOST") or "localhost"
DB_PORT = int(os.getenv("ECS_MYSQL_PORT") or os.getenv("MYSQL_PORT") or "3306")
DB_NAME = os.getenv("ECS_MYSQL_DATABASE") or os.getenv("MYSQL_DATABASE") or "ecs"
DB_USER = os.getenv("ECS_MYSQL_USER") or os.getenv("MYSQL_USER") or "root"
# 优先使用 ECS_MYSQL_PASSWORD，其次使用标准 MYSQL_PASSWORD；都没有时保留 Demo 默认值。
DB_PASSWORD = (
    os.getenv("ECS_MYSQL_PASSWORD")
    or os.getenv("MYSQL_PASSWORD")
    or "123321"
)

URL = (
    f"mysql+pymysql://{DB_USER}:{DB_PASSWORD}@"
    f"{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8"
)

engine = create_engine(URL)
SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
