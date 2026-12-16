# MongoDB 部署与恢复约定

本地部署已统一为 `infrastructure/compose.yaml`，使用固定镜像的 MongoDB + mongot，已验证数据迁移和恢复。以下多节点、TLS 与生产容灾要求仍需独立验收；多文档事务不能依赖 standalone 实例。

- 配置成员认证、TLS、最小权限运行账号和独立初始化账号；应用连接必须能够解析副本集返回的成员地址。
- 服务就绪检查包含可写主节点、迁移版本和索引；RAG另检查Vector Search部署及索引就绪，不能仅检查数据库端口。
- 数据使用新持久卷，旧库卷保留备份；不得将旧存储目录挂到MongoDB当作迁移。
- 数据库只对应用和受控管理网络开放，公网入口通过HTTPS网关；密钥由环境Secret注入。
- 验证副本集故障切换、应用重试/幂等、监控与容量；副本集不等于备份。
- 按[迁移计划](../../docs/software/mongodb-integration-plan.md)执行一致性备份、独立环境恢复、Search/Vector Search索引重建及对账。存在新业务写入时不可直接回退旧快照。

发布验收记录必须注明MongoDB/PyMongo/搜索组件版本、拓扑、迁移批次和恢复证据。当前启动命令见[运行说明](../../docs/software/mongodb-migration-runbook.md)，旧适配边界见[历史存储参考](../../docs/software/current-storage-runtime.md)。

## 服务器后端的 AI 配置

将已推送的 [compose.override.yaml](compose.override.yaml) 同步到服务器发布目录，与线上 `compose.yaml` 和私有 `.env` 放在同一级。开发环境的 `infrastructure/compose.yaml` 使用不同的端口和构建目录，请保留线上主配置。

覆盖文件将学习分析、伴学和知识检索配置仅传给 `backend`。线上发布目录的 `.env` 提供 Compose 变量，密钥不提交到仓库。百炼向量服务使用独立的 `RAG_EMBEDDING_API_KEY`。模型、地址、版本、维度及索引名见[后端模板](../../code/backend/.env.example)，不要用模板覆盖线上数据库或登录配置。

### 已有知识库切换到百炼

先备份数据库并暂停知识库写入。同步新版后端与覆盖文件后，保留原服务运行，设置 `RAG_ENABLED=false`，在发布目录中使用已构建的新后端镜像执行一次性命令。初始化容器不接收模型密钥，迁移使用 `backend`。服务器覆盖文件对索引发布等待时间沿用后端默认值 20 秒，不传入 `RAG_PUBLICATION_TIMEOUT`。

```bash
docker compose config --quiet
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli embedding-check
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli reembed
```

核对待迁移数量。以下操作会将已审核的公开教学片段发送给百炼并产生调用费用。原向量保留，所有新片段可检索后才切换文档版本。

```bash
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli reembed --apply
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli reembed
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli check
docker compose run --rm --no-deps backend python -m app.services.knowledge_cli search "HSK三级词汇，图书馆"
```

再次预检应为零，且试查有相关命中。此时将发布目录的 `RAG_ENABLED` 改为 `true`，按下方命令重建后端。只更换同地域、同模型的密钥且其余配置不变时，无需重算向量。

### 使配置生效

在发布目录运行以下命令，Compose 会自动合并覆盖文件。以后修改 `.env` 后也需要重新创建后端容器，单独执行 `restart` 不会更新容器环境变量。

```bash
docker compose config --quiet
docker compose up -d --no-deps --no-build --pull never --force-recreate backend
```

如指定 `-f`，请同时指定 `-f compose.yaml -f compose.override.yaml`。使用 `config --quiet` 可避免把展开后的密钥写到终端。
