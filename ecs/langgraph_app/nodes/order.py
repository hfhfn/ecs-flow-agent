# -*- coding: utf-8 -*-
"""订单子图的节点。"""

from __future__ import annotations

from langgraph.types import interrupt

from ecs.core.services import orders
from ecs.core.services.types import OrderDetail
from ecs.langgraph_app.state import OrderState


def format_order_detail(detail: OrderDetail) -> str:
    """把订单详情格式化为对话文本。"""
    message = [f"- [{detail.status}]**订单ID**：{detail.order_id}"]
    for label, value in {
        "创建时间": detail.create_time,
        "支付时间": detail.payment_time,
        "签收时间": detail.delivered_time,
        "完成时间": detail.complete_time,
    }.items():
        if value:
            message.append(f"  - {label}：{value}")

    message.append("- **订单明细**：")
    total_total = total_discount = total_final = 0.0
    for line in detail.lines:
        message.append(
            f"  - {line.sku_name} × {line.sku_count} | "
            f"{line.total_amount}-{line.discount_amount}={line.final_amount}"
        )
        total_total += float(line.total_amount or 0)
        total_discount += float(line.discount_amount or 0)
        total_final += float(line.final_amount or 0)
    message.append(f"  - **合计**：{total_total}-{total_discount}={total_final}")

    message.append("- **收货信息**：")
    if detail.receive:
        message.extend(
            [
                f"  - 收货人：{detail.receive.receiver_name}",
                f"  - 联系电话：{detail.receive.receiver_phone}",
                f"  - 收货地址：{detail.receive.province}"
                f"{detail.receive.city}"
                f"{detail.receive.district}"
                f"{detail.receive.street_address}",
            ]
        )
    else:
        message.append("  - 暂无收货信息")

    if detail.latest_logistics:
        message.append("- **最近物流信息**：")
        message.append(f"  - {detail.latest_logistics}")

    for postsale in detail.postsales:
        message.append(f"- [{postsale.status}]**售后ID**：{postsale.postsale_id}")
        message.append("- **订单明细**：")
        message.append(f"  - {postsale.sku_name} × {postsale.sku_count}")
        message.append(f"- **退款金额**：{postsale.refund_amount}")
        if postsale.latest_logistics:
            message.append("- **最近物流信息**：")
            message.append(f"  - {postsale.latest_logistics}")

    return "\n".join(message)


def ask_order(state: OrderState) -> dict:
    """查询订单并通过 interrupt 让用户选择一个。"""
    user_id = state.get("user_id") or "1001"
    goto = state.get("goto")
    order_infos = orders.list_orders(user_id, goto)

    if not order_infos:
        return {
            "orders": [],
            "order_id": "false",
            "response": "暂无订单",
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
            "message": "请选择订单",
            "options": options,
        }
    )
    return {"orders": order_infos, "order_id": selected}


def route_after_ask(state: OrderState) -> str:
    """选择有效订单则继续查详情，否则结束。"""
    order_id = state.get("order_id")
    return "detail" if order_id and order_id != "false" else "end"


def get_order_detail(state: OrderState) -> dict:
    """查询并格式化订单详情。"""
    order_id = state.get("order_id") or ""
    detail = orders.get_order_detail(order_id)
    if not detail:
        return {
            "detail": None,
            "response": "未找到该订单，请检查订单号是否正确。",
        }
    return {"detail": detail, "response": format_order_detail(detail)}
