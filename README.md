# ECS Flow Agent

电商客服对话系统：`flowagent` 是通用对话引擎，`ecs/` 是电商业务实现。同一套业务能力有两套运行时：

- **YAML Flow**：`ecs/yaml_app`，依赖 `flowagent` 引擎，业务流程写在 YAML 里。
- **LangGraph**：`ecs/langgraph_app`，原生 LangGraph `StateGraph`，**不依赖 flowagent**。

两者共享 `ecs/core`（MySQL 服务、ORM、模型工厂、GraphRAG）以及 MySQL / Neo4j 数据。

架构说明：[FlowAgent 双引擎架构](docs/flowagent-architecture.html) · [与 Claude Commerce Agents 的对比](docs/commerce-agents-comparison.html)

## 两套运行时的关系

```text
frontend/
   │
   ▼
ecs/web_app/server.py          # 同源 API + 静态页，可切换运行时
   ├── runtime=yaml ──────> ecs/yaml_app ──> flowagent 引擎
   └── runtime=langgraph ─> ecs/langgraph_app
                                 │
        ecs/yaml_app ────────────┼──> ecs/core ──> MySQL
                                 │                 Neo4j
        ecs/langgraph_app ───────┘
```

- **YAML 版**：`Agent` 加载 `domain/`、`flows/`、`actions/`。用户消息先由 `LLMCommandGenerator` 转成 `start flow` / `set slot` 等命令，再由 `FlowPolicy` 按 YAML 步骤执行，Action 调用 `ecs/core/services`。
- **LangGraph 版**：`supervisor` 先做意图分类，进入订单 / 物流 / 售后 / 知识问答子图；节点直接调用 `ecs/core/services` 和 `ecs/core/rag`，用 `interrupt()` / `Command(resume=...)` 与用户交互。
- 两者都使用 `langgraph` 库；区别是 YAML 版的消息图由 flowagent 固定，业务流程是 YAML 数据；LangGraph 版直接手写 supervisor 与业务子图。
- **共享**：业务查询与写入、数据库模型、模型 fallback 链、GraphRAG、`.env`、MySQL / Neo4j 数据。
- **各自独有**：YAML 版独有 flowagent 的 Agent、命令生成器、Flow 解释器、对话栈与 YAML DSL；LangGraph 版独有 `StateGraph`、supervisor、子图与 interrupt 状态机。
- `ecs/langgraph_app` 的代码中没有 `import flowagent`。可以脱离 flowagent 的运行时逻辑单独执行；同一个仓库安装依赖时仍会安装 `flowagent` 包，但 LangGraph 路径不会使用它。
- `ecs/web_app/server.py` 是唯一同时加载两套运行时的业务入口；`ecs/tests/compare_versions.py` 同时 import 两边，只用于行为对比。

## 目录结构

```text
flowagent/                  # 通用对话引擎（Rasa 风格 + LangGraph 消息图）
  agent/                    # Agent、Action 基类、understand→policy→action→guard→response
  dialogue_understanding/   # 命令生成、命令处理、Flow 解释器、对话栈
  policies/                 # FlowPolicy、EnterpriseSearchPolicy、PolicyEnsemble
  core/                     # Tracker、Domain、Slot、TrackerStore
  retrieval/                # InformationRetrieval 抽象与检索器
  api/ + channels/          # REST / Socket.IO / Console / Inspect UI
  cli/                      # init / run / train / shell / inspect / export

ecs/
  core/                     # 两个运行时共享的业务核心
    db.py                   # MySQL SessionLocal / engine
    orm.py                  # SQLAlchemy 实体（由数据库生成）
    services/               # 订单、物流、售后纯业务服务
    rag/                    # GraphRAG 与检索结果类型
    llm.py                  # OpenAI 兼容模型工厂与 fallback 链
  yaml_app/                 # YAML 运行时
    config.yml              # pipeline / policies
    endpoints.yml           # 模型、Neo4j、MySQL、tracker 配置
    domain/                 # slots / responses / actions 声明
    flows/                  # 订单、物流、售后流程
    actions/                # flowagent Action 适配器
    adapters/               # GraphRAG 的 flowagent 适配器
  langgraph_app/            # 独立 LangGraph 运行时
    app.py                  # 命令行入口
    state.py                # 各子图状态
    graphs/                 # supervisor、订单、物流、售后子图
    nodes/                  # 业务节点与 interrupt 交互
  web_app/server.py         # FastAPI 同源 API + 静态页
  scripts/                  # 造数、建索引、导出 ORM
  tests/compare_versions.py # YAML vs LangGraph 行为对比

frontend/                   # 原生 HTML/CSS/JS 聊天界面（无构建步骤）
models/                     # 本地嵌入模型，不提交 git
data/                       # MySQL 初始化 SQL、Neo4j dump
docs/                       # 架构与对比文档
```

