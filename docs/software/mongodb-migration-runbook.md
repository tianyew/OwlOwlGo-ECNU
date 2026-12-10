# MongoDB 迁移与运行说明

更新：2026-12-09。默认业务存储统一为 MongoDB：账号、学习状态、正式作答、前测历史、内容与计划、伴学，以及 RAG。JSON 仅作为离线兼容和迁移来源；PostgreSQL 仅作为历史导入来源及显式 `RAG_BACKEND=postgres` 回退适配。

## 本次已验证的范围

- 原 MongoDB 备份已实际恢复到全新的本地 Vector Search 部署，原卷未复用或删除。
- 学习 JSON 已迁入：2 份学习状态、16 条历史作答（含旧格式兼容记录）、1 份前测试卷。dry-run、逐用户对账和重复导入均通过；同名账号的旧学习历史已按用户确认归入当前账号。
- PostgreSQL RAG 已迁入：2 份文档、2 个片段、1024 维原向量。来源、许可、审核状态、版本、片段 ID、指纹和 embedding_key 均保留；未重新生成向量。逐字段对账、重复导入、真实向量查询通过。
- 当前 MongoDB 账号与伴学记录已保留；另导入 1 个无冲突的 PostgreSQL 历史账号。
- 用户明确确认同名账号为同一人后，已在事务中合并旧学习状态与 16 次作答，沿用当前账号 ID、账号名及密码，不加后缀。历史提交 ID、成绩、版本保持不变，其他用户的前测记录不受影响。当前 4 个账号、2 份学习状态，孤立学习记录为 0。合并映射保存在 `migration_receipts`，重新导入历史数据会遵循已确认映射，不会重新创建旧 UUID 的孤立记录。
- 真实副本集和 mongot 测试覆盖完整课程、前测历史、并发幂等、回滚、内容审核发布、学习计划、权限过滤、分数、并发发布与撤销；最终完整回归 **222 passed、0 skipped**；Ruff、Compose 配置校验、后端/初始化镜像构建均通过。

本机私有后端 `.env` 已切换为新库，重启后持久化、schema/索引检查、应用启动均通过。迁移后备份已在独立实例恢复并逐集合核对，重建搜索索引后检索通过。

在线 Embedding 服务实测返回 **HTTP 403 / insufficient_quota**。已有向量检索正常；自然语言查询需要恢复供应商额度，当前接口明确返回 503。账号归属及数据库迁移已完成；供应商额度是在线 Embedding 调用的独立阻塞。

本机新库端口为 `27018`，旧 MongoDB/pgvector 为 `27017`/`5432`。新容器为 `infrastructure-mongodb-vector-1`；此部署用于本地开发，不是多节点生产容灾部署。

## 首次启动与初始化

所有服务统一定义在 `infrastructure/compose.yaml`；通过服务名选择只启动数据库或完整应用，无需叠加其他 Compose 文件。

根目录 `.env` 配置 `MONGO_ROOT_PASSWORD`、`MONGO_APP_PASSWORD`；可选 `MONGO_VECTOR_PORT`（默认 27018）和 `MONGODB_DATABASE`（默认 owlowlgo）。密码建议使用随机十六进制，避免 URI 编码歧义。

```bash
# 在仓库根目录执行，仅启动新的数据库
# 使用独立的 vector_data / vector_config / vector_search 卷
docker compose --env-file .env -f infrastructure/compose.yaml up -d mongodb-vector

# 完整容器部署会先执行统一初始化并等待搜索索引就绪
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build
```

后端本机开发设置（写入私有 `code/backend/.env`，不提交凭据）：

```dotenv
OWL_ACCOUNT_BACKEND=mongodb
MONGODB_URI=mongodb://owl_app:<应用密码>@127.0.0.1:27018/owlowlgo?directConnection=true
MONGODB_DATABASE=owlowlgo
RAG_BACKEND=mongodb
RAG_VECTOR_INDEX=owl_knowledge_v1
RAG_EMBEDDING_DIMENSIONS=1024
RAG_PUBLICATION_TIMEOUT=20
```

在 `code/backend` 下执行：

```bash
python -m app.db.mongo_manage init
python -m app.db.mongo_manage check
python -m app.services.knowledge_cli init
python -m app.services.knowledge_cli check
```

`mongo_manage init` 初始化所有模块的集合、validator 与普通索引；`knowledge_cli init` 还创建指定维度的 cosine Vector Search 索引并等待就绪。重复运行安全；不兼容的版本、摘要或向量维度会报错，不自动覆盖。API 只做检查，不自动建索引或清库。普通 `mongo:8.0` 容器没有独立搜索进程，不能代替此运行环境。

向量模型、维度或 revision 改变时，使用新的索引名并重新生成匹配的向量，不能只修改配置后沿用旧数据。

## 历史迁移顺序

