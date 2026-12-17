# 根目录 API 场景

在[隔离测试环境](../README.md)从根目录执行 `python -m pytest -c tests/pytest.ini tests/integration -q`。通过 FastAPI TestClient、临时账号文件与内存内容库运行。

| 顺序 | 场景与预期 |
| --- | --- |
| 1 | [注册与登录](test_scenario_auth.py)后退出，会话状态改变 |
| 2 | [前测](test_scenario_assessment.py)未登录不可提交，合法提交更新进度 |
| 3 | [学习进度](test_scenario_learning_progress.py)可读取课程状态，JSON 模式伴学不可用 |
| 4 | [IT-SCN-01](test_scenario_learning_plan.py)保存偏好、生成并接受计划 |
| 5 | [IT-FULL-01](test_scenario_full_journey.py)从新账号走到已接受的旅游计划，检查进度里的方向 |

以上场景使用兼容测评。16 题读写流程另见[前测集成测试](../../code/backend/tests/integration/test_pretest.py)和[浏览器主流程](../e2e/README.md)。真实事务另跑[模块集成测试](../../code/backend/tests/integration/README.md)。
