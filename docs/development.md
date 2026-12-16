# 开发与配置指南

更新：2026-12-01。正式目标是MongoDB，采用副本集保障业务事务，RAG使用MongoDB Vector Search。**本次只更新文档，依赖、Settings、Compose、配置模板及CI尚未切换。** 当前运行命令见[迁移前说明](software/current-storage-runtime.md)；实施顺序见[MongoDB接入计划](software/mongodb-integration-plan.md)。前端开发端口5173，后端8000。

## 目标配置（待实现）

| 变量 | 用途 | 状态 |
| --- | --- | --- |
| `MONGODB_URI` | 认证、TLS及副本集连接参数，由环境/Secret注入 | 待接入Settings与模板 |
| `MONGODB_DATABASE` | 当前环境业务库名 | 待接入 |
| `OWL_TEST_MONGODB_URI` | 专用测试部署；fixture再创建随机隔离库 | 待实现fixture |
| `RAG_VECTOR_INDEX` | 与Embedding维度和过滤字段匹配的向量索引名 | 待接入 |
| `RAG_ENABLED`、`RAG_INGEST_USER_IDS` | RAG开关和HTTP入库授权 | 保留现有语义，存储待切换 |
| `RAG_EMBEDDING_*` | 向量服务地址、密钥、模型、维度、revision等 | 已有配置，迁移复用 |
| `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_TIMEOUT` | 前测、写作反馈、计划说明、课程与出题 | [配置和验证](software/deepseek-api.md) |
| `COMPANION_BASE_URL`、`COMPANION_MODEL`、`COMPANION_API_KEY`、`COMPANION_TIMEOUT` | AI 伴学，独立读取密钥 | [配置和验证](software/deepseek-api.md) |
| `OWL_*` 认证/日志选项 | Cookie、会话寿命、限流、日志等 | 保留语义；文件路径仅用于旧实现/迁移 |

后端读取 `code/backend/.env`，进程环境优先；本机后端不自动读取根目录 `.env`。当前 `.env.example` 仍反映旧实现，不能把目标变量已列出等同于已生效。不得提交真实密钥、密码、用户数据或个人配置。

## 五人协作与环境隔离

每人使用独立开发库，共享联调库由初始化工具统一升级，测试用随机隔离库。沿用[公共字段与集合归属](software/data-model.md)，各人独立维护模块仓储、索引/validator和升级脚本；缺输入用固定样例开发，管佳欣最后汇总应用装配、真实数据与CI。当前不接上下文记忆，后续由管佳欣统一建设和接入。

目标Compose保留frontend/backend/gateway，将database替换为MongoDB副本集，并增加副本集初始化、认证、就绪检查和集合/索引初始化步骤。API必须在可写主节点和迁移就绪后启动；连接地址需保证副本集公布的成员地址可被客户端解析。向量检索另按部署方案配置搜索组件或使用托管环境。现有Compose仍启动旧数据库，不能作为MongoDB部署证据。

## 当前可执行检查

```bash
# code/frontend
npm test
npm run build

# code/backend，先激活项目虚拟环境
python -m pytest
python -m ruff check .
python -m ruff format --check .
```

这些命令只验证当前实现。真实旧数据库测试步骤见迁移前说明；不能虚构 `--mongo` 参数。ESLint仍需按前端实际配置接入。

## MongoDB测试与CI目标

- CI启动真实副本集，创建隔离数据库，执行初始化和升级，运行账号、学习、唯一索引、并发条件更新、多集合事务及恢复测试。
- JSON专属测试仅验证旧文件兼容/导入，不替代MongoDB业务验证；不得用内存mock代替真实事务。
- RAG另接真实Vector Search环境，等待索引就绪并覆盖更新延迟和权限复核。
- 前端继续执行锁文件安装、Vitest和构建；端到端连接真实API与MongoDB。
- 当前CI仍使用旧数据库服务，切换需要独立代码变更，见[验收标准](testing/iteration-01-acceptance.md)。
