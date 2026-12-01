# -*- coding: utf-8 -*-
"""知识问答节点：复用 ecs/core 的 GraphRAG。"""

from __future__ import annotations

import asyncio
import os
from typing import Optional

from dotenv import load_dotenv

from ecs.langgraph_app.llm import PROJECT_ROOT, create_chat_with_fallbacks
from ecs.langgraph_app.state import SupervisorState

load_dotenv(PROJECT_ROOT / ".env")

_graphrag = None


def get_graphrag():
    """懒加载 GraphRAG，避免每次问答都重新加载嵌入模型。"""
    global _graphrag
    if _graphrag is None:
        from ecs.core.rag.graph_rag import GraphRAG

        graphrag = GraphRAG()
        graphrag.connect(
            {
                "uri": os.getenv("NEO4J_URI", "bolt://127.0.0.1:7688"),
                "user": os.getenv("NEO4J_USER", "neo4j"),
                "password": os.getenv("NEO4J_PASSWORD", ""),
            }
        )
        _graphrag = graphrag
    return _graphrag


def rag_retrieve(state: SupervisorState) -> dict:
    """调用 GraphRAG 检索商品知识。"""
    query = (state.get("query") or "").strip()
    user_id = state.get("user_id") or "1002"

    if not query:
        return {"rag_context": [], "response": "请描述您想咨询的商品问题。"}

    try:
        results = asyncio.run(
            get_graphrag().search(
                query,
                top_k=5,
                tracker_state={
                    "slots": {"user_id": user_id},
                    "events": [{"event": "user", "text": query}],
                },
            )
        )
    except Exception as exc:
        return {
            "rag_context": [],
            "response": f"知识检索失败：{exc}",
        }

    return {"rag_context": [result.text for result in results]}


def rag_answer(state: SupervisorState) -> dict:
    """基于检索结果生成回答；失败时直接回退到检索文本。"""
    context: Optional[list[str]] = state.get("rag_context") or []
    if not context:
        return {"response": "暂时没有找到相关商品信息。"}

    prompt = (
        "你是电商客服助手。请只根据下面的知识库片段回答用户问题，不要编造。\n\n"
        f"用户问题：{state.get('query', '')}\n\n"
        "知识库：\n" + "\n".join(f"- {item}" for item in context)
    )

    try:
        answer = create_chat_with_fallbacks(temperature=0.2).invoke(prompt)
        text = (answer.content or "").strip()
    except Exception:
        text = ""

    if not text:
        text = "我找到以下相关信息：\n" + "\n".join(f"- {item}" for item in context[:5])
    return {"response": text}


def chitchat(state: SupervisorState) -> dict:
    return {
        "response": "您好，我是电商客服助手，可以帮您查询订单、物流、售后或商品知识。"
    }
