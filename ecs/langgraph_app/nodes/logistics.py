# -*- coding: utf-8 -*-
"""物流子图的节点。"""

from __future__ import annotations

from langgraph.types import interrupt

from ecs.core.services import logistics, orders
from ecs.langgraph_app.state import LogisticsState


def ask_logistics_order(state: LogisticsState) -> dict:
    """列出已发货订单，让用户选择一个查询物流。"""
    user_id = state.get("user_id") or "1001"
    order_infos = orders.list_orders(user_id, "action_ask_order_id_shipped")

    if not order_infos:
        return {
            "orders": [],
            "order_id": "false",
            "response": "暂无已发货订单",
        }

    options = [
        {
            "order_id": order.order_id,
            "status": order.status,
            "lines": [f"{line.sku_name} × {line.sku_count}" for line in order.lines],
        }
        for order in order_infos
    ]
    selected = interrupt(
        {
            "kind": "select_order",
            "message": "请选择要查询物流的订单",
            "options": options,
        }
    )
    return {"orders": order_infos, "order_id": selected}


def route_after_ask(state: LogisticsState) -> str:
    order_id = state.get("order_id")
    return "detail" if order_id and order_id != "false" else "end"


def get_logistics(state: LogisticsState) -> dict:
    """查询并格式化订单物流。"""
    order_id = state.get("order_id") or ""
    info = logistics.get_order_logistics(order_id)

    if info is None:
        return {"info": None, "response": "未找到该订单，请检查订单号是否正确。"}
    if info.logistics_id is None:
        return {"info": info, "response": "该订单暂无物流信息，可能还未发货。"}

    message = [f"- **订单ID**：{info.order_id}"]
    for line in info.lines:
        message.append(f"  - {line.sku_name} × {line.sku_count}")
    message.append(f"- **物流ID**：{info.logistics_id}")
    message.append("- **物流信息**：")
    if info.tracking:
        message.append("  - " + "\n  - ".join(info.tracking.split("\n")))

    return {"info": info, "response": "\n".join(message)}


def list_companies(state: LogisticsState) -> dict:
    """列出支持的快递公司。"""
    companies = logistics.list_companies()
    text = "".join(f"- {name}\n" for name in companies) or "- 无"
    return {"response": f"支持的快递有:\n{text}"}
