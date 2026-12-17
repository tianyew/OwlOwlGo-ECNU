# RAG 基础模块与 MongoDB 接入方案

> 2026-12-17 配置以[后端模板](../../code/backend/.env.example)为准。云端向量与历史资料重算见[接口与切换说明](rag-api.md)。

更新：2026-12-09。**MongoDB Vector Search 仓储、索引管理、版本发布、权限复核和 pgvector 历史导入已实现并通过真实搜索测试。** 默认使用 MongoDB；旧 PostgreSQL 适配仅用于显式回退与对照。操作与本机切换状态见[迁移运行说明](mongodb-migration-runbook.md)。

调用方见[RAG接口](rag-api.md)。RAG 向伴学、单元正文和个性化小测提供带来源材料。规则排课不直接调用检索；生成回复、正式判分和权限仍由业务模块负责。

## 保留与替换的边界

| 位置（相对code/backend） | 迁移安排 |
| --- | --- |
| `app/schemas/retrieval.py` | 保留文档、过滤器和结果契约 |
| `app/domain/retrieval/chunking.py` | 复用段落/句子优先的确定性分块 |
| `app/integrations/embedding/client.py` | 复用OpenAI兼容Embedding及向量校验 |
| `app/services/retrieval.py` | 保持KnowledgeRepository协议与入库/检索服务边界 |
| `app/db/repositories/knowledge.py` | 保留旧适配用于导入对照；`mongo_knowledge.py` 实现 MongoDB replace/delete/search |
| `app/services/knowledge_cli.py` | 已改为 MongoDB 集合/搜索索引初始化、检查、入库、查询、下线及旧库导入 |
| `app/main.py`、配置、知识API | 已接入 MongoDB 装配和稳定存储异常，保持 HTTP 路径和登录鉴权 |

## 数据库与搜索部署

核心业务用MongoDB副本集；Vector Search另需可用的搜索部署和索引。可选择支持该能力的Atlas环境，或按官方兼容矩阵自建 `mongod` + `mongot`。部署方式、版本与资源在接入时锁定并验收，不能把普通MongoDB容器当作完整搜索环境。[部署说明](https://www.mongodb.com/docs/vector-search/deployment/deployment-options/)

新增配置契约为 `MONGODB_URI`、`MONGODB_DATABASE`、`RAG_VECTOR_INDEX`；已接入 Settings 和 Compose。现有 `RAG_ENABLED`（默认false）、`RAG_INGEST_USER_IDS`、Embedding地址/密钥/模型/维度/revision保留。初始化集合、普通索引、搜索索引并确认就绪后才开启RAG；初始化权限与普通运行权限分开。

## 集合与索引

| 集合 | 主要内容 | 约束 |
| --- | --- | --- |
| `rag_documents` | 文档ID、content_version、fingerprint、embedding_key、元数据、活动generation | 文档ID唯一；内容或审核/可见性变化必须升版本 |
| `rag_chunks` | 片段ID、document_id、generation、ordinal、text、embedding与过滤元数据副本 | generation内片段唯一；索引支持文档/版本查询；向量字段维度与模型一致 |

Vector Search索引指定embedding维度、cosine相似度，以及embedding_key、document_id、generation、review_status、visibility、answer_visibility、language、difficulty、direction_ids、knowledge_point_ids等查询所需过滤字段。教学资料与Mem0记忆使用不同集合和索引。[向量索引说明](https://www.mongodb.com/docs/vector-search/indexes/vector-search-type/)

## 版本替换、权限和搜索一致性

1. 事务之外完成全部切分和Embedding校验；任何外部调用失败，旧版本保持完整。
2. 写入新的不可变generation，检查文档版本和fingerprint；同版本同内容可幂等重放，同版本不同内容或旧版本覆盖返回冲突。以条件更新/事务控制活动版本，避免并发互相覆盖。
3. 搜索索引更新有延迟。新generation索引可用后才发布活动指针，旧片段延后回收；发布前再次核对基准版本。该发布流程已实现并有真实索引测试，不能把数据库事务成功等同于搜索已可见。
4. 搜索阶段限定approved/public/teaching并应用业务过滤；返回前批量读取权威文档，再核对当前generation、embedding_key、审核与可见状态。撤销/删除先改变权威状态，不能只等待搜索索引删除，避免返回已撤销资料。核验失败时过滤掉片段，不降低权限要求。
5. 权威复核可能使结果少于top_k；采用有界补取或返回不足，不无限重试。下线与重新索引测试必须覆盖这个窗口。

## 检索分数与行为兼容

现有API的 `score` 和 `min_score` 使用原始余弦相似度语义。MongoDB cosine向量分数归一化为 `(1 + cosine) / 2`；适配器应按锁定版本验证并转换为 `2 * vectorSearchScore - 1`，再应用现有阈值。不能原样替换分数导致阈值含义改变；分数不是正确概率。[分数定义](https://www.mongodb.com/docs/vector-search/indexes/vector-search-type/)

先在支持exact检索的部署上建立精确检索对照，数据增长后再评测ANN参数与召回；关键词混合检索和重排序另做质量验收。每个hit仍返回chunk_id、document_id、title、text、source、license、content_version、score。查询只用匹配embedding_key的数据，模型/维度/revision变更需要重建对应向量与索引。

保留现有字符预算、整片返回、空命中与故障的区分。当前分块每片最多1000字符、重叠100字符，单文档输入最多200000字符；计量是字符而非token。权限过滤不允许调用者放开，普通学习者不能获得答案片段。

## 调用方契约

HTTP路径继续为 `POST /api/v1/knowledge/search` 和 `POST /api/v1/knowledge/documents`。检索需登录；HTTP入库还需 `RAG_INGEST_USER_IDS` 授权，同源检查保持不变。后台通过注入的 `RetrievalService` / `IngestionService` 调用，不自行创建不同数据库连接。

同步服务放在同步路由或受限线程池。仓储层将PyMongo异常转换为稳定的应用存储错误，API映射503；`KnowledgeStorageUnavailable` 已接入 API 的 503 映射。调用方可退回审核课程精确查询，不能把数据库失败当成没有相关资料。完整请求示例仍见[接口指南](rag-api.md)。

## 验收与迁移

- 迁移旧文档、来源、版本、可见性、片段与embedding_key；向量复用需验证模型/维度和输入内容一致，否则重新向量化。
- 真实MongoDB与Vector Search测试排序、分数映射、AND过滤、草稿/内部/答案隔离、版本冲突、写入回滚、并发发布、删除/撤销、搜索延迟与重启恢复。
- 数据备份恢复后重建并检查搜索索引；不能只验普通集合恢复。
- 独立检索质量评测用审核材料及汉语/拼音/英文查询，报告Recall@k、无关命中和延迟；mock或旧pgvector测试不算MongoDB检索验收。
- 核心学习功能可在RAG关闭时运行；迁移完成前不得把新方案标为已上线。
