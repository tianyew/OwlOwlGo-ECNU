# MongoDB 集合、索引与数据升级

账号MongoDB版本1由 `app/db/mongo.py` 定义，执行 `python -m app.db.mongo_manage init` 创建集合、validator和索引。初始化使用有期限的租约，DDL完成后在 `schema_migrations` 记录版本与定义校验摘要；失败可以重跑，未知版本拒绝覆盖。API检查版本、validator和必要索引，不自动迁移。`app/db/session.py` 仅保留RAG/只读导入所需连接工厂；PostgreSQL账号建表及清理工具已删除。运行与导入见[账号说明](../../../docs/software/accounts.md)。

每次变更显式记录迁移ID、前置版本、集合/普通索引/validator定义、数据回填和兼容策略；各模块作者提供脚本，公共入口统一执行。`schema_migrations`记录完成与校验摘要，初始化过程通过单独任务和数据库租约避免多实例竞争。DDL及大批量回填不假定可放进同一事务，步骤必须可重跑，失败时不标记完成。

新增可选字段不强制立即回填所有文档；改名、改类型、唯一索引或必填validator需先预检旧数据，再采用兼容读写和分批升级。索引冲突不能通过静默丢弃数据解决。API启动检查连接/版本，不自动清库或运行长迁移。

Search/Vector Search索引定义独立版本化，异步创建后等待就绪并验证；不能只检查普通索引。副本集、历史导入、停写切换及恢复步骤见[MongoDB计划](../../../docs/software/mongodb-integration-plan.md)。
