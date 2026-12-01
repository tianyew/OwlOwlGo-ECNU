# Integration tests

目标覆盖真实MongoDB副本集上的API、仓储、认证、唯一索引、并发、事务回滚及重启恢复；RAG还需Vector Search真实环境，mock仅用于外部模型协议。

MongoDB fixture与CI尚未实现。现有旧数据库测试和JSON测试只作迁移基线。未来使用专用测试连接并创建随机数据库，只清理fixture自己创建的测试库，不连接普通开发或业务库。详见[接入计划](../../../../docs/software/mongodb-integration-plan.md)和[验收标准](../../../../docs/testing/iteration-01-acceptance.md)。
