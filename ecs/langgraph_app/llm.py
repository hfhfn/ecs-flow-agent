# -*- coding: utf-8 -*-
"""兼容入口：模型工厂统一放在 ecs.core.llm。"""

from ecs.core.llm import (
    PROJECT_ROOT,
    build_chat_models,
    create_chat_model,
    create_chat_with_fallbacks,
    create_structured_with_fallbacks,
)

__all__ = [
    "PROJECT_ROOT",
    "build_chat_models",
    "create_chat_model",
    "create_chat_with_fallbacks",
    "create_structured_with_fallbacks",
]
