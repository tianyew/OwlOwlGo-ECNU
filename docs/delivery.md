# 仓库结构核对与交付清单

2026-12-17 对照课程图片检查 `gjx` 分支的 `f5625ec`。下表区分原有材料、本次文档整理和仍需实测的事项。可从[项目首页](../README.md)启动应用，从[文档索引](README.md)查阅专题。

| 图片要求 | 整理前的差异 | 交付位置与核对方式 |
| --- | --- | --- |
| `docs/requirements/` | 四份规格齐全，状态表停在早期拼音原型 | [问题](requirements/problem_definition.md) · [功能](requirements/functional_spec.md) · [非功能](requirements/nonfunctional_spec.md) · [故事](requirements/user_stories.md) · [实现与缺口](requirements/implementation-status.md) |
| `docs/algorithm/` | 已有论文调研，排课、检索与画像规则分散 | [选型依据](algorithm/research.md) · [规则、算例和复杂度](algorithm/README.md) |
| `docs/software/prototype/` | 已有截图和开发卡，缺少规定目录 | [交互路径、页面状态与历史截图](software/prototype/README.md) |
| `docs/software/` | 已有架构、评审和质量报告，部署步骤分散，部分接口仍列为设想 | [架构](software/architecture.md) · [接口](software/api-contract.md) · [质量](software/code_quality.md) · [评审](software/code_review.md) · [部署](software/deployment.md) |
| `docs/mgmt/` | 已有计划，历史 A–E 分组与后期功能分工并存 | [责任与交接](mgmt/README.md) · [沟通](mgmt/communication_mgmt_plan.md) · [风险](mgmt/risk_mgmt_plan.md) |
| `docs/retrospection/` | 只有写作约定 | [基于提交和测试的迭代复盘](retrospection/2026-12-17-learning-loop.md) |
| `code/backend/`、`code/frontend/` | 源码和模块测试齐全 | [FastAPI](../code/backend/README.md) · [Vue](../code/frontend/README.md) |
| `code/core_engine/` | 规则由后端直接导入，未独立打包 | [核心引擎索引](../code/core_engine/README.md)只含文档，链接实际实现，保留现有导入路径 |
| `tests/unit/`、`tests/integration/` | 有测试，说明只列部分场景 | [单元](../tests/unit/README.md) · [集成](../tests/integration/README.md) · [浏览器](../tests/e2e/README.md) · [本次执行记录](testing/verification.md) |
| `tests/XXXagent_demo_user_test` | 没有独立的用户测试任务与记录表 | 将示例的 XXX 替换为项目名，使用 [owlowlgoagent_demo_user_test](../tests/owlowlgoagent_demo_user_test/README.md)。真人结果待采集 |

## 验收边界

- 源码、测试程序、依赖、脚本、CI 与容器配置均维持原位。保留 `docs/adr`、`docs/testing`、`figures`、`infrastructure` 等已有扩展目录和历史证据。
- 先按[当前测试矩阵](testing/README.md)核对功能，再查带日期的原型、旧计划与扫描报告。历史成绩只对应当时的代码和环境。
- 结构齐全只能说明找得到交付物。真实数据库和向量索引、在线模型质量、性能与目标用户完成率各自需要独立证据。
