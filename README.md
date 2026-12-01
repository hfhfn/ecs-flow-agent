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
  web_app/                 # 前端同源 API + 静态页服务
  scripts/                 # 造数、建索引、导出 ORM
  tests/                   # YAML vs LangGraph 行为对比
frontend/                  # 电商客服前端（原生 HTML/CSS/JS）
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

# 3. 启动电商客服前端（同源 API + 静态页）
python -m ecs.web_app.server
# 浏览器打开 http://127.0.0.1:8090

# 4. 或者只启动 YAML 版 API
flowagent run --model ecs/yaml_app

# 5. 运行 LangGraph 版（supervisor 统一入口）
python -m ecs.langgraph_app.app --query "有哪些手机商品" --user-id 1002

# 6. 两版行为对比
python ecs/tests/compare_versions.py
```

前端支持 **YAML Flow / LangGraph 运行时切换**（默认 YAML Flow），包含订单/物流/售后/商品快捷入口、订单按钮卡片、用户切换（1001-1010）、会话保存和 API 地址配置。默认端口 `8090`。

## 模型

默认 `agnes-3.0-flash`，自动降级到 `agnes-2.5-flash`，再降级到 `Qwen/Qwen3-8B`。配置在：

- `ecs/yaml_app/endpoints.yml`（flowagent）
- `ecs/core/llm.py`（GraphRAG / LangGraph）
- `.env` 的 `LLM_PROVIDER` 可手动切换

## 注意

- `.env` 包含真实 Key，已在 `.gitignore` 中忽略。
- `models/` 体积较大，默认不提交 git；`data/` 会随仓库提交。
- `flowagent` 是通用引擎，不包含电商业务；业务请放在 `ecs/` 下。
- Windows/conda 下若遇到 `libiomp5md.dll` 重复加载错误，先设置 `KMP_DUPLICATE_LIB_OK=TRUE` 再运行。
