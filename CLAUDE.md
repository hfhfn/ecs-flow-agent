# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目概览

ECS Flow Agent 是一个电商客服对话系统。仓库分成两层：

- `flowagent/`：通用对话引擎（Rasa 风格），发布包名为 `ecs-flow-agent`，**不包含任何电商业务**。它只依赖 YAML 应用提供的 domain / flows / endpoints。
- `ecs/`：电商业务实现。`ecs/core` 是两种运行时的共同业务核心，`ecs/yaml_app` 是基于 flowagent 的 YAML 应用，`ecs/langgraph_app` 是原生 LangGraph 实现。

同一套业务能力有两套运行时，**修改业务逻辑时通常要同时检查两边**：

- `ecs/yaml_app` 依赖 `flowagent`（Agent、命令生成器、Flow 解释器、Action 基类）。
- `ecs/langgraph_app` **不 import flowagent**，只依赖 `langgraph` 与 `ecs/core`；只有 `ecs/web_app/server.py`（同时托管两套）和 `ecs/tests/compare_versions.py`（行为对比）同时接触两边。

```
frontend/ ──> ecs/web_app/server.py ──┬─> YAML Flow: flowagent Agent
                                      └─> LangGraph: supervisor graph

两条运行时 ──> ecs/core/services/* ──> MySQL (SQLAlchemy)
                                  └─> ecs/core/rag/GraphRAG ──> Neo4j
```

架构细节见 `docs/flowagent-architecture.html`，与 Claude Commerce Agents 的对比见 `docs/commerce-agents-comparison.html`。

## 常用命令

```powershell
# 安装
Copy-Item .env.template .env      # 填入 Agnes/SiliconFlow、MySQL、Neo4j 凭据
pip install -r requirements.txt
pip install -e .                  # 注册 flowagent CLI

# 初始化结构化数据（MySQL）
docker exec -i mysql8 mysql --default-character-set=utf8mb4 -uroot -p < data/sql/ecs.sql
python ecs/scripts/seed_data.py   # 注意：默认会先清空订单/售后等业务表再造数

# 初始化知识图谱（Neo4j dump + 向量/全文索引）
# dump 导入见 data/neo4j/README.md
python ecs/scripts/build_indexes.py

# 主入口：前端 + 同源 API（YAML / LangGraph 可切换），默认 8090
python -m ecs.web_app.server
# 打开 http://127.0.0.1:8090

# LangGraph 命令行（默认 flow=supervisor）
python -m ecs.langgraph_app.app --query "有哪些手机商品" --user-id 1002
python -m ecs.langgraph_app.app --flow postsale --user-id 1002

# flowagent 自带的调试 API（见下方注意事项）
flowagent run --model ecs/yaml_app

# 两套运行时的只读行为对比（需要 MySQL + Neo4j 都在线）
python ecs/tests/compare_versions.py
```

没有 pytest 单测套件；`ecs/tests/compare_versions.py` 是唯一的自动化校验，它直接连真实数据库，只读不写。

## YAML 运行时（flowagent）

### 一次消息的处理链路

`flowagent/agent/graph/builder.py` 定义了一个 LangGraph 消息图：

```
START -> understand -> policy -> (action -> guard -> policy ...) -> response -> END
```

- **understand**：`LLMCommandGenerator` 用 `flowagent/dialogue_understanding/generator/templates/command_prompt.jinja2` 把用户消息转成命令（`start flow` / `set slot` / `cancel flow` / `knowledge_answer` / `chitchat` 等），再由 `CommandProcessor` 更新 `DialogueStateTracker` 和对话栈。
- **policy**：`PolicyEnsemble` 先跑 `FlowPolicy`（有活动 flow 时按 YAML 步骤推进），没有命中再由 `EnterpriseSearchPolicy` 走检索兜底。
- **action/guard 循环**：执行动作、收集槽位，最多 `max_actions=10` 轮，`slot_to_collect` 存在时暂停等待用户输入。
- **response**：把累积响应返回给 channel。

