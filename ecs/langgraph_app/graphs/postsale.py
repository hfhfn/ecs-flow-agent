# -*- coding: utf-8 -*-
"""售后子图。"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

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
from ecs.langgraph_app.state import PostsaleState


def build_postsale_graph():
    """售后申请子图：选订单 → 校验 → 选类型 → 选原因 → 提交。"""
    graph = StateGraph(PostsaleState)
    graph.add_node("ask_order", ask_postsale_order)
    graph.add_node("check", check_eligibility)
    graph.add_node("ask_type", ask_type)
    graph.add_node("ask_reason", ask_reason)
    graph.add_node("apply", apply_postsale)

    graph.add_edge(START, "ask_order")
    graph.add_conditional_edges(
        "ask_order",
        route_after_order,
        {"check": "check", "end": END},
    )
    graph.add_conditional_edges(
        "check",
        route_after_check,
        {"type": "ask_type", "end": END},
    )
    graph.add_conditional_edges(
        "ask_type",
        route_after_type,
        {"reason": "ask_reason", "end": END},
    )
    graph.add_conditional_edges(
        "ask_reason",
        route_after_reason,
        {"apply": "apply", "end": END},
    )
    graph.add_edge("apply", END)

    return graph.compile(checkpointer=MemorySaver())
