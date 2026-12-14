# Repositories

目标通过仓储接口封装MongoDB查询、条件更新与事务，避免领域层依赖PyMongo细节。账号沿用AccountRepository，知识沿用KnowledgeRepository；学习仓储在 LearningRepository 中共用判分、版本与历史规则。跨模块业务事务传递同一个ClientSession，仓储内部不能提前提交。

`accounts.py` 定义账号协议和JSON实现，`mongo_accounts.py` 实现MongoDB账号、注册事务、会话替换和多键限流。PostgreSQL账号适配已删除，旧账号只读导入位于 `mongo_manage.py`。注册调用 `create_user_with_session`，账号与首次会话一起提交。`learning.py` 包含公共学习规则及 JSON 兼容适配，`mongo_learning.py` 实现状态与独立历史集合的事务存储；`mongo_knowledge.py` 为默认 Vector Search 仓储，`knowledge.py` 保留 PostgreSQL 对照适配。两个JSON仓储共用JsonFileStore的文件锁与原子写入，保留作迁移和行为对照。

新仓储必须保留幂等、revision、epoch、用户隔离与错误语义；数据库异常转换为应用层错误。见[MongoDB接入计划](../../../../../docs/software/mongodb-integration-plan.md)。
