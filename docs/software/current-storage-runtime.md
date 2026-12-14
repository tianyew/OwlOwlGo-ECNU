# 旧 PostgreSQL 存储参考

更新：2026-12-09。默认应用已经统一使用 MongoDB Vector Search，当前部署、初始化、导入和恢复命令见[迁移运行说明](mongodb-migration-runbook.md)。项目只保留一个 `infrastructure/compose.yaml`，不再定义 PostgreSQL 服务。

## 保留的旧适配用途

- `app/db/repositories/knowledge.py`：PostgreSQL/pgvector 仓储，用于历史迁移对照和显式兼容。
- `app/db/session.py`：旧库只读导入和兼容测试使用的连接工厂。
- `DATABASE_URL`：指向单独管理的旧库或隔离测试库；不再参与账号存储选择。
- `RAG_BACKEND=postgres`：显式选择已有 PostgreSQL RAG；只影响 RAG，学习历史仍写 MongoDB。需同时设置有效的 `DATABASE_URL` 和 `RAG_ENABLED=true`。

旧数据库应由其环境单独管理；已经停用的本机原始数据卷仍保留，删除旧 Compose 配置不会删除数据卷。不要把旧卷挂到新 MongoDB，也不要用 `down -v` 进行切换。

## 旧数据导入

在 `code/backend` 下执行，MongoDB 配置指向目标库，`DATABASE_URL` 指向旧 PostgreSQL：

```bash
# 账号，只读访问原表
python -m app.db.mongo_manage import-postgres --dry-run
python -m app.db.mongo_manage import-postgres

# RAG，复用并校验原片段和向量
python -m app.services.knowledge_cli import-postgres --dry-run
python -m app.services.knowledge_cli import-postgres
```

当前 `knowledge_cli init/ingest/search/delete` 均操作 MongoDB，不再用来初始化或写入 PostgreSQL。HTTP 契约见[RAG 接口](rag-api.md)。

## 兼容测试

`OWL_TEST_DATABASE_URL` 必须指向独立的 pgvector 测试环境。测试会创建并清理随机 PostgreSQL schema；CI 单独提供 pgvector 服务，不依赖应用 Compose。账号和学习记录的真实测试使用 `OWL_TEST_MONGODB_URI`，Vector Search 使用 `OWL_TEST_VECTOR_URI`。

回退前需备份新库并处理全部增量及已确认的账号合并映射；切换 RAG 适配不会自动将其他业务数据转回旧数据库。
