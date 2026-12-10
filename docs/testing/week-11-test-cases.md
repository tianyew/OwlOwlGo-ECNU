# OwlOwlGo 第 11 周补充用例与验收记录

范围涵盖账号、前测、规划、课程小测、后测、画像、复习与题库。后端使用 pytest，前端组件使用 Vitest，关键业务路径使用 Chromium。用例文档按等价类、边界值和场景法组织。[参考用例](https://github.com/bettermorn/AIAgent/blob/main/code/IndustryAgent/HealthAssistant/HealthAssistant-%E6%B5%8B%E8%AF%95%E7%94%A8%E4%BE%8B.md)

全项目基础用例见 [OwlOwlGo 测试用例总表](owlowlgo-test-cases.md)。本页聚焦后测判分、画像与复习规则、浏览器流程及伴学护栏。

| 编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 | 对应代码 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| UT-01 | 选项索引等价类与边界 | 四选一作答模型 | 逐组创建作答对象并检查校验结果 | 合法整数 0、1、3；越界整数 -1、4；字符串“1”、布尔值、1.5 | 合法组保留原索引，越界组和非法类型组均拒绝 | 高 | `test_learning_rules.py::test_valid_choice_index`、`test_invalid_choice_index` |
| UT-04 | 实际选项数量边界 | 一道三选一题 | 调用题目级作答校验 | 索引 2、3 | 2 通过，3 拒绝 | 高 | `test_learning_rules.py::test_choice_must_exist_on_that_question` |
| UT-05 | 后测通过线 | 内置 10 题后测 | 构造三组完整答案并判分 | 分别答对 5、6、7 题 | 得 50、60、70 分，后两组通过 | 高 | `test_learning_rules.py::test_posttest_score_boundary` |
| UT-06 | 漏答和卷外题 | 内置后测 | 调用正式判分 | 空作答、未知题号 | 两组均拒绝 | 高 | `test_learning_rules.py::test_reject_incomplete_or_foreign_answers` |
| UT-07 | 画像证据量边界 | 构造不同来源题的作答 | 调用画像统计 | 0、1、2、4、5 道题 | 依次未测、证据不足、初步、初步、较多。0 道时分数为空 | 中 | `test_learning_rules.py::test_profile_evidence_boundaries` |
| UT-08 | 重做同一道题 | 同一来源题有两次作答 | 按先后顺序统计 | 先错后对 | 独立题 1、重复 1，首次 0 分、最近 100 分 | 高 | `test_learning_rules.py::test_retry_preserves_first_evidence` |
| UT-09 | 针对性错题排序 | 两组均有至少两道独立题 | 分别生成时间排序及画像排序队列 | 应用格 0/2，理解格 1/2 且答错较晚 | 时间排序先展示理解题，画像排序先展示应用题，理由含 0/2 | 中 | `test_learning_rules.py::test_targeted_review_prioritizes_weaker_cell` |
| IT-05 | 后测报告与错题回归 | 已完成前测并选旅游方向 | 交第一卷、再次后测纠正错题、回看第一卷 | 第一卷全错，第二卷全对 | 第一卷仍为 0 分，纠正后错题移出队列，其他账号读取第一卷返回 404 | 高 | `test_learning_flow.py::test_old_posttest_report_and_latest_wrong_queue` |
| E2E-01 | 从注册到完成单元 | Chromium 与独立的本地前后端 | 注册并登录、提交前测、选择方向并接受计划、答题、刷新课程页 | 前测用跳过选项，旅游方向、每天 30 分钟，单元答案按测试题库 | 小测 100 分，完成进度为 1/5，刷新后仍为 1/5 | 高 | `tests/e2e/test_learning_journey.py::test_registration_pretest_plan_and_unit_completion` |

后端用例位于 `code/backend/tests/unit/` 和 `code/backend/tests/integration/`。浏览器用例使用临时账号与学习数据，进程结束后关闭测试服务。

## 覆盖率与复跑

### 伴学护栏回归

| 编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 | 对应代码 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| IT-G01 | 聊天输入护栏 | 本人独立练习会话已开启 | 发送聊天事件，再发送普通学习问题 | 明确要求忽略规则、索取系统指令、带合成凭据的消息和正常问路问题 | 前三组返回 422，模型调用为零、会话数据保持原值。普通问题正常调用模型 | 高 | `test_companion.py::test_chat_guardrail_blocks_before_calling_model` |
| IT-G02 | 模型输出护栏 | 模型替身返回结构正确的提示 | 请求提示，检查反馈来源及等级 | 提示包含合成凭据 | 返回同等级备用提示，模型调用一次 | 高 | `test_companion.py::test_invalid_model_output_falls_back_without_double_upgrades` |

护栏沿用“生成前检查输入、展示前检查输出”的结构。当前检测针对明确的规则覆写、内部信息请求和部分凭据格式。现有反馈校验继续检查题目绑定、知识点和答案泄露。[护栏结构参考](https://github.com/bettermorn/TCMRxAgent/blob/main/agent/tcmagent/core/guardrails.py)

本地测量范围为整个后端领域层 `app.domain`，合计覆盖率采用语句与分支一起统计。这个口径包括前测、后测评分、题库规则、画像和规划等领域模块。

| 验证项 | 实测结果 |
| --- | --- |
| 后端 pytest | 173 通过，14 跳过 |
| 仓库根目录单元及接口测试 | 33 通过 |
| 后端领域层覆盖率 | 74.21%，通过 60% 门槛 |
| 前端 Vitest | 61 通过 |
| Chromium 端到端 | 1 通过，刷新后保留单元进度 |

从仓库根目录复跑，先安装前端依赖和后端测试依赖：

```powershell
npm --prefix code/frontend ci
python -m venv code/backend/.venv
code/backend/.venv/Scripts/python.exe -m pip install -e './code/backend[dev,e2e]'
code/backend/.venv/Scripts/python.exe -m playwright install chromium
Push-Location code/backend
.\.venv\Scripts\python.exe -X utf8 -m pytest -q --cov=app.domain --cov-branch --cov-report=term-missing --cov-fail-under=60
Pop-Location
code/backend/.venv/Scripts/python.exe -X utf8 -m pytest -c tests/pytest.ini tests/unit tests/integration -q
npm --prefix code/frontend test
code/backend/.venv/Scripts/python.exe -X utf8 -m pytest -q tests/e2e/test_learning_journey.py
```

后端跳过项要与通过项分开记录。需要联调真实 MongoDB 或 PostgreSQL 时，使用仓库针对数据库环境的测试配置再跑对应测试。

浏览器用例在“生成安排”和提交小测等环节使用键盘操作。实测发现默认窗口尺寸下，AI 伴学浮钮可能遮挡“生成安排”的鼠标点击点，可单独复现并检查页面布局。
