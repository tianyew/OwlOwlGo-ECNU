# 持久化数据模型与设计沿革

## 当前 MongoDB 集合

下表按 [应用装配](../../code/backend/app/main.py)、[账号约束](../../code/backend/app/db/mongo.py)、[业务 schema](../../code/backend/app/db/schema.py)和[伴学 schema](../../code/backend/app/db/companion_schema.py)核对。运行 `mongo_manage init` 建立集合与索引，应用启动检查版本。向量索引另见[部署指南](deployment.md)。

| 业务边界 | 主要集合 | 读取和更新约束 |
| --- | --- | --- |
| 身份 | `users`、`sessions`、`auth_attempts` | 用户名唯一，凭证存摘要，限流与会话有到期条件 |
| 测评与学习 | `learning_progress`、`learning_pretests`、`learning_submissions`、`learning_variants` | 当前状态与历史分开，历史记录按用户和记录 ID 唯一。画像重放正式作答，变式独立 |
| 课程 | `learning_preferences`、`study_plans`、`generated_lessons` | 偏好、计划版本和正文选择分别校验。课程库可读历史正文，预览不改变已选版本 |
| 内容 | `content_units`、`content_import_batches`、`content_review_drafts`、`content_questions`、`content_generations`、`content_quiz_attempts` | 导入、审核和冻结试卷分离，个人试卷与共享发布互不替代 |
| 伴学 | `companion_sessions`、`companion_events`、`companion_requests`、`companion_preferences` | 用户与会话限定练习事件，请求支持重放 |
| 记忆 | `companion_memory_settings`、`companion_summaries`、`companion_memory_jobs` | 偏好、摘要和后台任务分开，清除后拒绝失效任务写回 |
| 知识库 | `rag_documents`、`rag_chunks` | 按文档版本与活动 generation 校验，检索限制到兼容 embedding_key 的公开教学资料 |

课程目录和内置题仍来自[课程 JSON](../../code/backend/app/domain/content/curriculum.json)和[读写蓝图](../../code/backend/app/domain/content/pretest_items.json)。不要从集合名称推断所有内容都经数据库导入。真实存储验证条件见[测试说明](../../tests/README.md)。

## 历史概念模型与目标约束

下文是早期逻辑设计。实体名和待实现清单仅用于追溯设想，查询与迁移使用上表和当前源码。

> 2026-11-02：对齐正式系统的前测、方向选择与学习规划；新增实体为设计，不代表已创建集合或索引。需求见 FR-2、FR-12 和 FR-13。

