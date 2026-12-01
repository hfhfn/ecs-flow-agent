# -*- coding: utf-8 -*-
"""售后领域服务。"""

from __future__ import annotations

from datetime import datetime
from uuid import uuid4

from sqlalchemy import or_
from sqlalchemy.orm import joinedload

from ecs.core.db import SessionLocal
from ecs.core.orm import OrderInfo, OrderStatus, Postsale, PostsaleReason, SkuInfo
from ecs.core.services.orders import to_summary
from ecs.core.services.types import (
    OrderSummary,
    PostsaleApplyResult,
    PostsaleEligibility,
)


def list_orders_after_delivered(user_id: str) -> list[OrderSummary]:
    """列出已签收及之后、可申请售后的订单。"""
    with SessionLocal() as session:
        orders = (
            session.query(OrderInfo)
            .join(OrderInfo.order_status_)
            .options(joinedload(OrderInfo.order_detail))
            .filter(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
                OrderStatus.status_code >= 330,
            )
            .order_by(OrderInfo.create_time.desc())
            .all()
        )
        return [to_summary(order) for order in orders]


def check_eligible(order_id: str) -> PostsaleEligibility:
    """检查订单是否在售后资格内（已签收、7 天内）。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .join(OrderInfo.order_status_)
            .filter(OrderInfo.order_id == order_id)
            .first()
        )
        if not order:
            return PostsaleEligibility(
                eligible=False,
                message="未找到该订单。",
                order_found=False,
            )
        if order.order_status_.status_code < 330:
            return PostsaleEligibility(
                eligible=False,
                message="抱歉，该订单当前状态不支持售后申请。需要订单已签收后才能申请售后。",
            )

        check_time = order.delivered_time or order.create_time
        if check_time and (datetime.now() - check_time).days > 7:
            return PostsaleEligibility(
                eligible=False,
                message="抱歉，该订单已超过7天售后期限。",
            )

        return PostsaleEligibility(eligible=True)


def list_reasons(order_id: str) -> list[str]:
    """根据订单商品的类别，列出适用的售后原因。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .options(joinedload(OrderInfo.order_detail))
            .filter_by(order_id=order_id)
            .first()
        )
        if not order or not order.order_detail:
            return []

        sku_ids = [detail.sku_id for detail in order.order_detail]
        sku_infos = session.query(SkuInfo).filter(SkuInfo.sku_id.in_(sku_ids)).all()
        categories = list({sku.sku_category for sku in sku_infos})

        rows = (
            session.query(PostsaleReason)
            .filter(
                or_(
                    PostsaleReason.product_category.in_(categories),
                    PostsaleReason.product_category.is_(None),
                )
            )
            .all()
        )
        return [row.postsale_reason for row in rows]


def apply_postsale(
    order_id: str,
    postsale_type: str,
    postsale_reason: str,
) -> PostsaleApplyResult:
    """为订单的每个明细创建售后记录，并把订单置为售后中。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .options(joinedload(OrderInfo.order_detail))
            .filter_by(order_id=order_id)
            .first()
        )
        if not order:
            return PostsaleApplyResult(created_count=0, error="未找到该订单。")

        status_map = {
            "退款": "退款待审核",
            "退货": "退货待审核",
            "换货": "换货待审核",
        }
        initial_status = status_map.get(postsale_type, "退款待审核")

        created = 0
        for detail in order.order_detail:
            postsale = Postsale(
                postsale_id="pts" + uuid4().hex[:16],
                create_time=datetime.now(),
                order_detail_id=detail.order_detail_id,
                postsale_reason=postsale_reason,
                postsale_status=initial_status,
                receive_id=order.receive_id,
                refund_amount=detail.final_amount if postsale_type != "换货" else None,
                postsale_type=postsale_type,
            )
            session.add(postsale)
            created += 1

        order.order_status = "售后中"
        session.commit()
        return PostsaleApplyResult(created_count=created)
