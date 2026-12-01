# -*- coding: utf-8 -*-
"""电商客服 Web App。

启动：
    python -m ecs.web_app.server

前端静态页在 frontend/，同一服务下提供 /api/chat。
支持 YAML Flow 与 LangGraph 两种运行时切换。
"""

from __future__ import annotations

import asyncio
import logging
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from langgraph.types import Command
from pydantic import BaseModel, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_DIR = PROJECT_ROOT / "frontend"
sys.path.insert(0, str(PROJECT_ROOT))

logger = logging.getLogger("ecs.web")
logging.basicConfig(
    level=logging.INFO,
    format="[%(levelname)s] %(name)s: %(message)s",
)


class ChatRequest(BaseModel):
    sender: str = Field(default="web-user", min_length=1, max_length=120)
    message: str = Field(min_length=1, max_length=4000)
    user_id: Optional[str] = Field(default=None, max_length=64)
    runtime: Literal["yaml", "langgraph"] = "yaml"


class ChatResponse(BaseModel):
    sender: str
    runtime: str
    messages: list[dict[str, Any]]


_agent = None
_lg_graph = None
_lg_sessions: dict[str, dict[str, Any]] = {}


def get_agent():
    """懒加载 YAML Agent（GraphRAG 嵌入模型较重，启动时预热）。"""
    global _agent
    if _agent is None:
        from flowagent.agent.agent import Agent

        logger.info("Loading YAML agent from ecs/yaml_app ...")
        _agent = Agent.load(str(PROJECT_ROOT / "ecs" / "yaml_app"))
        logger.info("YAML agent loaded")
    return _agent


def get_langgraph_graph():
    """构建 LangGraph supervisor（按需加载 GraphRAG）。"""
    global _lg_graph
    if _lg_graph is None:
        from ecs.langgraph_app.graphs.supervisor import build_supervisor_graph

        logger.info("Building LangGraph supervisor ...")
        _lg_graph = build_supervisor_graph()
        logger.info("LangGraph supervisor ready")
    return _lg_graph


@asynccontextmanager
async def lifespan(app: FastAPI):
    for name, loader in (("YAML", get_agent), ("LangGraph", get_langgraph_graph)):
        try:
            loader()
        except Exception:
            logger.exception("%s runtime failed to load", name)
    yield


app = FastAPI(title="ECS Flow Agent Web", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "runtime": "multi",
        "runtimes": ["yaml", "langgraph"],
        "agent_ready": _agent is not None,
        "langgraph_ready": _lg_graph is not None,
    }


def _resolve_resume(payload: dict[str, Any], message: str) -> str:
    """把前端文本/按钮值映射成 LangGraph interrupt 的 resume 值。"""
    text = message.strip()
    options = payload.get("options") or []
    if text.isdigit() and options:
        index = int(text) - 1
        if 0 <= index < len(options):
            option = options[index]
            return str(
                option.get("order_id")
                or option.get("value")
                or option.get("label")
                or text
            )

    for option in options:
        candidates = {
            str(option[key])
            for key in ("order_id", "value", "label")
            if option.get(key) is not None
        }
        if text in candidates:
            return text
    return text


def _format_interrupt(payload: dict[str, Any]) -> dict[str, Any]:
    """把 LangGraph interrupt payload 转成前端可渲染的消息/按钮。"""
    kind = payload.get("kind", "")
    text = payload.get("message") or "请选择"
    options = payload.get("options") or []
    buttons: list[dict[str, str]] = []

    if kind == "select_order":
        for option in options:
            lines = "，".join(option.get("lines") or [])
            title = (
                f"[{option.get('status', '')}] "
                f"{option.get('order_id', '')}\n{lines}"
            ).strip()
            buttons.append(
                {
                    "title": title,
                    "payload": str(option.get("order_id", "")),
                }
            )
    elif kind in ("select_postsale_type", "select_postsale_reason"):
        for option in options:
            label = str(option.get("label") or option.get("value") or "")
            value = str(option.get("value") or option.get("label") or "")
            buttons.append({"title": label, "payload": value})

    return {"text": text, "buttons": buttons}


async def _langgraph_chat(
    sender: str,
    message: str,
    user_id: Optional[str],
) -> list[dict[str, Any]]:
    graph = get_langgraph_graph()
    session = _lg_sessions.setdefault(
        sender,
        {
            "thread_id": f"web-{sender}-{uuid.uuid4().hex[:10]}",
            "pending": None,
            "user_id": user_id or "1001",
        },
    )
    if user_id:
        session["user_id"] = user_id

    config = {"configurable": {"thread_id": session["thread_id"]}}

    if session["pending"]:
        resume_value = _resolve_resume(session["pending"], message)
        result = await asyncio.to_thread(graph.invoke, Command(resume=resume_value), config)
    else:
        result = await asyncio.to_thread(
            graph.invoke,
            {"user_id": session["user_id"], "query": message},
            config,
        )

    interrupts = result.get("__interrupt__") or []
    if interrupts:
        payload = interrupts[0].value
        session["pending"] = payload
        return [_format_interrupt(payload)]

    session["pending"] = None
    # 一轮结束后换新 thread，下一句独立问题不会复用已完成状态。
    session["thread_id"] = f"web-{sender}-{uuid.uuid4().hex[:10]}"
    text = result.get("response") or "处理完成。"
    return [{"text": text}]


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    sender = request.sender.strip()
    text = request.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")

    if request.runtime == "langgraph":
        try:
            messages = await _langgraph_chat(sender, text, request.user_id)
        except Exception as exc:
            logger.exception("LangGraph chat failed")
            raise HTTPException(status_code=500, detail=str(exc)) from exc
        return ChatResponse(sender=sender, runtime="langgraph", messages=messages)

    try:
        agent = get_agent()
    except Exception as exc:
        logger.exception("YAML agent not ready")
        raise HTTPException(status_code=503, detail=f"Agent 未就绪: {exc}") from exc

    try:
        tracker = await agent.tracker_store.get_or_create_tracker(sender)
        if request.user_id:
            tracker.set_slot("user_id", str(request.user_id))
            await agent.tracker_store.save(tracker)

        response = await agent.handle_message(message=text, sender_id=sender)
        messages = [
            {
                "text": msg.get("text"),
                "buttons": msg.get("buttons"),
                "image": msg.get("image"),
                "custom": msg.get("custom"),
            }
            for msg in response.messages
        ]
        return ChatResponse(sender=sender, runtime="yaml", messages=messages)
    except Exception as exc:
        logger.exception("YAML chat failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/reset/{sender}")
async def reset(sender: str) -> dict[str, str]:
    _lg_sessions.pop(sender, None)
    if _agent is not None:
        try:
            await _agent.reset_tracker(sender)
        except Exception:
            logger.exception("YAML reset failed")
    return {"status": "ok", "sender": sender}


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    logger.warning("frontend directory not found: %s", FRONTEND_DIR)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8090, log_level="info")
