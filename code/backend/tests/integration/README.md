# Integration tests

目标覆盖真实MongoDB副本集上的API、仓储、认证、唯一索引、并发、事务回滚及重启恢复；RAG还需Vector Search真实环境，mock仅用于外部模型协议。

账号MongoDB fixture与CI已实现：设置专用 `OWL_TEST_MONGODB_URI` 后执行 `python -m pytest -q --mongo`。fixture创建随机 `test_auth_*` 库，只删除自己创建的数据库；不从连接串读取清理目标。`--mongo` 在缺连接时直接失败，默认pytest则跳过真实MongoDB测试。测试账号需有创建/删除测试库与索引的权限，不能连接普通开发或业务库。PostgreSQL测试仅覆盖RAG与旧账号只读导入；JSON测试作为认证行为基线；同时配置 `OWL_TEST_DATABASE_URL` 可验证旧账号导入MongoDB及MongoDB账号访问旧RAG。详见[接入计划](../../../../docs/software/mongodb-integration-plan.md)和[验收标准](../../../../docs/testing/iteration-01-acceptance.md)。
