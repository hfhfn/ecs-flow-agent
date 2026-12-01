# -*- coding: utf-8 -*-
"""电商客服业务核心。

这里放与 flowagent 引擎无关的业务资产：

- db: MySQL 连接与会话
- orm: SQLAlchemy ORM 模型
- services: 订单、物流、售后的纯业务函数
- rag: GraphRAG 知识图谱检索
- llm: OpenAI 兼容模型工厂与自动 fallback 链
"""

__all__ = ["db", "orm", "services", "rag", "llm"]