1. 停止旧应用写入，备份原 MongoDB、PostgreSQL、JSON 和私有配置。在副本上演练，不删除旧卷。
2. 恢复旧 MongoDB 到全新目标，执行统一初始化。历史账号导入保持 UUID 和密码哈希；账号名/ID 冲突停止导入，不能静默覆盖。
3. 导入学习 JSON 并对账。目标已存在且内容不同会回滚，不覆盖新学习记录。历史孤立 UUID 会明确计数并保留，不自动归属给其他用户。
4. 初始化 Vector Search，再只读导入 pgvector。所有源文档先预检，逐文档发布与验证；中断后可重跑，已完成且相同的文档会复用。导入不重算 Embedding，不修改 PostgreSQL。
5. 用原向量检查检索、检查真实 Embedding 查询、重启与备份恢复，再修改应用连接。最后停止旧数据库，保留卷与备份。

```bash
# 以下均在 code/backend 下执行，MONGODB_URI 指向新目标
python -m app.db.mongo_manage import-json /path/to/accounts.json --dry-run
python -m app.db.mongo_manage import-json /path/to/accounts.json
# DATABASE_URL 指向旧 PostgreSQL；只读导入账号
python -m app.db.mongo_manage import-postgres --dry-run
python -m app.db.mongo_manage import-postgres

python -m app.db.mongo_manage import-learning /path/to/learning.json --dry-run
python -m app.db.mongo_manage import-learning /path/to/learning.json
python -m app.db.mongo_manage verify-learning /path/to/learning.json

python -m app.services.knowledge_cli import-postgres --dry-run
python -m app.services.knowledge_cli import-postgres
```

按用户要求，已在完成合并、逐项对账和恢复演练后删除本次迁移备份目录、待处理账号文件、已导入的旧账号/学习 JSON、过期 `.env.before-*` 备份及一次性操作脚本。两个临时测试容器及其专用匿名卷已删除；旧 MongoDB/PostgreSQL 服务已停止，原始业务卷未删除。正式新库保持运行。

初始化、校验、历史导入和恢复代码仍是受维护的部署工具，不属于一次性脚本；对应真实数据库回归测试保留。最终迁移数量、合并映射及完成记录保存在新库 `migration_receipts`，运行说明不包含密码或个人数据。

## 一致性与查询行为

`learning_progress` 保存当前状态；`learning_submissions`、`learning_pretests` 保存独立历史文档，避免把全部历史塞进一个 BSON 文档。成绩/学习状态/试卷提交，以及接受计划/学习状态在同一副本集事务中更新。原有版本冲突、幂等 ID、判分与画像规则共用，模型调用不放进事务。

RAG 写入不可变 generation，等待真实向量索引能查到全部新片段后，才事务更新活动指针。搜索结果重新核对权威文档的活动 generation、模型和可见状态，删除先写 tombstone，防止索引延迟泄露已下线材料。余弦分数从 MongoDB 的归一化分数转换回 `[-1, 1]`，保留原 `min_score` 语义。候选补取有界，可能返回少于 top_k 的结果。

旧 generation 和未发布片段目前保留用于核验/恢复，没有自动垃圾回收任务；大量更新时需另行实施保留策略和容量管理。当前使用 exact 检索，尚未进行大规模 ANN 召回或性能验收。

## 测试与恢复

测试必须使用专用实例；测试会创建并删除随机命名的数据库/模式。不要将业务数据库当作测试环境。

```bash
# 环境变量只指向隔离测试服务
OWL_TEST_MONGODB_URI='mongodb://127.0.0.1:27028/?directConnection=true' \
OWL_TEST_VECTOR_URI='mongodb://127.0.0.1:27028/?directConnection=true' \
OWL_TEST_DATABASE_URL='<独立 pgvector 测试库 URL>' \
python -m pytest -q --mongo --vector
ruff check app tests
```

恢复 MongoDB archive 后，需要重新执行 `knowledge_cli init` 重建并等待搜索索引；mongodump 不备份 mongot 索引。恢复验收应逐用户核对学习记录、逐文档检查向量检索，并验证登录与重启。

本次按用户要求已清理迁移前的文件备份，不能依赖已删除的备份路径回退。今后恢复/回退应先制作当前新库备份并处理全部增量；用户 ID 合并映射也必须随数据保留，不能直接恢复旧快照。`RAG_BACKEND=postgres` 只切换 RAG，不会把 MongoDB 学习记录自动写回 JSON。

部署镜像和搜索能力依据 [MongoDB 官方本地部署说明](https://www.mongodb.com/docs/atlas/cli/current/atlas-cli-deploy-docker/)；搜索阶段和分数兼容依据 [Vector Search 文档](https://www.mongodb.com/docs/vector-search/query/aggregation-stages/vector-search-stage/)。