## 环境要求

- Python >= 3.10
- MySQL 8（数据库默认名 `ecs`，字符集 `utf8mb4`）
- Neo4j 5，且安装 **APOC** 插件（GraphRAG 使用 `Neo4jGraph(enhanced_schema=True)`）
- 本地嵌入模型 `models/bge-base-zh-v1.5`（768 维，`models/` 不随仓库提交）
- Docker 可选，用于快速启动 MySQL / Neo4j

## 快速开始

### 1. 配置环境变量

```powershell
Copy-Item .env.template .env
```

`.env` 主要变量：

| 变量 | 说明 |
| --- | --- |
| `LLM_PROVIDER` | `agnes` / `agnes_fallback` / `siliconflow`，控制 `ecs/core/llm.py` 的模型链 |
| `AGNES_API_KEY` / `AGNES_BASE_URL` | Agnes AI（默认模型提供方） |
| `AGNES_MODEL` / `AGNES_FALLBACK_MODEL` | 默认 `agnes-3.0-flash` → `agnes-2.5-flash` |
| `SILICONFLOW_API_KEY` / `SILICONFLOW_BASE_URL` / `SILICONFLOW_MODEL` | SiliconFlow 兜底，默认 `Qwen/Qwen3-8B` |
| `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE` | MySQL 连接 |
| `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` | Neo4j 连接 |
| `EMBEDDING_MODEL` | 本地嵌入模型路径，默认 `models/bge-base-zh-v1.5` |

> `.env.template` 中 Neo4j 示例端口是 `7688`，`ecs/yaml_app/endpoints.yml` 的默认值是 `7687`。以 `.env` 为准，确保两处一致。

### 2. 安装依赖

```powershell
pip install -r requirements.txt
pip install -e .      # 以 editable 模式安装 flowagent，注册 flowagent CLI
```

### 3. 初始化 MySQL

```powershell
# 以容器名 mysql8 为例
docker exec -i mysql8 mysql --default-character-set=utf8mb4 -uroot -p < data/sql/ecs.sql

# 生成测试数据（注意：默认会先清空订单/售后等业务表）
python ecs/scripts/seed_data.py
```

`data/sql/ecs.sql` 包含订单、订单明细、物流、售后、收货信息、商品/SKU、地区、状态字典等表。`seed_data.py` 会先执行 `clear_tables()`，只适合开发环境。

### 4. 导入 Neo4j 并建索引

```powershell
# 加载 dump，--from-path 指向 neo4j.dump 所在目录
neo4j-admin database load --from-path=<dump目录> --overwrite-destination=true neo4j

# 启动 Neo4j 后，生成向量索引与全文索引
python ecs/scripts/build_indexes.py
```

`build_indexes.py` 会删除已有约束和索引、清除旧 embedding/fulltext，再为 Category1/2/3、Trademark、SPU、SKU、Attr 重建：

- 向量索引：`bge-base-zh-v1.5`，768 维，cosine；
- 全文索引：jieba 分词后的 `fulltext` 属性；
- GraphRAG 使用 `neo4j-graphrag` 的 `HybridRetriever` 同时查询两类索引。

dump 中可能混有非电商图谱数据，建索引前可按 `data/neo4j/README.md` 的建议先清理。

### 5. 启动 Web 服务

```powershell
python -m ecs.web_app.server
```

浏览器打开 <http://127.0.0.1:8090>。页面提供：

- YAML Flow / LangGraph 运行时切换（默认 YAML Flow）；
- 订单、物流、售后、商品知识快捷入口；
- 订单按钮卡片、用户切换（1001–1010）、按用户隔离的多会话历史（可切换/新建）、API 地址配置；
- 同源 `/api/chat`、`/api/reset/{sender}`、`/api/health`。

### 6. 其他运行方式

```powershell
# LangGraph supervisor（默认 flow=supervisor）
python -m ecs.langgraph_app.app --query "有哪些手机商品" --user-id 1002

# 直接跑某个 LangGraph 子图
python -m ecs.langgraph_app.app --flow postsale --user-id 1002
python -m ecs.langgraph_app.app --flow logistics --user-id 1002

# 两套运行时的只读行为对比（需要 MySQL + Neo4j 都在线）
python ecs/tests/compare_versions.py
```

## YAML 运行时

### 请求链路

