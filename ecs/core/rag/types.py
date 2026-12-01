# -*- coding: utf-8 -*-
"""检索结果类型（与 flowagent 解耦）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class SearchResult:
    text: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    score: float | None = None
