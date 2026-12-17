# 个性化课程正文

2026-12-10：学生接受学习计划后，首次打开单元时，前端先读取已保存正文；未生成过才请求 DeepSeek 生成这一课。刷新、重新登录或后端重启后读取 MongoDB 缓存，不重复调用模型。采用按单元生成，避免接受计划时一次等待全部课程。

## 生成与展示

输入来自当前账号的前测、已接受计划的目标、时间、自报水平，以及本课固定大纲。新读写前测提供逐题表现和阅读/写作证据，旧拼音前测保留兼容。账号、昵称、密码和密钥不进入提示词。

新正文和单元小测共用 [HSK 大纲检索](../../code/backend/app/services/hsk_materials.py)。只有获得生成任务后才检索，查询只含本课标题、目标、词汇、语法与等级。正文将通过筛选的任务和语法片段作为备课资料，保存命中的文档、版本、片段编号与页码。“备课参考”列出实际提供给模型的资料，不保证每句话都能在原文中找到。检索关闭、没有命中或向量服务不可用时，按本课固定大纲继续生成。已保存的正文和历史版本按原样读取。

### 知识点与变式练习

学习画像根据正式作答的题源分别统计首次和最近表现。内置题按[考点表](../../code/backend/app/domain/learner/points.py)归类，个性化小测按指定词语归类，已发布题使用保存的知识点标签。缺少标注的历史题按题型统计。新正文和小测可参考本方向最近正确率低于 70% 的最多三个考点及其变式练习表现。读写前测单列，不与单元分数合并。

在“错题复习”点击“开始练习”，前端向 `POST /api/v1/learning/review-variants` 发送 `submission_id` 和 `source_question_id`。每人每条仍有效的错题记录最多保存一道单选变式题。校验不通过自动重试一次，仍失败可手动重试。提交前不返回答案或解析。`POST /api/v1/learning/review-variants/{id}/answer` 接受从 0 开始的 `selected_index`。相同提交可重放，不能更改第一次选择。练习成绩单列，正式答对原题才移出错题列表。自动校验无法完全保证题意、难度和答案正确。

MongoDB 部署需同步更新初始化服务与后端。新版初始化服务为 `review_variants` 模块创建独立的 `learning_variants` 集合及索引。回归测试见 [个性化学习](../../code/backend/tests/integration/test_personalization.py) 和 [前端练习](../../code/frontend/tests/variant.test.ts)。

### 正文展示与校验

生成正文包含学习重点、词汇/拼音/释义、句型说明与例句、配拼音及英文翻译的短文和对话、自练题/参考答案/解析、自查清单。模型必须保留本课核心例句和词汇。已选正文使用下文的个性化单元小测。生成正文及自练不改变正式分数、题库发布状态或单元完成条件。[伴学](ai-assistant.md)覆盖四方向 20 个单元，独立练习与正式小测分开。

后端检查 JSON 结构、必填字段、字段长度和条数、非空文本、单元引用、核心例句和词汇覆盖、中文文本、拼音存在性以及明显的 HTML/外链。此检查不等于人工教学审核，不能保证所有拼音、翻译与教学解释完全正确。页面使用文本插值展示，不执行模型 HTML。

正文成功后显示“AI 生成课程”、模型、生成时间和“已保存”；自练答案默认折叠。失败结果不冒充生成课程，页面显示失败及手动重试；基础课程可单独展开，正式学习流程可以继续。网络结果未知时只重新读取结果，不自动重复请求模型。GET 不触发生成。

## 接口与数据

接口均使用登录会话确定用户，写请求检查同源。

| 方法 | 路径 | 请求与行为 |
| --- | --- | --- |
| GET | `/api/v1/learning/lessons/{unit_id}?plan_id=…` | 返回 `missing/running/ready/failed` 状态及已保存正文 |
| POST | `/api/v1/learning/lessons/{unit_id}/generate` | `{plan_id, request_id}`；生成、校验并保存；已有成功结果直接返回 |
| GET | `/api/v1/learning/plans/library` | 返回本人的正式计划、位置、正文版本和各版最近小测成绩，排除未接受的草稿 |
| PUT | `/api/v1/learning/plans/{plan_id}/position` | 保存当前计划的 `version` 和 `unit_id`，旧窗口不能写回已切换的计划 |
| POST | `/api/v1/learning/plans/{plan_id}/restore` | 恢复兼容的历史计划。与接受候选一样，提交 `request_id`、`revision` 和 `base_plan_version`，已有当前计划时需要 `confirm_switch: true` |
| GET | `/api/v1/learning/lessons/archive/{lesson_id}` | 按账号读取已保存的成功正文，不调用模型，不更新位置 |
| PUT | `/api/v1/learning/lessons/{unit_id}/selection` | 用 `plan_id`、`version`、`current_lesson_id` 和 `lesson_id` 确认切换当前计划的单元正文 |

生成中返回 HTTP 202，其他正常状态返回 200，失败用 `status=failed` 和 `failure_code` 表达。未登录 401，非本人计划或不在计划内的单元 404，计划/前测/课程版本失效 409，非法请求 422。供应商错误和原始输出不进入 API 错误响应。

MongoDB 集合 `generated_lessons` 保存私有正文、模型、提示词与校验版本、输入快照、状态和请求标识。缓存键包含用户、计划、单元、大纲内容和前测证据指纹。重新生成时在生成请求中传入 `replace_lesson_id`，服务端将新正文另存为预览。失败、取消或仅回看都不会替换原文。只有确认选用才会更新 `study_plans.lesson_ids`。历史版本没有自动清理期限。