```text
用户消息
  → LLMCommandGenerator（生成 start flow / set slot / knowledge_answer ...）
  → CommandProcessor（更新 Tracker 与对话栈）
  → PolicyEnsemble
      ├─ FlowPolicy（有活动 Flow 时按 YAML 步骤执行）
      └─ EnterpriseSearchPolicy（无 Flow 时走 GraphRAG）
  → Action.run()
  → 响应 / 按钮
```

消息图固定为 `understand → policy → (action → guard → policy ...) → response`；YAML 只改变 `policy` 节点内部执行的流程，不改变图结构。

### 配置文件

- `ecs/yaml_app/config.yml`：`pipeline` 指定命令生成模型，`policies` 指定 FlowPolicy 与 EnterpriseSearchPolicy 的模型和检索器。
- `ecs/yaml_app/endpoints.yml`：模型定义与降级链、Neo4j、MySQL、tracker store、NLG。
- `ecs/yaml_app/domain/*.yml`：槽位、响应模板、Action 声明，目录下文件会合并。
- `ecs/yaml_app/flows/*.yml`：业务流程。

### Flow DSL 要点

```yaml
flows:
  query_order_detail:
    name: 查询订单详情
    description: 查询订单详情        # 会进入 LLM 路由 prompt
    steps:
      - set_slots:
          - goto: action_ask_order_id_before_completed_3_days
      - collect: order_id
        next:
          - if: slots.order_id != "false"
            then:
              - action: action_get_order_detail
                next: END
          - else: END
```

- `collect: <slot>` 未指定 `action` 时，先找 `utter_ask_<slot>`，找不到再回退 `action_ask_<slot>`。如果 Action 本身会返回询问按钮，建议显式写 `action:`，避免重复提示。
- `ask_before_filling: true`：进入步骤时清空槽位并重新询问。
- `persisted_slots` / `reset_after_flow_ends: false`：控制 flow 结束后是否保留槽位。
- `set_slots: - goto: <action_name>` 是订单筛选约定：Action 从 `goto` 槽读取筛选条件。
- 按钮 payload 使用 `/SetSlots(slot=value)`，`understand` 节点会直接解析并写入槽位，**不调用 LLM**。
- Flow 的 `id` 和 `description` 决定 LLM 能否命中该流程；修改描述会直接影响路由。

### 新增一个 YAML 业务流程

1. 在 `ecs/yaml_app/flows/` 增加流程步骤；
2. 在 `ecs/yaml_app/domain/` 声明槽位、话术和 Action；
3. 在 `ecs/yaml_app/actions/` 写 Action：继承 `flowagent.agent.actions.Action`，实现 `name` 与 `async run(tracker, domain, **kwargs)`；
4. 业务查询/写库调用 `ecs/core/services`，Action 只负责话术和按钮。

`Agent.load()` 会自动发现 `actions/*.py` 中的 Action 子类并注册，修改 Action 后重启服务即可。

## LangGraph 运行时

### 图结构

```text
START → classify（LLM 意图分类，失败回退关键词）
  ├─ order      → 选订单 → 订单详情
  ├─ logistics  → 选已发货订单 → 物流详情
  ├─ postsale   → 选订单 → 资格校验 → 选类型 → 选原因 → 提交
  ├─ knowledge  → GraphRAG 检索 → LLM 回答
  └─ chitchat   → 固定话术
```

- 每个子图编译时使用 `MemorySaver()`，会话由 `thread_id` 隔离。
- 用户选择通过 `interrupt(payload)` 暂停，调用方用 `Command(resume=value)` 恢复。
- interrupt payload 约定为 `{kind, message, options}`，目前 `kind` 有 `select_order`、`select_postsale_type`、`select_postsale_reason`、`input`。
- **新增 `kind` 时**，要同步修改 `ecs/web_app/server.py` 的 `_format_interrupt()`（转前端按钮）和 `_resolve_resume()`（把按钮值/序号转回 resume 值）。

### Web 会话

`ecs/web_app/server.py` 按 `sender` 保存 LangGraph 会话：

- 有 interrupt 时保存 `pending`，下一条消息作为 resume 值；
- 一轮完成后换新 `thread_id`，下一句独立问题不会复用已完成状态；
- 切换运行时会新建会话；每个会话记录自己的 `runtime`，切回旧会话时自动恢复对应运行时。

前端的会话历史按用户隔离，保存在 `localStorage`：

- `ecsflow.users.v2`：`userId -> { activeSessionId, sessions }`，每个 session 记录 `title`、`runtime` 与时间；
- `ecsflow.messages.v2.<sessionId>`：该会话的消息；
- 切换用户时恢复该用户上次的会话；新建会话会保留旧会话，可在右侧「会话」下拉框切换；
- 切换用户或会话后，`/api/chat` 的 `sender` 使用对应会话 ID，后端状态不会跨用户/跨会话混用。

