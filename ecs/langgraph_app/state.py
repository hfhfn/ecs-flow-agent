# -*- coding: utf-8 -*-
"""LangGraph 各子图的状态定义。"""

from __future__ import annotations

from typing import TypedDict

from ecs.core.services.types import (
    OrderDetail,
    OrderLogistics,
    OrderSummary,
)


class OrderState(TypedDict, total=False):
    user_id: str
    goto: str | None
    order_id: str | None
    orders: list[OrderSummary]
    detail: OrderDetail | None
    response: str | None


class LogisticsState(TypedDict, total=False):
    user_id: str
    order_id: str | None
    orders: list[OrderSummary]
    info: OrderLogistics | None
    response: str | None


class PostsaleState(TypedDict, total=False):
    user_id: str
    order_id: str | None
    orders: list[OrderSummary]
    postsale_type: str | None
    postsale_reason: str | None
    reasons: list[str]
    eligible: bool | None
    response: str | None


class SupervisorState(TypedDict, total=False):
    user_id: str
    query: str
    intent: str
    goto: str | None
    order_id: str | None
    orders: list[OrderSummary]
    detail: OrderDetail | None
    info: OrderLogistics | None
    postsale_type: str | None
    postsale_reason: str | None
    reasons: list[str]
    eligible: bool | None
    rag_context: list[str]
    response: str | None
