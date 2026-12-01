# -*- coding: utf-8 -*-
"""LangGraph 业务子图演示入口。

用法：
    python -m ecs.langgraph_app.app --flow order --user-id 1002
    python -m ecs.langgraph_app.app --flow logistics --user-id 1002
    python -m ecs.langgraph_app.app --flow logistics_companies
    python -m ecs.langgraph_app.app --flow postsale --user-id 1002
"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from langgraph.types import Command

from ecs.langgraph_app.graphs.logistics import (
    build_logistics_companies_graph,
    build_order_logistics_graph,
)
from ecs.langgraph_app.graphs.order import build_order_graph
from ecs.langgraph_app.graphs.postsale import build_postsale_graph
from ecs.langgraph_app.graphs.supervisor import build_supervisor_graph

FLOW_BUILDERS = {
    "supervisor": build_supervisor_graph,
    "order": build_order_graph,
    "logistics": build_order_logistics_graph,
    "logistics_companies": build_logistics_companies_graph,
    "postsale": build_postsale_graph,
}


def _option_value(option: dict, kind: str) -> str:
    if kind == "select_order":
        return option.get("order_id") or option.get("value") or ""
    return option.get("value") or option.get("label") or ""


def _print_options(payload: dict) -> list[dict]:
    options = payload.get("options", [])
    kind = payload.get("kind", "")
    print(payload.get("message", "请选择"))
    for index, option in enumerate(options, 1):
        if kind == "select_order":
            lines = "，".join(option.get("lines", []))
            print(f"{index}. [{option.get('status', '')}] {option.get('order_id', '')}  {lines}")
        else:
            print(f"{index}. {option.get('label', _option_value(option, kind))}")
    return options


def _answer_interrupt(payload: dict, presets: dict) -> str:
    kind = payload.get("kind", "")

    if kind == "input":
        preset = presets.pop("input", None)
        if preset:
            return preset
        return input(f"{payload.get('message', '请输入')}：").strip()

    options = _print_options(payload)

    if kind == "select_order":
        preset = presets.pop("order_id", None)
        prompt = "请输入订单 ID（或序号）"
    elif kind == "select_postsale_type":
        preset = presets.pop("postsale_type", None)
        prompt = "请选择售后类型（序号或名称）"
    elif kind == "select_postsale_reason":
        preset = presets.pop("postsale_reason", None)
        prompt = "请选择售后原因（序号或内容）"
    else:
        preset = None
        prompt = "请输入选项"

    if preset:
        return preset

    choice = input(f"{prompt}：").strip()
    if choice.isdigit():
        index = int(choice) - 1
        if 0 <= index < len(options):
            return _option_value(options[index], kind)
    return choice


def main() -> None:
    parser = argparse.ArgumentParser(description="LangGraph 业务子图演示")
    parser.add_argument(
        "--flow",
        choices=list(FLOW_BUILDERS),
        default="supervisor",
        help="要运行的子图",
    )
    parser.add_argument("--query", default=None, help="supervisor 的用户输入")
    parser.add_argument("--user-id", default="1001")
    parser.add_argument("--goto", default=None, help="订单筛选条件（仅 order）")
    parser.add_argument("--order-id", default=None, help="非交互模式直接指定订单")
    parser.add_argument(
        "--postsale-type",
        choices=["退款", "退货", "换货"],
        default=None,
        help="非交互模式直接指定售后类型",
    )
    parser.add_argument("--postsale-reason", default=None, help="非交互模式直接指定售后原因")
    parser.add_argument(
        "--thread-id",
        default=None,
        help="会话 ID；默认每次运行生成新的，避免复用旧中断状态",
    )
    args = parser.parse_args()

    graph = FLOW_BUILDERS[args.flow]()
    thread_id = args.thread_id or f"{args.flow}-{args.user_id}-{uuid.uuid4().hex[:8]}"
    config = {
        "configurable": {
            "thread_id": thread_id,
        }
    }

    initial: dict = {}
    if args.flow == "supervisor":
        query = args.query or input("请输入问题：").strip()
        initial = {"user_id": args.user_id, "query": query}
    elif args.flow in ("order", "logistics", "postsale"):
        initial["user_id"] = args.user_id
    if args.flow == "order" and args.goto:
        initial["goto"] = args.goto

    presets = {
        "order_id": args.order_id,
        "postsale_type": args.postsale_type,
        "postsale_reason": args.postsale_reason,
    }
    presets = {key: value for key, value in presets.items() if value}

    result = graph.invoke(initial, config)
    while result.get("__interrupt__"):
        payload = result["__interrupt__"][0].value
        answer = _answer_interrupt(payload, presets)
        result = graph.invoke(Command(resume=answer), config)

    print(result.get("response", ""))


if __name__ == "__main__":
    main()