| 实体 | 核心字段/关系 | 约束 |
| --- | --- | --- |
| User / LearnerProfile | 账户、学习目标、辅助语言、每日可用时间、自报水平、所选 direction_ids、profile_version | 账户、自报水平与测评证据分离；偏好修改递增版本 |
| LearningDirection | 稳定 ID、名称、语言学习目标、适用范围、内容覆盖、启用状态 | 旅游、古诗等为主题，不作为能力等级 |
| Assessment / AssessmentAttempt / AssessmentResult | 用户、测评状态、题目及版本、作答、评分规则版本、diagnosis_version、分项结果与证据说明 | 未完成不发布诊断；结果快照不可覆盖，重测保留历史；提交幂等 |
| LearningPlan | 用户、当前 plan_revision_id、创建时间 | 只指向该用户本计划的有效版本；首次异步生成时指针可为空 |
| PlanRevision | plan_id、版本号、base_plan_revision_id、诊断快照、知识状态快照、profile_version、方向与目标快照、时间预算、策略版本、状态、调整原因 | DRAFT/ACTIVE/SUPERSEDED/COMPLETED；每个计划最多一个 ACTIVE 版本，激活时核对输入和基准版本 |
| PlanUnit | plan_revision_id、顺序、lesson_id、content_version、目标、预计时长、先修单元、选择理由、完成条件 | 激活的计划至少包含一个单元；单元引用已审核有效内容，顺序无先修循环；历史版本保留 |
| PlanUnitProgress | 用户、plan_unit_id、状态、学习会话/作答证据、进度版本、完成时间 | 由业务规则确认完成；跨修订继承需验证目标和内容等价并保留来源，不直接复制完成标记 |
| PlanningRun | 用户、plan_id、base_plan_revision_id、阶段、输入快照、累计调用预算、幂等键、租约、重试状态、result_revision_id、错误与回退原因 | 数据库持久化；重试不重置预算；旧输入不能激活新版本 |
| KnowledgePoint | 类型（声调/汉字/词汇/情境）、级别、先修点 | 不把课程级别直接当作掌握度 |
| ChineseEntry | 简体字、带调拼音、分音节声调、变调说明、英文释义、例词、量词 | 关联知识点及内容版本 |
| Lesson / Task | 方向标签、场景、目标、知识点、任务序列、预计时长、先修要求、题型、难度、cognitive_level、答案、分级提示 | 正式内容必须审核通过；认知目标、语言难度与帮助等级分别建模 |
| CultureCard | 主题、分级说明、英文辅助、适用语境、关联课程 | 区分通用说明与地区习俗 |
| ContentRevision | 内容 ID、版本、来源、许可、作者、审核者、审核状态 | 答题记录引用具体内容版本 |
| MediaAsset | 类型（音频/笔顺）、地址、语言、来源、许可、审核状态 | 未授权资源不得发布 |
| LearningSession / Attempt | 用户、plan_revision_id、plan_unit_id、任务版本、作答、正误、耗时、尝试序号、幂等键 | 一次提交最多处理一次；关联具体计划单元，独立复习会话可不绑定单元 |
| LearnerKnowledgeState | 用户+知识点、掌握估计、置信度、练习时间、模型版本、状态版本 | 数据不足标记不确定 |
| LearnerProfileSnapshot / ProfileCell | 用户、画像版本、评分策略版本、语言能力维度×Bloom层级、分数、置信度、证据数、支架偏好、证据ID | 未作答为证据不足而非0分；语言难度、认知层级和支架强度分别建模；详见[多维学习者能力画像架构](learner-profile-architecture.md) |
| InterventionDecision | 会话、输入信号、0–4 级帮助、原因、策略版本 | 不介入也记录决策 |
| ReviewSchedule | 用户+知识点、到期时间、复习次数、调度版本 | 去重与延迟测验可追踪 |
| LearningEvent / RewardLedger | 事件类型、时间、会话、奖励依据、幂等键 | 不将重复提交重复计分 |
| KnowledgeDocument / KnowledgeChunk | 来源、许可、方向、知识点、难度、语言、内容版本、审核/可见状态、embedding 版本 | 教学资料与 Mem0 个人记忆独立存储；下线内容不再参与检索或新计划 |

关系：课程包含任务；任务关联多个知识点和可选文化卡；汉语条目关联音频/字形资源；会话包含作答和干预；用户在知识点上维护状态与复习计划。

诊断快照、方向和当前学习状态共同形成计划输入；计划包含多个修订，每个修订包含有序单元，单元关联具体课程内容版本。计划生效、当前版本指针与规划运行结果在同一事务提交。调整后保留旧单元的学习证据，运行失败不删除当前计划。

```mermaid
erDiagram
  USER ||--o{ LEARNING_SESSION : starts
  USER ||--o{ ASSESSMENT : takes
  ASSESSMENT ||--o| ASSESSMENT_RESULT : produces
  USER ||--o{ LEARNING_PLAN : owns
  LEARNING_PLAN ||--o{ PLAN_REVISION : versions
  ASSESSMENT_RESULT ||--o{ PLAN_REVISION : informs
  PLAN_REVISION }o--o{ LEARNING_DIRECTION : targets
  PLAN_REVISION ||--o{ PLAN_UNIT : orders
  LESSON ||--o{ PLAN_UNIT : supplies
  PLAN_UNIT ||--o{ LEARNING_SESSION : studied_in
  PLAN_UNIT ||--o| PLAN_UNIT_PROGRESS : tracks
  LEARNING_PLAN ||--o{ PLANNING_RUN : generated_by
  LESSON ||--o{ TASK : contains
  TASK }o--o{ KNOWLEDGE_POINT : targets
  LEARNING_SESSION ||--o{ ATTEMPT : records
  TASK ||--o{ ATTEMPT : receives
  USER ||--o{ LEARNER_KNOWLEDGE_STATE : maintains
  KNOWLEDGE_POINT ||--o{ LEARNER_KNOWLEDGE_STATE : tracks
  USER ||--o{ LEARNER_PROFILE_SNAPSHOT : owns
  LEARNER_PROFILE_SNAPSHOT ||--o{ PROFILE_CELL : contains
  ATTEMPT }o--o{ PROFILE_CELL : evidences
  LEARNING_SESSION ||--o{ INTERVENTION_DECISION : explains
  USER ||--o{ REVIEW_SCHEDULE : reviews
```

