# MongoDB 持久化文档模型

目标集合包括用户、学习进度、正式作答、诊断、计划修订、复习、内容版本和知识片段。使用Pydantic定义应用数据契约，为关键字段配置MongoDB validator；唯一索引与版本升级一起管理。公共字段和集合归属见[数据模型](../../../../../docs/software/data-model.md)。

PostgreSQL账号表模型已删除；账号集合validator与索引在 `app/db/mongo.py` 中定义。历史事件独立存储，关联删除由业务服务负责，不依赖外键级联。

C 组学习内容当前集合（无外键、无 DBRef；关联 ID 只在查询代码里过滤）：

| 集合 | 文档 | 索引 |
| --- | --- | --- |
| `learning_preferences` | 每用户一份目标、自报水平、每天分钟、version | `user_id` 唯一 |
| `study_plans` | 候选/已接受/历史安排；days 与 units 嵌在同一文档 | `(user_id,status)`、`(user_id,request_id,fingerprint)`、`(user_id,accept_request_id)` |
| `content_import_batches` | CSV 检查批次与行级问题 | `(user_id,request_id)` 唯一、`(user_id,fingerprint)` |
| `content_review_drafts` | 确认导入后的待审核题，`published=false`（兼容旧读取） | `batch_id` |
| `content_questions` | 题目 SoT：导入/AI 草稿、审核、发布、停用 | `review_status+published`、`batch_id`、`generation_id`、`author_id` |
| `content_generations` | AI 候选批次与约束快照 | `(user_id, request_id)` 唯一 |
| `content_quiz_attempts` | 已发布题库组出的测验实例与冻结题目 | `(user_id, quiz_id, status)`、`(user_id, request_id)` |
| `content_units` | 课程 `review_status` pending\|approved\|disabled；新计划只用 approved | `topic_id` |

规划接口不调用 RAG 或上下文记忆。账号可走 MongoDB 或 JSON；MongoDB 模式下学习进度与历史已使用 MongoDB，JSON 仅作离线兼容。

约 700 篇三至九年级阅读材料由后测通过 `OWL_LOCAL_POSTTEST_BANK` 在本地组卷，不写入上述集合，也不能因导入成功而自动发布。CSV 导入可附加 `hsk_min_candidate` 等映射字段；年级到 HSK 只是候选估计。确认导入后写入 `content_questions`（`review_status=pending`, `published=false`），并保留 `content_review_drafts` 兼容记录。AI 生成同样只写草稿。约 700 篇后测材料不自动发布进本题库。