`flowagent/agent/agent.py` 的 `Agent.load()` 负责装配：合并 `domain/` 目录、加载 `flows/` 目录、扫描 `actions/*.py` 中所有 `Action` 子类并自动注册（同时把 action 名加入 domain）、读取 `config.yml` 里的 LLM / retriever 配置。消息图是全局单例，修改 actions 后需要重启进程。

### `ecs/yaml_app` 的约定

- `config.yml` 的 `pipeline.llm` 和 `policies[].llm` 引用 `endpoints.yml` 中的模型名；`policies[].vector_store: adapters.graph_rag.GraphRAG` 指定检索器类。
- `endpoints.yml` 定义模型降级链（default → agnes_fallback → siliconflow）、Neo4j 与 MySQL 连接、tracker 存储。
- `domain/*.yml` 会被合并，定义 slots / responses / actions；`flows/*.yml` 每个文件是一个 flow 映射。
- 自定义 Action 放在 `ecs/yaml_app/actions/`，继承 `flowagent.agent.actions.Action`，实现 `name` 属性和 `async run(tracker, domain, **kwargs) -> ActionResult`。业务查询/写库一律调用 `ecs.core.services`，action 只负责把结果转成话术和按钮。

### Flow DSL 要点

- 步骤类型：`action`、`collect`、`set_slots`、`if/then/else`、`link`、`call`。
- `collect: <slot>` 未显式指定 `action` 时，先找 `utter_ask_<slot>`，找不到再回退 `action_ask_<slot>`。如果 action 本身会返回询问按钮，**显式写 `action:`**，否则会和后续默认询问重复提示（`flows/postsale.yml` 的注释就是这个坑）。
- `ask_before_filling: true`：进入步骤时清空槽位并重新询问，适合需要每次确认的字段。
- `next` 可写成字符串或 `if/then/else` 列表；`END`/`end` 结束 flow。flow 结束后默认重置 collect 槽位，`persisted_slots` 或 `reset_after_flow_ends: false` 可保留。
- 订单筛选使用约定：`set_slots: - goto: action_ask_order_id_before_shipped` 把 **action 名**写进 `goto` 槽，`actions/order.py` 再按 `goto` 调 `orders.list_orders()`。新增筛选条件时同时改 flow 和 action 的分发逻辑。
- 前端按钮的 payload 统一用 `/SetSlots(slot=value)`。`understand_node` 检测到该前缀会直接解析为 `SetSlotCommand`，**绕过 LLM**；按钮 `order_id=false` 常用来表示“用户无可用订单/取消”。
- flow 的 `id` 和 `description` 会进入命令生成 prompt，LLM 靠它们做路由；改描述会直接影响意图命中率。
- collect 期间：如果用户回答了当前槽位，`CommandProcessor` 会忽略切换 flow 的命令；如果用户明显转向别的业务请求，则允许启动新 flow。对应 prompt 规则在 `command_prompt.jinja2`，过滤逻辑在 `command_processor.py`，两者需要一起改。

## LangGraph 运行时

- `ecs/langgraph_app/graphs/supervisor.py`：`classify` 节点用结构化输出做意图分类（失败回退到 `_keyword_intent`），再路由到 order / logistics / postsale / knowledge / chitchat。
- 各业务子图（`graphs/order.py`、`logistics.py`、`postsale.py`）的节点直接调用 `ecs.core.services`，用户交互通过 `langgraph.types.interrupt(payload)` 暂停，调用方用 `Command(resume=value)` 继续。
- interrupt payload 约定：`{kind, message, options}`，`kind` 目前有 `select_order`、`select_postsale_type`、`select_postsale_reason`、`input`。**新增 `kind` 时必须同步修改** `ecs/web_app/server.py` 的 `_format_interrupt()`（转前端按钮）和 `_resolve_resume()`（把按钮值/序号转回 resume 值）。
- 子图和 supervisor 都用 `MemorySaver()`，线程 ID 决定会话状态。
- `ecs/langgraph_app/llm.py` 只是 `ecs.core.llm` 的兼容入口。

## 共享业务核心

