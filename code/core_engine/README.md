# 核心引擎实现索引

课程目录中的核心引擎由 FastAPI 后端内的 Python 模块实现。这个目录只提供阅读入口。应用从 [app/main.py](../backend/app/main.py) 装配依赖，沿用 `app.domain`、`app.services` 和 `app.db` 的导入方式。

| 问题 | 规则与数据 | 跨模块操作 |
| --- | --- | --- |
| 前测如何定档 | [评分](../backend/app/domain/learner/pretest.py)、[试卷](../backend/app/domain/content/pretest_items.json) | [草稿、历史与反馈](../backend/app/api/endpoints/pretest.py) |
| 哪些课可以排在同一天 | [单元策略](../backend/app/domain/planning/unit_policy.py)、[拓扑排序与时间预算](../backend/app/domain/planning/scheduler.py) | [计划生成](../backend/app/services/planning.py)、[历史与恢复](../backend/app/services/course_library.py) |
| 单元用什么材料、出什么题 | [目录与判分](../backend/app/domain/content/catalog.py)、[题库准入](../backend/app/domain/content/bank_rules.py) | [HSK 资料](../backend/app/services/hsk_materials.py)、[正文](../backend/app/services/lessons.py)、[个性化试卷](../backend/app/services/lesson_quiz.py) |
| 重做是否增加证据 | [按题源汇总](../backend/app/domain/learner/profile.py)、[考点映射](../backend/app/domain/learner/points.py) | [正式提交](../backend/app/db/repositories/mongo_learning.py)、[变式练习](../backend/app/services/review_variants.py) |
| 伴学能看到哪些内容 | [教学内容](../backend/app/domain/intervention/content.py)、[输出限制](../backend/app/domain/intervention/guardrails.py) | [伴学](../backend/app/services/companion.py)、[记忆](../backend/app/services/companion_memory.py)、[检索](../backend/app/services/retrieval.py) |

按[算法算例](../../docs/algorithm/README.md)手算预期，再从[测试矩阵](../../docs/testing/README.md)选择回归。数据库索引、会话校验和模型请求分别由仓储、API 和集成层处理。
