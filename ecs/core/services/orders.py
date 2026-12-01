# -*- coding: utf-8 -*-
"""订单领域服务。

所有函数只负责查库/写库并返回普通数据结构，不关心对话话术或按钮。
"""

from __future__ import annotations

from datetime import datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import joinedload

from ecs.core.db import SessionLocal
from ecs.core.orm import OrderInfo, OrderStatus, Postsale, ReceiveInfo, Region
from ecs.core.services.types import (
    OrderDetail,
    OrderLine,
    OrderSummary,
    PostsaleInfo,
    ReceiveInfoData,
)


def to_lines(details) -> list[OrderLine]:
    """把订单明细 ORM 实体转成普通数据。"""
    return [
        OrderLine(
            sku_name=detail.sku_name,
            sku_count=detail.sku_count,
            total_amount=detail.total_amount,
            discount_amount=detail.discount_amount,
            final_amount=detail.final_amount,
        )
        for detail in details
    ]


def to_summary(order: OrderInfo) -> OrderSummary:
    """把订单 ORM 实体转成列表页摘要。"""
    return OrderSummary(
        order_id=order.order_id,
        status=order.order_status,
        lines=to_lines(order.order_detail),
    )


def to_receive(receive: ReceiveInfo) -> ReceiveInfoData:
    """把收货信息 ORM 实体转成普通数据。"""
    return ReceiveInfoData(
        receive_id=receive.receive_id,
        receiver_name=receive.receiver_name,
        receiver_phone=receive.receiver_phone,
        province=receive.receive_province,
        city=receive.receive_city,
        district=receive.receive_district,
        street_address=receive.receive_street_address,
    )


def _query_condition(user_id: str, goto: str | None):
    """根据 goto 值构建订单查询条件。"""
    match goto:
        case "action_ask_order_id_shipped":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status == "已发货",
            )
        case "action_ask_order_id_shipped_delivered":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status.in_(["已发货", "已签收"]),
            )
        case "action_ask_order_id_before_completed_3_days":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
                or_(
                    OrderInfo.order_status != "已完成",
                    OrderInfo.complete_time > datetime.now() - timedelta(days=3),
                ),
            )
        case "action_ask_order_id_before_delivered":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
                OrderStatus.status_code <= 320,
            )
        case "action_ask_order_id_before_shipped":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
                OrderStatus.status_code <= 310,
            )
        case "action_ask_order_id_after_delivered":
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
                OrderStatus.status_code >= 330,
            )
        case _:
            return and_(
                OrderInfo.user_id == user_id,
                OrderInfo.order_status != "已取消",
            )


def list_orders(user_id: str, goto: str | None = None) -> list[OrderSummary]:
    """按 goto 语义列出用户的订单。"""
    with SessionLocal() as session:
        orders = (
            session.query(OrderInfo)
            .join(OrderInfo.order_status_)
            .options(joinedload(OrderInfo.order_detail))
            .filter(_query_condition(user_id, goto))
            .order_by(OrderInfo.create_time.desc())
            .all()
        )
        return [to_summary(order) for order in orders]


