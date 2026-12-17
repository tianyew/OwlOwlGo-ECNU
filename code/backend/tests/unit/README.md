# 后端单元测试

从仓库根目录激活后端开发环境后运行 `python scripts/run_offline_backend_tests.py tests/unit -q`，脚本切换至后端目录。与根目录的[课程规则测试](../../../../tests/unit/README.md)分别收集。

- [排课](test_scheduler.py)、[说明证据](test_plan_explanation.py)、[学习规则](test_learning_rules.py)与 [HSK 材料](test_hsk_syllabus.py)。
- [云端向量协议](test_cloud_embedding.py)、[本机向量代理](test_local_embedding.py)、[材料检索](test_retrieval.py)及[伴学模型](test_companion_model.py)。本机代理测试需要临时回环端口。
- [配置](test_account_configuration.py)、[日志](test_logging.py)、[文件兼容](test_json_storage.py)、[质量边界](test_quality_boundaries.py)和[重构回归](test_sonar_refactoring.py)。