正式MongoDB集合、索引和validator按纵向功能逐步实现；下图表示概念关联，不要求每个实体独立成集合，也不表示数据库提供外键约束。录音若后续引入，单独制定授权、保存期限和删除规则；当前架构不默认采集或保存音频。


### MongoDB 公共存储契约（原方案）

本页为设计参考，不要求按人员拆分集合。当前职责见[本轮分工](../mgmt/iteration-01-plan.md)，集合与接口可按实际查询需要调整；上下文记忆由管佳欣后续建设，当前模块不接入。

集合归属见[接入计划](mongodb-integration-plan.md)。各负责人先提供必填字段、类型、状态转换、读写接口和索引，内部可选字段逐步完善；不要求预先建完全部集合。

- `_id`采用UUID字符串；已有内容ID保留，sessions/auth_attempts使用既有摘要键；API继续暴露id字段，由仓储映射，禁止混用ObjectId关联同一用户。
- 字段和集合采用snake_case；用户ID来自认证上下文；引用对象时验证其归属和版本。关联删除由服务处理，MongoDB不替代跨集合完整性校验。
- 当前progress包含有限的state、revision、assessment_epoch和当前分析引用；submissions、diagnoses、plan_revisions、events逐条存储。不得把所有历史无限追加到users/progress文档。单文档大小上限为16 MiB。[官方限制](https://www.mongodb.com/docs/manual/reference/limits/)
- schema_version表示文档结构，revision表示并发更新版本，content_version表示内容版本，assessment_epoch表示重测轮次；不得混用。
- 原有内容、判分和来源快照保留；补充字段允许缺省，改字段类型或含义必须有兼容及升级策略。校验由Pydantic与关键字段validator共同承担。

### 早期索引建议（以当前 schema 为准）

| 集合 | 索引/约束 | 用途 |
| --- | --- | --- |
| users | username唯一 | 并发注册防重 |
| sessions | user_id；expires_at TTL | 查询用户会话及后台清理；认证仍即时检查到期 |
| auth_attempts | 摘要_id；expires_at TTL | 多键事务限流，清理过期窗口 |
| learning_progress | user_id唯一 | 每用户一份当前状态；更新匹配revision |
| submissions | (user_id, submission_id)唯一；(user_id, created_at, _id) | 用户域幂等及稳定历史分页 |
| diagnoses | (user_id, source_submission_id, diagnosis_version)唯一 | 同一证据版本不重复生成正式诊断 |
| plan_revisions | (plan_id, version)唯一；plan_id上仅对status=ACTIVE的部分唯一索引 | 版本唯一；同一计划至多一个生效修订 |
| intervention_events | (user_id, event_id)唯一 | 事件重放去重 |
| review_schedules | (user_id, knowledge_point_id)唯一；(user_id, due_at) | 去重与到期查询 |
| rag_documents / rag_chunks | 文档ID、generation内片段唯一及Vector Search专用索引 | 详见[RAG存储](rag.md) |

索引在初始化/升级脚本中声明；全局唯一业务约束若未来分片需重新核对分片键限制，当前不预先分片。跨文档提交、计划激活共享同一事务；同一提交重放先于revision冲突判断。TTL清理延迟不能成为认证或业务到期判定依据。
