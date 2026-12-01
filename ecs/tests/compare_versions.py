# -*- coding: utf-8 -*-
"""YAML 版与 LangGraph 版的行为对比。

运行：
    python ecs/tests/compare_versions.py

只做真实 MySQL 的只读对比，不会修改订单数据。
"""

from __future__ import annotations

import asyncio
import re
import sys
import uuid
import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

from langgraph.types import Command

from ecs.core.services import logistics as logistics_service
from ecs.core.services import orders as order_service
from ecs.core.services import postsale as postsale_service
from ecs.langgraph_app.graphs.logistics import build_order_logistics_graph
from ecs.langgraph_app.graphs.order import build_order_graph
from ecs.langgraph_app.nodes.postsale import check_eligibility
from ecs.yaml_app.actions.logistics import ActionGetLogisticsInfo
from ecs.yaml_app.actions.order import ActionAskOrderId, ActionGetOrderDetail
from ecs.yaml_app.actions.postsale import ActionCheckPostsaleEligible


class Tracker:
    def __init__(self, slots: dict | None = None):
        self.slots = dict(slots or {})

    def get_slot(self, name):
        return self.slots.get(name)

    def set_slot(self, name, value):
        self.slots[name] = value


def normalize(text: str) -> str:
    return re.sub(r"[\s*]+", "", text or "")


def button_order_ids(responses: list[dict]) -> list[str]:
    ids = []
    for response in responses:
        for button in response.get("buttons", []):
            match = re.search(r"order_id=([^)]+)", button.get("payload", ""))
            if match and match.group(1) != "false":
                ids.append(match.group(1))
    return ids


async def yaml_order_ids(user_id: str, goto: str) -> list[str]:
    tracker = Tracker({"user_id": user_id, "goto": goto})
    result = await ActionAskOrderId().run(tracker)
    return button_order_ids(result.responses)


def langgraph_order_ids(user_id: str, goto: str | None) -> list[str]:
    graph = build_order_graph()
    config = {"configurable": {"thread_id": f"parity-order-{uuid.uuid4().hex[:8]}"}}
    result = graph.invoke({"user_id": user_id, "goto": goto}, config)
    interrupts = result.get("__interrupt__") or []
    if not interrupts:
        return []
    return [option["order_id"] for option in interrupts[0].value.get("options", [])]


async def yaml_order_detail(order_id: str) -> str:
    result = await ActionGetOrderDetail().run(Tracker({"order_id": order_id}))
    return result.responses[0]["text"] if result.responses else ""


def langgraph_order_detail(order_id: str) -> str:
    graph = build_order_graph()
    config = {"configurable": {"thread_id": f"parity-detail-{uuid.uuid4().hex[:8]}"}}
    graph.invoke({"user_id": "1002"}, config)
    result = graph.invoke(Command(resume=order_id), config)
    return result.get("response", "")


async def yaml_logistics(order_id: str) -> str:
    tracker = Tracker({"order_id": order_id})
    result = await ActionGetLogisticsInfo().run(tracker)
    return result.responses[0]["text"] if result.responses else ""


def langgraph_logistics(order_id: str) -> str:
    graph = build_order_logistics_graph()
    config = {"configurable": {"thread_id": f"parity-logistics-{uuid.uuid4().hex[:8]}"}}
    graph.invoke({"user_id": "1002"}, config)
    result = graph.invoke(Command(resume=order_id), config)
    return result.get("response", "")