### 直接运行

```powershell
python -m ecs.langgraph_app.app --flow supervisor --query "帮我查物流" --user-id 1002
python -m ecs.langgraph_app.app --flow order --user-id 1002 --goto action_ask_order_id_before_shipped
```

交互式运行时，中断选项可以直接输入序号或值；也支持 `--order-id`、`--postsale-type`、`--postsale-reason` 做非交互测试。

## 共享业务核心

- `ecs/core/db.py`：创建 `SessionLocal` / `engine`，优先读取 `ECS_MYSQL_*`，其次 `MYSQL_*`。
- `ecs/core/orm.py`：SQLAlchemy 实体，由 `ecs/scripts/export_models.py` 调用 `sqlacodegen` 从真实数据库生成；表结构变化后重新生成。
- `ecs/core/services/{orders,logistics,postsale}.py`：同步查询/写入，返回 `ecs/core/services/types.py` 中的普通 dataclass，不包含任何话术或按钮。
- `ecs/core/llm.py`：统一的 OpenAI 兼容模型工厂与 fallback 链，供 GraphRAG 和 LangGraph 使用；YAML 引擎则读取 `endpoints.yml` 中独立的模型配置。
- `ecs/core/rag/graph_rag.py`：GraphRAG 检索器。流程为：LLM 路由入口节点标签 → Neo4j 向量 + 全文混合召回 → LLM 生成 Cypher → 校验/纠错 → 执行查询。

两套运行时都只依赖 `ecs/core` 的业务接口，因此同一份订单/物流/售后逻辑不会出现两份实现。

## 模型配置

默认降级链：

```text
agnes-3.0-flash → agnes-2.5-flash → Qwen/Qwen3-8B
```

配置位置有两处，切换模型时要一起检查：

- YAML 版：`ecs/yaml_app/config.yml`（`pipeline.llm` / `policies[].llm`）+ `ecs/yaml_app/endpoints.yml`（模型与 `fallbacks`）；
- GraphRAG / LangGraph：`ecs/core/llm.py` + `.env` 的 `LLM_PROVIDER`。

## 脚本与测试

| 脚本 | 作用 |
| --- | --- |
| `ecs/scripts/seed_data.py` | 生成测试订单/物流/售后数据；**会先清空业务表** |
| `ecs/scripts/build_indexes.py` | 重建 Neo4j 向量索引与全文索引 |
| `ecs/scripts/export_models.py` | 从 MySQL 重新生成 `ecs/core/orm.py` |
| `ecs/tests/compare_versions.py` | 对比 YAML Action、LangGraph 图、core service、RAG 适配器的输出 |

当前没有 pytest 单元测试套件。`compare_versions.py` 需要真实 MySQL 与 Neo4j，只读不写；任何一边连不上都会直接失败。

## 常见问题

**`flowagent run --model ecs/yaml_app` 没有加载到业务应用？**

flowagent CLI 只有在目录中存在 `domain.yml` 时才按项目目录加载；本仓库使用的是 `domain/` 目录，因此该命令可能回退到当前目录。本地调试请使用 `python -m ecs.web_app.server`，或直接调用 `Agent.load("ecs/yaml_app")`。

**Windows/conda 下 `libiomp5md.dll` 重复加载？**

运行前设置：

```powershell
$env:KMP_DUPLICATE_LIB_OK = "TRUE"
```

**Neo4j 连不上？**

检查 `.env` 的 `NEO4J_URI` 端口与 `endpoints.yml` 是否一致；GraphRAG 还需要 APOC 插件。Docker 启动示例：

```bash
-e 'NEO4J_PLUGINS=["apoc"]' \
-e 'NEO4J_dbms_security_procedures_unrestricted=apoc.*' \
-e 'NEO4J_dbms_security_procedures_allowlist=apoc.*'
```

**修改了 Action 但不生效？**

消息图是进程内单例，Action 在 `Agent.load()` 时注册；重启 Web 服务。

**数据被清空了？**

`seed_data.py` 默认先执行 `clear_tables()`，不要在包含有效数据的库上直接运行。

## 注意

- `.env` 包含真实 Key，已被 `.gitignore` 忽略；不要提交。
- `models/` 体积较大，默认不提交 git；`data/` 会随仓库提交。
- `flowagent` 是通用引擎，不包含电商业务；业务逻辑请放在 `ecs/` 下。
- 修改业务服务时同时检查 YAML Action 与 LangGraph 节点，避免两套运行时行为不一致。