“我的课程”按最近启用顺序列出计划，恢复保留原版次和上次单元。只调整每天学习时间、前测和课程目标等教学条件未变化时，候选计划可通过 `inherited_lessons` 沿用正文。旧数据直接读取，缺少位置时从首个未完成单元继续。重测或大纲不兼容时只允许回看。单元小测可以携带当前的 `lesson_id`，服务端核对正文归属及单元。成绩仍按正式试题判定，旧成绩不推断正文版本。

数据库原子抢占保证同一上下文的并发请求只由一个生成者调用模型；外部调用不占用事务。相同失败请求 ID 不再次调用，用户明确重试时使用新 ID。150 秒租约到期后标记中断，旧生成者不能覆盖新结果。模型返回后重新检查当前计划和前测，迟到结果不覆盖当前课。

## 升级与验收

复用 `code/backend/.env` 中的 `DEEPSEEK_API_KEY`、`DEEPSEEK_MODEL`、`DEEPSEEK_TIMEOUT`。升级现有数据库后重启后端：

```bash
cd code/backend
python -m app.db.mongo_manage init
python -m app.db.mongo_manage check
```

新增独立 `lessons` schema 模块，不修改旧模块 checksum；初始化只增加集合、validator、索引及迁移记录，不重写账号或学习历史。生产使用 MongoDB；显式 JSON 离线兼容模式的内容仓储仍为现有 mongomock，仅适用于测试，不保证进程重启后的正文保存。

自动化覆盖见 `code/backend/tests/integration/test_lessons.py` 和 `code/frontend/tests/generated-lesson.test.ts`。真实 MongoDB 用例使用独立测试实例和随机库，验证重启恢复、幂等及正式成绩隔离。浏览器主链路还覆盖生成失败、生成成功与刷新恢复。

2026-12-14 课程历史与恢复验收使用隔离 MongoDB 和模拟模型。后端 374 项通过、13 项跳过，根目录单元与场景集成 33 项通过，前端 108 项通过，Chromium 2 项通过。浏览器覆盖放弃新正文、查看历史、切回旧版、切换方向、恢复原单元和刷新。

2026-12-10 初版验收记录。后端启用隔离 MongoDB 回归 248 passed、12 skipped（未配置的 PostgreSQL/Vector Search 可选测试）；根目录单元与场景集成 33 passed；前端 68 passed；Chromium 主链路 2 passed，覆盖生成成功、生成失败、手机宽度与刷新恢复。前端构建、后端 Ruff 和 diff 空白检查通过。

另使用已配置的真实 DeepSeek，在随机隔离 MongoDB 库中生成了旅游首单元：HTTP 200、结构与课程锚点校验通过，包含 6 个词语、5 句对话和 3 道自练；读取缓存、重复请求、正式成绩不变与重启恢复均通过。实调过程中也出现过一次生成失败，未保存为正文，确认了明确失败后重试的必要性；不据一次成功推断供应商始终可用。测试库随后清理，未使用真实学习者作答。

## 基于 HSK 大纲的个性化单元小测

学生打开单元，页面等待正文状态确定后，向 `POST /api/v1/learning/quizzes/{quiz_id}/lesson` 提交 `{"lesson_id":"当前正文的 64 位 ID"}`。该接口只允许本人当前已选的单元正文。未选用的预览不会触发出题。没有可用正文的课程沿用原有 GET 接口和已发布题库规则。前测与方向后测不经过此接口。

[出题服务](../../code/backend/app/services/lesson_quiz.py)从最新读写前测获取阅读等级，限定为 1 至 6 级。缺少该前测时按自报初学、有基础、中级分别取 1、2、3 级，未知取 1 级。这个数值只控制出题，不能用于认定学生的正式 HSK 等级。使用当前方向的学习建议和待巩固项、课程目标、词汇、语法、例句、对话和短文。按难度检索[HSK 大纲](hsk-syllabus.md)的任务和语法片段，每类最多两条，最低相似度 0.32。大纲通用于各方向，不加方向过滤。

按本单元原有两题的类别、能力维度与认知层级组织试卷，分别绑定正文词汇表前两个词。DeepSeek 只收到出题所需的教学材料、学习目标和学习重点，不传账号或原试卷答案。系统检查题数、选项唯一性、答案匹配、长答案直接出现在题干、知识点与正文的一致性、难度及引用编号，服务端打乱选项并计算正确下标。结构或内容校验失败后仅重试一次。未启用 RAG、无有效资料、模型或检索不可用、持续校验失败均采用整套内置题。自动校验不能确保语义、教学难度或解析完全正确。

### 试卷与成绩

- `content_quiz_attempts` 按账号、单元和正文版本保存试卷，记录学习进度版本、模型、生成策略、引用片段或回退原因。相同正文沿用已保存试卷，包括内置兜底卷。重新生成并确认选用新正文后才生成新卷。个人试卷不会发布到共享题库。
- `question_source` 为 `rag_ai` 或 `catalog`。作答前只返回题干、选项、类别和题号。通过 `PUT /api/v1/learning/quiz-attempts/{attempt_id}/draft` 保存独立草稿，答题时无需改动全局进度版本。
- 沿用 `POST /api/v1/learning/quizzes/{quiz_id}/submissions` 并携带对应的 `lesson_id`。按冻结选项判分，提交后可见答案、解析与大纲页码。重做沿用原题，保留历史提交记录。错题、画像和课程版本成绩基于正式提交更新。
- 验证用例见[后端集成测试](../../code/backend/tests/integration/test_lesson_quiz.py)和[前端作答测试](../../code/frontend/tests/server-unit.test.ts)。
