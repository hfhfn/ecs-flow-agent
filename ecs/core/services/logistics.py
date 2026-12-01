# -*- coding: utf-8 -*-
"""物流领域服务。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.orm import joinedload

from ecs.core.db import SessionLocal
from ecs.core.orm import LogisticsCompany, OrderInfo
from ecs.core.services.orders import to_lines
from ecs.core.services.types import OrderLogistics


def list_companies() -> list[str]:
    """返回支持的快递公司名称。"""
    with SessionLocal() as session:
        rows = session.query(LogisticsCompany).all()
        return [row.company_name for row in rows]


def get_order_logistics(order_id: str) -> OrderLogistics | None:
    """查询订单物流；订单不存在返回 None，订单存在但未发货则 logistics_id 为 None。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .options(
                joinedload(OrderInfo.logistics),
                joinedload(OrderInfo.order_detail),
            )
            .filter_by(order_id=order_id)
            .first()
        )
        if not order:
            return None

        logistics_rows = sorted(
            order.logistics or [],
            key=lambda row: row.create_time or datetime.min,
            reverse=True,
        )
        if not logistics_rows:
            return OrderLogistics(
                order_id=order.order_id,
                lines=to_lines(order.order_detail),
            )

        latest = logistics_rows[0]
        return OrderLogistics(
            order_id=order.order_id,
            lines=to_lines(order.order_detail),
            logistics_id=latest.logistics_id,
            tracking=latest.logistics_tracking,
        )
