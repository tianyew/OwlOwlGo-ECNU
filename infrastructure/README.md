# 运行环境

统一使用 `compose.yaml`，包含五个服务：`mongodb-vector`（MongoDB + mongot）、`mongodb-vector-init`（集合与搜索索引初始化）、`backend`、`frontend`、`gateway`。API 等待初始化成功后启动。

根目录 `.env` 设置 `MONGO_ROOT_PASSWORD`、`MONGO_APP_PASSWORD`；数据库端口 `MONGO_VECTOR_PORT` 默认 27018，仅绑定本机。三个持久化卷分别保存数据库、配置和搜索索引。现有服务名和卷名保持一致，可继续使用已迁移的数据。

在仓库根目录执行：

```bash
# 完整应用
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build

# 本机运行前后端时，只启动数据库
docker compose --env-file .env -f infrastructure/compose.yaml up -d mongodb-vector

# 数据库及统一初始化任务
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build mongodb-vector-init
```

旧 PostgreSQL、普通 MongoDB 的 Compose 配置和旧副本集引导脚本已移除；修改配置文件不会删除旧数据卷。`mongo/vector-init.js` 仍负责新数据库首次启动时创建应用账号。

这是一套本地开发环境，不具备多节点容灾。历史数据不会由 Compose 自动导入；运行、恢复和本机迁移状态见[迁移运行说明](../docs/software/mongodb-migration-runbook.md)。不要使用 `down -v` 重启已有数据库。
