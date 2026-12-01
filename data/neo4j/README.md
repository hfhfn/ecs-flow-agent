# Neo4j 图谱导入

1. 加载 dump：

```bash
neo4j-admin database load --from-path=<dump文件所在目录> --overwrite-destination=true neo4j
```

2. 启动 Neo4j 后，在项目根目录生成向量索引和全文索引：

```bash
python ecs/scripts/build_indexes.py
```

当前 dump 里还混有非电商图谱的残留数据。建索引前可以先清理非电商标签节点，避免 schema prompt 被无关标签干扰。

## APOC

GraphRAG 使用 `Neo4jGraph(enhanced_schema=True)`，Neo4j 必须安装 APOC。Docker 启动时可加：

```bash
-e 'NEO4J_PLUGINS=["apoc"]' \
-e 'NEO4J_dbms_security_procedures_unrestricted=apoc.*' \
-e 'NEO4J_dbms_security_procedures_allowlist=apoc.*'
```

连接地址和认证写在项目根目录的 `.env` 的 `NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD`。首次使用可从 `.env.template` 复制一份。