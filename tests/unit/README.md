# 根目录单元与边界测试

从仓库根目录使用后端虚拟环境执行 `python -m pytest -c tests/pytest.ini tests/unit -q`。安装和隔离条件见[总入口](../README.md)。

| 文件 | 代表输入与断言 |
| --- | --- |
| [偏好](test_preferences_equivalence.py) | 10、30、120 分钟接受，9、121 和 30.5 拒绝，目标去空白后不能为空 |
| [调度](test_scheduler_core.py) | 预算过小拒绝，任一天不超预算 |
| [导入](test_import_validation.py) · [发布](test_bank_rules.py) | 不合法的标准、答案索引和表头被拒绝，缺解析不能发布 |
| [课程目录](test_content_catalog.py) · [前测蓝图](test_pretest_blueprint.py) | 公开方向可读，未知测验拒绝，题目有类型和 ID |
| [画像](test_learner_profile.py) | 空记录和首次正式证据可区分 |
| [应用配置](test_app_configuration.py) | 关闭 RAG 后未装配检索服务。此项会建立测试应用 |

更多规则用例见[后端单元目录](../../code/backend/tests/unit/)与[内容组用例](../../docs/testing/c-group-content-test-cases.md)。