def get_order_detail(order_id: str) -> OrderDetail | None:
    """查询订单详情，包含明细、收货信息、最新物流与售后。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .options(
                joinedload(OrderInfo.order_detail),
                joinedload(OrderInfo.logistics),
                joinedload(OrderInfo.receive),
                joinedload(OrderInfo.order_status_),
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
        latest_logistics = None
        if logistics_rows and logistics_rows[0].logistics_tracking:
            latest_logistics = logistics_rows[0].logistics_tracking.splitlines()[-1]

        postsales: list[PostsaleInfo] = []
        if order.order_status_ and order.order_status_.status_code >= 400:
            detail_ids = [detail.order_detail_id for detail in order.order_detail]
            latest_postsale_times = (
                session.query(
                    Postsale.order_detail_id,
                    func.max(Postsale.create_time).label("max_time"),
                )
                .filter(Postsale.order_detail_id.in_(detail_ids))
                .group_by(Postsale.order_detail_id)
                .subquery()
            )
            postsale_rows = (
                session.query(Postsale)
                .join(
                    latest_postsale_times,
                    and_(
                        Postsale.order_detail_id == latest_postsale_times.c.order_detail_id,
                        Postsale.create_time == latest_postsale_times.c.max_time,
                    ),
                )
                .options(
                    joinedload(Postsale.order_detail),
                    joinedload(Postsale.logistics),
                )
                .all()
            )
            for postsale in postsale_rows:
                postsale_logistics = sorted(
                    postsale.logistics or [],
                    key=lambda row: row.create_time or datetime.min,
                    reverse=True,
                )
                postsale_latest = None
                if postsale_logistics and postsale_logistics[0].logistics_tracking:
                    postsale_latest = postsale_logistics[0].logistics_tracking.splitlines()[-1]
                detail = postsale.order_detail
                postsales.append(
                    PostsaleInfo(
                        postsale_id=postsale.postsale_id,
                        status=postsale.postsale_status,
                        sku_name=detail.sku_name if detail else "",
                        sku_count=detail.sku_count if detail else 0,
                        refund_amount=postsale.refund_amount,
                        latest_logistics=postsale_latest,
                    )
                )

        return OrderDetail(
            order_id=order.order_id,
            status=order.order_status,
            create_time=order.create_time,
            payment_time=order.payment_time,
            delivered_time=order.delivered_time,
            complete_time=order.complete_time,
            lines=to_lines(order.order_detail),
            receive=to_receive(order.receive) if order.receive else None,
            latest_logistics=latest_logistics,
            postsales=postsales,
        )


def list_receive_infos(user_id: str) -> list[ReceiveInfoData]:
    """列出用户的全部收货信息。"""
    with SessionLocal() as session:
        rows = session.query(ReceiveInfo).filter_by(user_id=user_id).all()
        return [to_receive(row) for row in rows]


def get_order_receive_info(order_id: str) -> ReceiveInfoData | None:
    """查询订单当前使用的收货信息。"""
    with SessionLocal() as session:
        order = (
            session.query(OrderInfo)
            .options(joinedload(OrderInfo.receive))
            .filter_by(order_id=order_id)
            .first()
        )
        if not order or not order.receive:
            return None
        return to_receive(order.receive)


def find_receive_info(receive_id: str) -> ReceiveInfoData | None:
    """按收货信息 ID 查询。"""
    with SessionLocal() as session:
        row = session.query(ReceiveInfo).filter_by(receive_id=receive_id).first()
        return to_receive(row) if row else None


def save_receive_info(data: ReceiveInfoData, user_id: str) -> tuple[str, bool]:
    """保存收货信息，返回 (receive_id, 是否新建)。

    同用户、同姓名、同电话、同地址视为重复，直接复用已有记录。
    """
    with SessionLocal() as session:
        existing = (
            session.query(ReceiveInfo)
            .filter_by(
                user_id=user_id,
                receiver_name=data.receiver_name,
                receiver_phone=data.receiver_phone,
                receive_province=data.province,
                receive_city=data.city,
                receive_district=data.district,
                receive_street_address=data.street_address,
            )
            .first()
        )
        if existing:
            return existing.receive_id, False

        receive = ReceiveInfo(
            receive_id="rec" + uuid4().hex[:16],
            user_id=user_id,
            receiver_name=data.receiver_name,
            receiver_phone=data.receiver_phone,
            receive_province=data.province,
            receive_city=data.city,
            receive_district=data.district,
            receive_street_address=data.street_address,
        )
        session.add(receive)
        session.commit()
        return receive.receive_id, True


def update_order_receive(order_id: str, receive_id: str) -> bool:
    """把订单切换到指定收货信息。"""
    with SessionLocal() as session:
        order = session.query(OrderInfo).filter_by(order_id=order_id).first()
        if not order:
            return False
        order.receive_id = receive_id
        session.commit()
        return True


def cancel_order(order_id: str) -> str | None:
    """取消订单，返回取消前的状态；订单不存在返回 None。"""
    with SessionLocal() as session:
        order = session.query(OrderInfo).filter_by(order_id=order_id).first()
        if not order:
            return None
        old_status = order.order_status
        order.order_status = "已取消"
        order.complete_time = datetime.now()
        session.commit()
        return old_status


def list_provinces() -> list[str]:
    """列出全部省份。"""
    with SessionLocal() as session:
        rows = session.query(Region.province).distinct().all()
        return [row[0] for row in rows if row[0]]


def list_cities(province: str) -> list[str]:
    """列出指定省份下的城市。"""
    with SessionLocal() as session:
        rows = (
            session.query(Region.city)
            .filter(Region.province == province)
            .distinct()
            .all()
        )
        return [row[0] for row in rows if row[0]]


def list_districts(city: str) -> list[str]:
    """列出指定城市下的区县。"""
    with SessionLocal() as session:
        rows = (
            session.query(Region.district)
            .filter(Region.city == city)
            .distinct()
            .all()
        )
        return [row[0] for row in rows if row[0]]
