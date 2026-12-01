# -*- coding: utf-8 -*-
"""业务服务返回的数据结构。

服务层不把 SQLAlchemy 实体直接交给 Action/节点，避免 session 关闭后的惰性加载，
也让 YAML 版和 LangGraph 版共享同一套返回类型。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal


@dataclass
class OrderLine:
    sku_name: str
    sku_count: int
    total_amount: Decimal | None = None
    discount_amount: Decimal | None = None
    final_amount: Decimal | None = None


@dataclass
class OrderSummary:
    order_id: str
    status: str
    lines: list[OrderLine] = field(default_factory=list)


@dataclass
class ReceiveInfoData:
    receive_id: str | None
    receiver_name: str
    receiver_phone: str
    province: str
    city: str
    district: str
    street_address: str


@dataclass
class PostsaleInfo:
    postsale_id: str
    status: str
    sku_name: str
    sku_count: int
    refund_amount: Decimal | None = None
    latest_logistics: str | None = None


@dataclass
class OrderDetail:
    order_id: str
    status: str
    create_time: datetime | None = None
    payment_time: datetime | None = None
    delivered_time: datetime | None = None
    complete_time: datetime | None = None
    lines: list[OrderLine] = field(default_factory=list)
    receive: ReceiveInfoData | None = None
    latest_logistics: str | None = None
    postsales: list[PostsaleInfo] = field(default_factory=list)


@dataclass
class OrderLogistics:
    order_id: str
    lines: list[OrderLine] = field(default_factory=list)
    logistics_id: str | None = None
    tracking: str | None = None


@dataclass
class PostsaleEligibility:
    eligible: bool
    message: str | None = None
    order_found: bool = True


@dataclass
class PostsaleApplyResult:
    created_count: int
    error: str | None = None
