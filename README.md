# ECS Flow Agent

电商客服项目：`flowagent` 是通用对话引擎，业务代码统一放在 `ecs/`。

架构对比文档：[ECS Flow Agent vs Claude Commerce Agents](docs/commerce-agents-comparison.html)。

## 目录结构

```text
flowagent/                 # 通用对话引擎（Rasa 风格 + LangGraph）
ecs/
  core/                    # 业务核心：DB、ORM、服务、GraphRAG、模型工厂
  yaml_app/                # YAML/flowagent 业务应用
    config.yml
    endpoints.yml
    domain/
    flows/
    actions/
    adapters/              # flowagent 的 GraphRAG 适配器
  langgraph_app/           # 原生 LangGraph 应用
    supervisor、订单/物流/售后/知识问答子图
  scripts/                 # 造数、建索引、导出 ORM
  tests/                   # YAML vs LangGraph 行为对比
models/                    # 本地嵌入模型（不提交 git）
data/                      # MySQL 初始化 SQL、Neo4j dump
docs/                      # 架构说明
```

## 快速开始

```powershell
Copy-Item .env.template .env
# 填入 Agnes/SiliconFlow Key、MySQL/Neo4j 密码

pip install -r requirements.txt
pip install -e .

# 1. 初始化 MySQL
docker exec -i mysql8 mysql --default-character-set=utf8mb4 -uroot -p < data/sql/ecs.sql
python ecs/scripts/seed_data.py

# 2. 导入/建索引 Neo4j
# 见 data/neo4j/README.md
python ecs/scripts/build_indexes.py

# 3. 运行 YAML 版
flowagent run --model ecs/yaml_app

# 4. 运行 LangGraph 版（supervisor 统一入口）
python -m ecs.langgraph_app.app --query "有哪些手机商品" --user-id 1002

# 5. 两版行为对比
python ecs/tests/compare_versions.py
```

## 模型

默认 `agnes-3.0-flash`，自动降级到 `agnes-2.5-flash`，再降级到 `Qwen/Qwen3-8B`。配置在：

- `ecs/yaml_app/endpoints.yml`（flowagent）
- `ecs/core/llm.py`（GraphRAG / LangGraph）
- `.env` 的 `LLM_PROVIDER` 可手动切换

## 注意

- `.env` 包含真实 Key，已在 `.gitignore` 中忽略。
- `models/` 和 `data/neo4j/*.dump` 体积较大，默认不提交 git。
- `flowagent` 是通用引擎，不包含电商业务；业务请放在 `ecs/` 下。
- Windows/conda 下若遇到 `libiomp5md.dll` 重复加载错误，先设置 `KMP_DUPLICATE_LIB_OK=TRUE` 再运行。
