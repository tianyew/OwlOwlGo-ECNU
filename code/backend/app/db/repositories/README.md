# Repositories

目标通过仓储接口封装MongoDB查询、条件更新与事务，避免领域层依赖PyMongo细节。账号沿用AccountRepository，知识沿用KnowledgeRepository；学习仓储需抽出公共协议与纯规则。跨模块业务事务传递同一个ClientSession，仓储内部不能提前提交。

当前 `accounts.py` 定义账号协议和JSON实现，`postgres_accounts.py` 是旧数据库适配；`learning.py` 仍为JSON，`knowledge.py`仍为旧向量仓储。MongoDB适配尚未实现。两个JSON仓储共用JsonFileStore的文件锁与原子写入，保留作迁移和行为对照。

新仓储必须保留幂等、revision、epoch、用户隔离与错误语义；数据库异常转换为应用层错误。见[MongoDB接入计划](../../../../../docs/software/mongodb-integration-plan.md)。
