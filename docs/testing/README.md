# 回归用例与需求追踪

[运行命令](../../tests/README.md) · [本次执行记录](verification.md) · [功能状态](../requirements/implementation-status.md) · [用户试用](../../tests/owlowlgoagent_demo_user_test/README.md)

按 `f5625ec` 的业务行为整理。编号 R01–R10 供本次回归使用，原 TC、IT、AC 编号继续保留。每行是场景集合，结果需按具体测试和环境判定。

| 场景 | 前置条件与操作 | 预期结果 | 对应自动化 |
| --- | --- | --- | --- |
| R01 账号与隔离 | 新账号注册、退出、重新登录，再切换另一账号查询学习信息 | 会话按账号生效，未登录不能读取进度，两人记录隔离 | [认证](../../code/backend/tests/integration/test_auth.py) · [进度](../../code/backend/tests/integration/test_learning.py) |
| R02 读写前测 | 保存部分作答，刷新，逐题答完或标记跳过，提交并重测 | 原顺序和草稿恢复，阅读分档与书写分列，旧报告仍可查 | [前测接口](../../code/backend/tests/integration/test_pretest.py) · [前测页面](../../code/frontend/tests/pretest.test.ts) |
| R03 规则计划 | 旅游方向每天 30 分钟生成候选，更新偏好后尝试接受旧候选，再用新版本接受 | 过期候选拒绝，预算和先修满足，新计划可重放 | [计划](../../code/backend/tests/integration/test_planning.py) · [调度](../../code/backend/tests/unit/test_scheduler.py) |
| R04 课程恢复 | 已有正文，重复生成、预览后放弃、选用另一版，再恢复兼容计划 | 相同上下文复用，预览不覆盖当前正文，历史位置和成绩可回看 | [正文与历史](../../code/backend/tests/integration/test_lessons.py) · [页面](../../code/frontend/tests/generated-lesson.test.ts) |
| R05 个人试卷 | 已选正文，模拟无资料和无效生成结果，再重复取题 | 回退到完整内置卷，复用已冻结内容，个人题不进入共享题库 | [试卷](../../code/backend/tests/integration/test_lesson_quiz.py) · [单元页面](../../code/frontend/tests/server-unit.test.ts) |
| R06 判分与后测 | 重放同一提交、尝试更换答案，单元重做到全对，验证内置后测 5/10 和 6/10 | 不重复计分，重放不可改答案，单元全对通过，后测通过分界为 60 分 | [小测](../../code/backend/tests/integration/test_unit_quiz.py) · [完整学习](../../code/backend/tests/integration/test_learning_flow.py) |
| R07 画像与变式 | 同一题源先错、做变式、正式改对，读取画像和队列 | 变式单列，原题正式改对才移出，重复作答不增加独立证据 | [个性化](../../code/backend/tests/integration/test_personalization.py) · [变式页面](../../code/frontend/tests/variant.test.ts) |
| R08 伴学记忆 | 在同一单元追问、换单元、删除记忆，模拟正在生成的摘要迟到 | 受上下文约束，旧任务不能写回已删除记忆，其他账号不能访问 | [记忆](../../code/backend/tests/integration/test_companion_memory.py) · [伴学交互](../../code/frontend/tests/companion.test.ts) |
| R09 检索 | 注入空命中、错误引用和检索异常。真实索引另测版本发布、撤销和过滤 | 不伪造资料，空命中与故障区分，撤销后不能再次引用旧内容 | [模拟与联调](../../code/backend/tests/integration/test_companion_rag.py) · [真实向量](../../code/backend/tests/integration/test_mongo_rag.py) |
| R10 共享题库 | 授权账号导入、确认、审核、发布和停用，普通学习者尝试管理 | 错行有报告，草稿不能作为已发布题组卷，学习者不能管理题库 | [导入](../../code/backend/tests/integration/test_content_import.py) · [题库](../../code/backend/tests/integration/test_question_bank.py) |

## 保留的过程材料

- [全功能 TC / IT](owlowlgo-test-cases.md)、[内容组细则](c-group-content-test-cases.md)、[第 11 周用例](week-11-test-cases.md)保留原始数据和编号。
- [迭代验收清单](iteration-01-acceptance.md)包含历史验收条件与签收字段。自动化通过不能代填签收。
- [助手历史自测](ai-assistant-results.md)记录当时模型与存储环境。本轮离线结果单列。
