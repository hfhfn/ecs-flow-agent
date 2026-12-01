# -*- coding: utf-8 -*-
"""Supervisor：先路由意图，再执行订单 / 物流 / 售后 / 知识问答子流程。"""

from __future__ import annotations

from typing import Literal

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from ecs.langgraph_app.llm import create_structured_with_fallbacks
from ecs.langgraph_app.nodes.logistics import (
    ask_logistics_order,
    get_logistics,
    route_after_ask as logistics_route_after_ask,
)
from ecs.langgraph_app.nodes.order import (
    ask_order,
    get_order_detail,
    route_after_ask as order_route_after_ask,
)
from ecs.langgraph_app.nodes.postsale import (
    apply_postsale,
    ask_postsale_order,
    ask_reason,
    ask_type,
    check_eligibility,
    route_after_check,
    route_after_order,
    route_after_reason,
    route_after_type,
)
from ecs.langgraph_app.nodes.rag import chitchat, rag_answer, rag_retrieve
from ecs.langgraph_app.state import SupervisorState


class IntentResult(BaseModel):
    intent: Literal["order", "logistics", "postsale", "knowledge", "chitchat"]


def _keyword_intent(query: str) -> str:
    """LLM 分类失败时的关键词兜底。"""
    if any(word in query for word in ("物流", "快递", "到哪", "发货", "签收", "运单")):
        return "logistics"
    if any(word in query for word in ("售后", "退款", "退货", "换货", "保修")):
        return "postsale"
    if any(word in query for word in ("你好", "您好", "谢谢", "再见", "在吗")):
        return "chitchat"
    if any(word in query for word in ("订单", "取消", "收货地址", "收货人", "改地址", "修改")):
        return "order"
    return "knowledge"


def _order_goto(query: str) -> str | None:
    if any(word in query for word in ("取消", "不要了")):
        return "action_ask_order_id_before_shipped"
    if any(word in query for word in ("改地址", "收货地址", "收货人", "修改地址")):
        return "action_ask_order_id_before_delivered"
    return None


def classify(state: SupervisorState) -> dict:
    """用 LLM 做意图分类，失败时退回关键词。"""
    query = (state.get("query") or "").strip()
    intent = _keyword_intent(query)

    prompt = (
        "你是电商客服意图路由器。把用户输入归到以下之一：\n"
        "- order：查询订单、取消订单、修改收货信息\n"
        "- logistics：查物流、快递进度、是否发货、是否签收\n"
        "- postsale：退款、退货、换货、售后\n"
        "- knowledge：商品推荐、商品属性、价格、品牌、有哪些商品\n"
        "- chitchat：问候、感谢、闲聊\n\n"
        f"用户输入：{query}"
    )
    try:
        result = create_structured_with_fallbacks(IntentResult).invoke(prompt)
        if result is not None:
            intent = result.intent
    except Exception:
        pass

    goto = _order_goto(query) if intent == "order" else None
    return {"intent": intent, "goto": goto}


def route_intent(state: SupervisorState) -> str:
    return state.get("intent") or "knowledge"


def build_supervisor_graph():
    """构建统一入口图。"""
    graph = StateGraph(SupervisorState)

    graph.add_node("classify", classify)
    graph.add_node("order_ask", ask_order)
    graph.add_node("order_detail", get_order_detail)
    graph.add_node("logistics_ask", ask_logistics_order)
    graph.add_node("logistics_detail", get_logistics)
    graph.add_node("postsale_ask", ask_postsale_order)
    graph.add_node("postsale_check", check_eligibility)
    graph.add_node("postsale_type", ask_type)
    graph.add_node("postsale_reason", ask_reason)
    graph.add_node("postsale_apply", apply_postsale)
    graph.add_node("rag_retrieve", rag_retrieve)
    graph.add_node("rag_answer", rag_answer)
    graph.add_node("chitchat", chitchat)

    graph.add_edge(START, "classify")
    graph.add_conditional_edges(
        "classify",
        route_intent,
        {
            "order": "order_ask",
            "logistics": "logistics_ask",
            "postsale": "postsale_ask",
            "knowledge": "rag_retrieve",
            "chitchat": "chitchat",
        },
    )

    graph.add_conditional_edges(
        "order_ask",
        order_route_after_ask,
        {"detail": "order_detail", "end": END},
    )
    graph.add_edge("order_detail", END)

    graph.add_conditional_edges(
        "logistics_ask",
        logistics_route_after_ask,
        {"detail": "logistics_detail", "end": END},
    )
    graph.add_edge("logistics_detail", END)

    graph.add_conditional_edges(
        "postsale_ask",
        route_after_order,
        {"check": "postsale_check", "end": END},
    )
    graph.add_conditional_edges(
        "postsale_check",
        route_after_check,
        {"type": "postsale_type", "end": END},
    )
    graph.add_conditional_edges(
        "postsale_type",
        route_after_type,
        {"reason": "postsale_reason", "end": END},
    )
    graph.add_conditional_edges(
        "postsale_reason",
        route_after_reason,
        {"apply": "postsale_apply", "end": END},
    )
    graph.add_edge("postsale_apply", END)

    graph.add_edge("rag_retrieve", "rag_answer")
    graph.add_edge("rag_answer", END)
    graph.add_edge("chitchat", END)

    return graph.compile(checkpointer=MemorySaver())
