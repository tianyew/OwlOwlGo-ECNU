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

覆盖文件仅将 DeepSeek 和 AI 伴学的六个变量传给 `backend`。两个密钥分别配置，未填写时对应功能使用原有降级逻辑。密钥只保存在发布目录的 `.env`，不提交到仓库。

在发布目录运行以下命令，Compose 会自动合并覆盖文件。以后修改 `.env` 后也需要重新创建后端容器，单独执行 `restart` 不会更新容器环境变量。

```bash
docker compose config --quiet
docker compose up -d --no-deps --no-build --pull never --force-recreate backend
```

如指定 `-f`，请同时指定 `-f compose.yaml -f compose.override.yaml`。使用 `config --quiet` 可避免把展开后的密钥写到终端。
