# MongoDB 集合、索引与数据升级

目标使用MongoDB版本化初始化和数据升级；当前目录尚无MongoDB实现。现有 `app/db/session.py` 与 `app.db.manage` 是旧数据库工具，不能用于MongoDB。当前运行见[迁移前说明](../../../docs/software/current-storage-runtime.md)。

每次变更显式记录迁移ID、前置版本、集合/普通索引/validator定义、数据回填和兼容策略；各模块作者提供脚本，公共入口统一执行。`schema_migrations`记录完成与校验摘要，初始化过程通过单独任务和数据库租约避免多实例竞争。DDL及大批量回填不假定可放进同一事务，步骤必须可重跑，失败时不标记完成。

新增可选字段不强制立即回填所有文档；改名、改类型、唯一索引或必填validator需先预检旧数据，再采用兼容读写和分批升级。索引冲突不能通过静默丢弃数据解决。API启动检查连接/版本，不自动清库或运行长迁移。

Search/Vector Search索引定义独立版本化，异步创建后等待就绪并验证；不能只检查普通索引。副本集、历史导入、停写切换及恢复步骤见[MongoDB计划](../../../docs/software/mongodb-integration-plan.md)。
