# -*- coding: utf-8 -*-
"""订单子图。"""

from __future__ import annotations

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from ecs.langgraph_app.nodes.order import ask_order, get_order_detail, route_after_ask
from ecs.langgraph_app.state import OrderState


def build_order_graph():
    """构建订单查询子图。

    START → ask_order → (condition) → get_order_detail → END
                        └──────────→ END
    """
    graph = StateGraph(OrderState)
    graph.add_node("ask_order", ask_order)
    graph.add_node("get_order_detail", get_order_detail)

    graph.add_edge(START, "ask_order")
    graph.add_conditional_edges(
        "ask_order",
        route_after_ask,
        {"detail": "get_order_detail", "end": END},
    )
    graph.add_edge("get_order_detail", END)

    return graph.compile(checkpointer=MemorySaver())
