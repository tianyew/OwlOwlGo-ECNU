# Infrastructure

目标部署为frontend、backend、gateway与MongoDB副本集；RAG使用MongoDB Vector Search，另配置兼容搜索组件或托管服务。`docker/`保存镜像定义，`nginx/`保存代理配置，`deployment/`保存发布与恢复约定。

**当前 `compose.yaml` 和 `compose.rag.yaml` 仍为迁移前数据库配置，本次未修改。** 不要仅替换镜像后挂载旧数据库卷，旧数据必须经过导出、转换和验证导入。现有可执行启动步骤见[迁移前说明](../docs/software/current-storage-runtime.md)。

MongoDB实施需增加副本集初始化、成员认证、可写主节点健康检查、集合/索引升级与持久卷；API等待初始化成功。开发端口仅绑定本机，凭据通过环境注入。完整顺序见[MongoDB计划](../docs/software/mongodb-integration-plan.md)。
