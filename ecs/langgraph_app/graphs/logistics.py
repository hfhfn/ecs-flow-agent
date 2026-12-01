# -*- coding: utf-8 -*-
"""物流子图。"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from ecs.langgraph_app.nodes.logistics import (
    ask_logistics_order,
    get_logistics,
    list_companies,
    route_after_ask,
)
from ecs.langgraph_app.state import LogisticsState


def build_order_logistics_graph():
    """已发货订单的物流查询子图。"""
    graph = StateGraph(LogisticsState)
    graph.add_node("ask_order", ask_logistics_order)
    graph.add_node("get_logistics", get_logistics)

    graph.add_edge(START, "ask_order")
    graph.add_conditional_edges(
        "ask_order",
        route_after_ask,
        {"detail": "get_logistics", "end": END},
    )
    graph.add_edge("get_logistics", END)

    return graph.compile(checkpointer=MemorySaver())


def build_logistics_companies_graph():
    """支持的快递公司查询子图。"""
    graph = StateGraph(LogisticsState)
    graph.add_node("list_companies", list_companies)

    graph.add_edge(START, "list_companies")
    graph.add_edge("list_companies", END)

    return graph.compile(checkpointer=MemorySaver())
