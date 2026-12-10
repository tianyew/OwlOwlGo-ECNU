# MongoDB 集合、索引与数据升级

`python -m app.db.mongo_manage init` 统一初始化账号、学习、内容、伴学和 RAG 的集合、validator 与普通索引；`check` 只读验证。`python -m app.services.knowledge_cli init` 另创建并等待真实 Vector Search 索引就绪。API 启动只检查，不做 DDL 或回填。

账号与伴学沿用原 v1 定义；学习、内容和 RAG 在 `app/db/schema.py` 注册独立 v1 迁移及摘要。迁移持有有期限的数据库租约，拒绝未知版本/摘要；旧数据先预检，DDL 可重复执行，索引冲突不会静默删除数据。内容集合兼容已有字符串与 ObjectId 内部键。

学习状态存入 `learning_progress`，作答与前测历史分别保存于 `learning_submissions`、`learning_pretests`。成绩/进度/试卷状态，以及计划接受/学习状态使用副本集事务。历史导入不覆盖已变化的目标，支持 dry-run 和逐用户校验；已获用户确认的账号合并映射保存在 migration_receipts，重放导入时沿用该映射。

RAG 使用不可变 generation，搜索可见后发布活动指针。搜索返回前复核权威状态；删除写 tombstone，旧片段保留以便恢复，不会继续返回。普通备份恢复后还需重建搜索索引。

操作顺序、备份、真实测试与回退限制见[迁移运行说明](../../../docs/software/mongodb-migration-runbook.md)。
