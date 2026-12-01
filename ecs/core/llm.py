# -*- coding: utf-8 -*-
"""统一的 OpenAI 兼容模型工厂与自动 fallback 链。

默认优先级：
- LLM_PROVIDER=agnes: agnes-3.0-flash → agnes-2.5-flash → Qwen/Qwen3-8B
- LLM_PROVIDER=agnes_fallback: agnes-2.5-flash → Qwen/Qwen3-8B
- LLM_PROVIDER=siliconflow: Qwen/Qwen3-8B
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from langchain_openai import ChatOpenAI

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


def _configs() -> list[dict[str, Any]]:
    provider = os.getenv("LLM_PROVIDER", "agnes").strip().lower()

    agnes = {
        "type": "openai",
        "model": os.getenv("AGNES_MODEL", "agnes-3.0-flash"),
        "api_key": os.getenv("AGNES_API_KEY"),
        "base_url": os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1"),
        "timeout": 120,
    }
    agnes_fallback = {
        "type": "openai",
        "model": os.getenv("AGNES_FALLBACK_MODEL", "agnes-2.5-flash"),
        "api_key": os.getenv("AGNES_API_KEY"),
        "base_url": os.getenv("AGNES_BASE_URL", "https://apihub.agnes-ai.com/v1"),
        "timeout": 120,
    }
    siliconflow = {
        "type": "openai",
        "model": os.getenv("SILICONFLOW_MODEL", "Qwen/Qwen3-8B"),
        "api_key": os.getenv("SILICONFLOW_API_KEY"),
        "base_url": os.getenv("SILICONFLOW_BASE_URL", "https://api.siliconflow.cn/v1"),
        "timeout": 180,
    }

    if provider == "siliconflow":
        return [siliconflow]
    if provider == "agnes_fallback":
        return [agnes_fallback, siliconflow]
    return [agnes, agnes_fallback, siliconflow]


def build_chat_models(temperature: float = 0) -> list[ChatOpenAI]:
    """按优先级构建模型链（不含 fallback 包装）。"""
    models: list[ChatOpenAI] = []
    for config in _configs():
        models.append(
            ChatOpenAI(
                model=config["model"],
                api_key=config["api_key"],
                base_url=config["base_url"],
                temperature=temperature,
                timeout=config["timeout"],
                max_retries=1,
            )
        )
    return models


def create_chat_model(temperature: float = 0) -> ChatOpenAI:
    """返回主模型（保留旧接口）。"""
    return build_chat_models(temperature)[0]


def create_chat_with_fallbacks(temperature: float = 0):
    """返回带自动降级的普通聊天链。"""
    models = build_chat_models(temperature)
    if len(models) == 1:
        return models[0]
    return models[0].with_fallbacks(models[1:])


def create_structured_with_fallbacks(schema, temperature: float = 0):
    """返回带自动降级的结构化输出链。"""
    models = build_chat_models(temperature)
    primary = models[0].with_structured_output(schema)
    if len(models) == 1:
        return primary
    return primary.with_fallbacks(
        [model.with_structured_output(schema) for model in models[1:]]
    )
