# 应用服务

API 路由将当前账号和应用依赖传给服务，纯规则见[领域模块](../domain/)，持久化见[仓储](../db/repositories/README.md)。

| 用例 | 主要入口 |
| --- | --- |
| 测评分析 | [事件分派](agents/dispatcher.py)、[拼音分析](agents/assessment.py)、[开放写作](agents/pretest.py) |
| 学习计划 | [候选、说明、接受与恢复](planning.py)、[课程历史](course_library.py) |
| 单元生成 | [正文与版本](lessons.py)、[HSK 材料](hsk_materials.py)、[正文小测](lesson_quiz.py) |
| 错题练习 | [变式题与独立判分](review_variants.py) |
| 小鸮 | [练习会话](companion.py)、[上下文](companion_context.py)、[记忆与后台任务](companion_memory.py)、[教学资料](companion_retrieval.py) |
| 知识库 | [入库检索](retrieval.py)、[运维命令](knowledge_cli.py) |

模型客户端和向量适配位于 [integrations](../integrations/)。测试时区分外部模型替身、临时存储与真实数据库，见[验证说明](../../../../docs/testing/verification.md)。