- `ecs/core/db.py`：`SessionLocal` / `engine`，环境变量优先读 `ECS_MYSQL_*`，其次 `MYSQL_*`。
- `ecs/core/orm.py`：由 `ecs/scripts/export_models.py` 调用 `sqlacodegen` 从真实 MySQL 生成，通常不要手改；表结构变更后重新生成。
- `ecs/core/services/{orders,logistics,postsale}.py`：同步 SQLAlchemy 查询/写入，返回 `ecs/core/services/types.py` 里的普通 dataclass。**不要在这里拼话术或按钮**，格式化是两套运行时各自的职责。
- `ecs/core/llm.py`：统一的 OpenAI 兼容模型工厂和 fallback 链，`LLM_PROVIDER=agnes|agnes_fallback|siliconflow`。YAML 引擎走 `endpoints.yml` 的独立配置，改模型时两处都要看。
- `ecs/core/rag/graph_rag.py`：GraphRAG。流程是 LLM 路由入口节点标签（Category1/2/3、Trademark、SPU、SKU、Attr、User）→ Neo4j 向量 + 全文混合检索候选节点 → LLM 生成 Cypher → 校验/纠错 → 执行。`ecs/yaml_app/adapters/graph_rag.py` 只是把它适配成 flowagent 的 `InformationRetrieval` 接口。

## 数据与检索

- MySQL 表结构在 `data/sql/ecs.sql`，ORM 实体覆盖订单、订单明细、收货信息、物流、售后、商品/SKU、地区等。
- Neo4j dump 在 `data/neo4j/`；`ecs/scripts/build_indexes.py` 会删除并重建向量索引（`bge-base-zh-v1.5`，768 维）和全文索引（jieba 分词）。GraphRAG 的 `Neo4jGraph(enhanced_schema=True)` 依赖 APOC 插件。
- `models/` 是本地嵌入模型，已在 `.gitignore` 中忽略；`data/` 会随仓库提交。

## Web 入口与前端

- `ecs/web_app/server.py` 同时提供 `/api/chat`、`/api/reset/{sender}`、`/api/health` 和 `frontend/` 静态页，默认 `127.0.0.1:8090`。启动时懒加载两套运行时。
- `/api/chat` 的 `runtime` 字段选择 `yaml` 或 `langgraph`；LangGraph 会话按 `sender` 保存在 `_lg_sessions`，一轮完成后换新 `thread_id`，有 interrupt 时保留 `pending` 等待 resume。
- 前端是原生 HTML/CSS/JS（无构建步骤），会话、API 地址、用户 ID、运行时选择存在 `localStorage`；默认用户 `1001`，测试用户范围 1001–1010。会话按用户隔离并支持多会话：`ecsflow.users.v2` 保存用户的会话列表与 `activeSessionId`（每个 session 记录 `title`、`runtime`），`ecsflow.messages.v2.<sessionId>` 保存每个会话的消息；切换用户/会话时必须同时切换 `sender`（session ID），并从 session 元数据恢复 `runtime`。

## 配置与注意事项

- `.env` 含真实 Key，已被忽略；`models/` 也被忽略，`data/` 故意保留在版本库。
- `.env.template` 的 Neo4j 默认端口是 `7688`，而 `endpoints.yml` 默认 `7687`，两边不一致时以 `.env` 为准。
- `python ecs/scripts/seed_data.py` 会先 `clear_tables()` 清空业务数据再生成新数据，属于破坏性操作。
- `flowagent run --model ecs/yaml_app` 的 CLI 只有目录中存在 `domain.yml` 时才按项目目录加载；本仓库用的是 `domain/` 目录，所以这个命令可能回退到当前目录。可靠的本地启动方式是 `python -m ecs.web_app.server`。
- Windows/conda 下出现 `libiomp5md.dll` 重复加载错误时，先设置 `KMP_DUPLICATE_LIB_OK=TRUE`。
- `ecs/tests/compare_versions.py` 需要真实 MySQL + Neo4j，比较 YAML action、LangGraph 图、core service 与 RAG 适配器的输出；任何一边连不上会直接失败。
