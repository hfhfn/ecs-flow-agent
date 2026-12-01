# -*- coding: utf-8 -*-
"""flowagent 适配器：把 ecs.core.rag.GraphRAG 的结果转换成 flowagent 的 SearchResult。"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from flowagent.retrieval.base_retriever import InformationRetrieval, SearchResult
from ecs.core.rag.graph_rag import GraphRAG as CoreGraphRAG
from ecs.core.rag.graph_rag import RouteItem, RouteOutput


class GraphRAG(CoreGraphRAG, InformationRetrieval):
    """同时满足 flowagent InformationRetrieval 接口和 ecs/core 实现。"""

    def __init__(self, embeddings=None) -> None:
        CoreGraphRAG.__init__(self, embeddings)

    async def search(
        self,
        query: str,
        top_k: int = 5,
        tracker_state: Optional[Dict[str, Any]] = None,
    ) -> List[SearchResult]:
        results = await CoreGraphRAG.search(
            self,
            query=query,
            top_k=top_k,
            tracker_state=tracker_state,
        )
        return [
            SearchResult(
                text=result.text,
                metadata=result.metadata,
                score=result.score,
            )
            for result in results
        ]


__all__ = ["GraphRAG", "RouteItem", "RouteOutput"]
