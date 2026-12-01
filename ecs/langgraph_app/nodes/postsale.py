# -*- coding: utf-8 -*-
"""售后子图的节点。"""

from __future__ import annotations

from langgraph.types import interrupt

from ecs.core.services import postsale
from ecs.langgraph_app.state import PostsaleState


def ask_postsale_order(state: PostsaleState) -> dict:
    """列出已签收及之后的订单，让用户选择一个申请售后。"""
    user_id = state.get("user_id") or "1001"
    order_infos = postsale.list_orders_after_delivered(user_id)

    if not order_infos:
        return {
            "orders": [],
            "order_id": "false",
            "response": "您没有可申请售后的订单。",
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
            "message": "请选择要申请售后的订单",
            "options": options,
        }
    )
    return {"orders": order_infos, "order_id": selected}


def route_after_order(state: PostsaleState) -> str:
    order_id = state.get("order_id")
    return "check" if order_id and order_id != "false" else "end"


def check_eligibility(state: PostsaleState) -> dict:
    """检查订单是否满足售后条件。"""
    order_id = state.get("order_id") or ""
    eligibility = postsale.check_eligible(order_id)

    if not eligibility.order_found:
        return {"eligible": False, "response": "未找到该订单。"}
    if not eligibility.eligible:
        return {"eligible": False, "response": eligibility.message or "该订单暂不支持售后。"}

    return {
        "eligible": True,
        "response": f"订单 {order_id} 符合售后条件。",
    }


def route_after_check(state: PostsaleState) -> str:
    return "type" if state.get("eligible") else "end"


def ask_type(state: PostsaleState) -> dict:
    """询问售后类型。"""
    selected = interrupt(
        {
            "kind": "select_postsale_type",
            "message": "请选择售后类型",
            "options": [
                {"label": "退款 - 仅退款不退货", "value": "退款"},
                {"label": "退货 - 退货并退款", "value": "退货"},
                {"label": "换货 - 退回商品换新", "value": "换货"},
            ],
        }
    )
    return {"postsale_type": selected}


def route_after_type(state: PostsaleState) -> str:
    return "reason" if state.get("postsale_type") else "end"


def ask_reason(state: PostsaleState) -> dict:
    """询问售后原因，支持选择预设原因或手动输入。"""
    order_id = state.get("order_id") or ""
    reasons = postsale.list_reasons(order_id)
    options = [{"label": reason, "value": reason} for reason in reasons]
    options.append({"label": "其他原因", "value": "其他原因"})

    selected = interrupt(
        {
            "kind": "select_postsale_reason",
            "message": "请选择售后原因",
            "options": options,
        }
    )
    if selected == "其他原因":
        selected = interrupt(
            {
                "kind": "input",
                "message": "请输入售后原因",
            }
        )
    return {"reasons": reasons, "postsale_reason": selected}


def route_after_reason(state: PostsaleState) -> str:
    return "apply" if state.get("postsale_reason") else "end"


def apply_postsale(state: PostsaleState) -> dict:
    """提交售后申请。"""
    order_id = state.get("order_id") or ""
    postsale_type = state.get("postsale_type") or ""
    postsale_reason = state.get("postsale_reason") or ""

    result = postsale.apply_postsale(
        order_id=order_id,
        postsale_type=postsale_type,
        postsale_reason=postsale_reason,
    )
    if result.error:
        return {"response": result.error}

    type_text = {"退款": "退款", "退货": "退货退款", "换货": "换货"}.get(
        postsale_type, "售后"
    )
    return {
        "response": (
            f"您的{type_text}申请已提交！\n\n"
            f"- 订单号: {order_id}\n"
            f"- 申请类型: {postsale_type}\n"
            f"- 申请原因: {postsale_reason}\n\n"
            f"我们会在1-3个工作日内处理，请耐心等待。"
        )
    }
