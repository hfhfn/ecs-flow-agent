# -*- coding: utf-8 -*-
"""电商客服 Web App。

启动：
    python -m ecs.web_app.server

前端静态页在 frontend/，同一服务下提供 /api/chat。
"""

from __future__ import annotations

import logging
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Optional

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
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


class ChatResponse(BaseModel):
    sender: str
    messages: list[dict[str, Any]]


_agent = None


def get_agent():
    """懒加载 YAML Agent（GraphRAG 嵌入模型较重，启动时预热）。"""
    global _agent
    if _agent is None:
        from flowagent.agent.agent import Agent

        logger.info("Loading agent from ecs/yaml_app ...")
        _agent = Agent.load(str(PROJECT_ROOT / "ecs" / "yaml_app"))
        logger.info("Agent loaded")
    return _agent


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        get_agent()
    except Exception:
        logger.exception("Agent failed to load; /api/chat will return 503")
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
        "runtime": "yaml",
        "agent_ready": _agent is not None,
    }


@app.post("/api/chat", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    try:
        agent = get_agent()
    except Exception as exc:
        logger.exception("Agent not ready")
        raise HTTPException(status_code=503, detail=f"Agent 未就绪: {exc}") from exc

    sender = request.sender.strip()
    text = request.message.strip()
    if not text:
        raise HTTPException(status_code=400, detail="消息不能为空")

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
        return ChatResponse(sender=sender, messages=messages)
    except Exception as exc:
        logger.exception("Chat failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/reset/{sender}")
async def reset(sender: str) -> dict[str, str]:
    try:
        agent = get_agent()
        await agent.reset_tracker(sender)
        return {"status": "ok", "sender": sender}
    except Exception as exc:
        logger.exception("Reset failed")
        raise HTTPException(status_code=500, detail=str(exc)) from exc


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
else:
    logger.warning("frontend directory not found: %s", FRONTEND_DIR)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8080, log_level="info")