async def rag_retrieval_names() -> tuple[list[str], list[str]]:
    """对比 YAML 适配器与 core GraphRAG 的入口节点检索结果。"""
    from ecs.core.rag.graph_rag import GraphRAG as CoreGraphRAG, RouteItem
    from ecs.yaml_app.adapters.graph_rag import GraphRAG as AdapterGraphRAG

    config = {
        "uri": os.getenv("NEO4J_URI", "bolt://127.0.0.1:7688"),
        "user": os.getenv("NEO4J_USER", "neo4j"),
        "password": os.getenv("NEO4J_PASSWORD", ""),
    }
    core = CoreGraphRAG()
    adapter = AdapterGraphRAG()
    core.connect(config)
    adapter.connect(config)
    route = [RouteItem(label="SKU", entity="手机")]
    core_result = await core.node_retrieval(route, 5)
    adapter_result = await adapter.node_retrieval(route, 5)
    core_names = [item["sku_name"] for item in core_result.get("SKU", [])]
    adapter_names = [item["sku_name"] for item in adapter_result.get("SKU", [])]
    core.close()
    adapter.close()
    return core_names, adapter_names


def report(name: str, passed: bool, detail: str = "") -> bool:
    print(f"[{'PASS' if passed else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))
    return passed


async def main() -> int:
    results = []

    # 1. 订单列表
    yaml_ids = await yaml_order_ids("1002", "action_ask_order_id_before_shipped")
    graph_ids = langgraph_order_ids("1002", "action_ask_order_id_before_shipped")
    results.append(
        report(
            "订单列表",
            yaml_ids == graph_ids,
            f"YAML {len(yaml_ids)} 条 / LangGraph {len(graph_ids)} 条",
        )
    )

    # 2. 无订单分支
    yaml_empty = await yaml_order_ids("9999", "action_ask_order_id_before_shipped")
    graph_empty = langgraph_order_ids("9999", "action_ask_order_id_before_shipped")
    results.append(report("无订单分支", not yaml_empty and not graph_empty))

    # 3. 订单详情
    if yaml_ids:
        order_id = yaml_ids[0]
        yaml_text = await yaml_order_detail(order_id)
        graph_text = langgraph_order_detail(order_id)
        results.append(
            report(
                "订单详情",
                normalize(yaml_text) == normalize(graph_text),
                f"order_id={order_id}",
            )
        )
        if normalize(yaml_text) != normalize(graph_text):
            print("  YAML:", yaml_text[:200].replace("\n", " | "))
            print("  LangGraph:", graph_text[:200].replace("\n", " | "))

    # 4. 物流
    shipped = order_service.list_orders("1002", "action_ask_order_id_shipped")
    if shipped:
        order_id = shipped[0].order_id
        yaml_text = await yaml_logistics(order_id)
        graph_text = langgraph_logistics(order_id)
        core_info = logistics_service.get_order_logistics(order_id)
        passed = (
            normalize(yaml_text) == normalize(graph_text)
            and core_info is not None
            and core_info.logistics_id in yaml_text
            and core_info.logistics_id in graph_text
        )
        results.append(report("物流查询", passed, f"order_id={order_id}"))

    # 5. 售后资格
    delivered = postsale_service.list_orders_after_delivered("1002")
    if delivered:
        order_id = delivered[0].order_id
        core_eligibility = postsale_service.check_eligible(order_id)
        yaml_result = await ActionCheckPostsaleEligible().run(Tracker({"order_id": order_id}))
        yaml_text = yaml_result.responses[0]["text"] if yaml_result.responses else ""
        graph_result = check_eligibility({"order_id": order_id})
        graph_text = graph_result.get("response", "")
        same_flag = core_eligibility.eligible == graph_result.get("eligible")
        same_message = core_eligibility.eligible and (
            "符合售后条件" in yaml_text and "符合售后条件" in graph_text
        )
        results.append(
            report(
                "售后资格",
                same_flag and (same_message or not core_eligibility.eligible),
                f"order_id={order_id}, eligible={core_eligibility.eligible}",
            )
        )

    # 6. RAG 适配器 vs core
    core_names, adapter_names = await rag_retrieval_names()
    results.append(
        report(
            "RAG 检索适配器",
            core_names == adapter_names and bool(core_names),
            f"core {len(core_names)} 条 / adapter {len(adapter_names)} 条",
        )
    )

    print(f"\n结果: {sum(1 for r in results if r)}/{len(results)} 通过")
    return 0 if all(results) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
