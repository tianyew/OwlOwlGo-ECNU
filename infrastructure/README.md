# Infrastructure

目标部署为frontend、backend、gateway与MongoDB副本集；RAG使用MongoDB Vector Search，另配置兼容搜索组件或托管服务。`docker/`保存镜像定义，`nginx/`保存代理配置，`deployment/`保存发布与恢复约定。

`compose.yaml` 默认使用MongoDB账号，通过 `include` 引入可单独运行的 `compose.mongodb.yaml`（建议Docker Compose 2.24.4+，RAG覆盖文件使用 `!reset`）。后者包含成员keyfile、单节点副本集、管理员/应用用户、可写主节点健康检查及账号schema初始化。MongoDB卷与旧PostgreSQL卷独立，旧数据必须显式导入。启动步骤见[账号说明](../docs/software/accounts.md)。

根目录 `.env` 设置不同的 `MONGO_ROOT_PASSWORD`、`MONGO_APP_PASSWORD`（建议随机十六进制）及可选 `MONGO_PORT`、`MONGODB_DATABASE`。端口仅绑定本机，API等待副本集和schema初始化成功。单节点副本集用于本地开发，不具备多节点容灾。

旧PostgreSQL服务保留在 `postgres` profile；`compose.rag.yaml` 启用该服务并换为pgvector镜像，RAG还需显式初始化与配置，尚未迁移MongoDB。不要将旧卷挂给MongoDB或用删除卷作为迁移步骤。完整顺序见[MongoDB计划](../docs/software/mongodb-integration-plan.md)。
