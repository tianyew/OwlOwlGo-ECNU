# 项目文档与课程成果

> 2026-12-09：默认存储已统一为 MongoDB（含 Vector Search）。实现、真实数据库验收、本机切换及待处理事项见[迁移运行说明](software/mongodb-migration-runbook.md)。

[返回项目首页](../README.md)

本目录保存随代码版本维护的正式文档。详细功能、设计和项目管理信息通过下列入口查看。

| 分类 | 文档 | 内容 |
| --- | --- | --- |
| 需求分析 | [工程问题定义](requirements/problem_definition.md) | 5W1H、目标用户、痛点与产品边界 |
| 需求分析 | [功能规格](requirements/functional_spec.md) | 角色、功能树、业务规则、领域模型与验收标准 |
| 需求分析 | [非功能需求](requirements/nonfunctional_spec.md) | 性能、可靠性、安全、隐私与 AI 质量 |
| 实现核对 | [实际功能状态](requirements/implementation-status.md) | 2026-11-16代码与测试基线、需求差距、本轮处置 |
| 开发卡片 | [真实页面对应的25张需求卡](requirements/cards/README.md) | 当前页面截图、区块定位、跳转图片、具体开发与验收 |
| 迭代执行 | [本轮五人页面分工](mgmt/iteration-01-plan.md) | 按需求包分工、登录首页、前测诊断、方向规划、单元伴学、画像复习的按钮级分工与数据库配套 |
| 测试验收 | [本轮验收清单](testing/iteration-01-acceptance.md) | 35项验收、页面串联、统一测试规则、全局门禁与签收模板 |
| 算法设计 | [算法文档说明](algorithm/README.md) | 调研、策略与参数文档的维护要求 |
| 算法设计 | [RockStartIT AI Tutor 论文调研](algorithm/research.md) | 课程知识库、教学控制、用户评价、研究局限与项目启示 |
| 软件设计 | [系统架构与技术方案调研报告](software/architecture.md) | 正式学习流程、核心技术选型、上下文/记忆/恢复实现、历史自学提案 |
| 软件设计 | [当前代码架构](software/code-architecture.md) | 实际模块、调用关系、结构调整及后续维护边界 |
| 代码质量 | [代码质量检查与重构](software/code_quality.md) | 静态扫描截图、Top 5 重构、前后指标与回归证据 |
| 代码评审 | [代码评审记录](software/code_review.md) | 课程七项检查、可复现问题、整改建议与签审要求 |
| 软件设计 | [页面与功能设计](software/product-design.md) | 页面结构、用户旅程、功能优先级 |
| 软件设计 | [数据模型](software/data-model.md) | 方向、诊断、计划修订、汉语内容、学习事件与复习关系 |
| 接口调用 | [DeepSeek API 配置](software/deepseek-api.md) | 学习功能与 AI 伴学的环境变量、部署验证、调用参数和排查步骤 |
| 接口调用 | [RAG 接口与调用方法](software/rag-api.md) | 入库授权、自动切片入库、检索参数、curl/Python/前端调用与联调验收 |
| 助手模块 | [AI 学习助手](software/ai-assistant.md) | 独立练习、模型配置、提示与重试、MongoDB 初始化和接口 |
| 规划说明 | [AI 说明与重试](software/planning-explanation.md) | 证据引用校验、规则回退原因、缓存与主动重试 |
| 伴学记忆 | [上下文与记忆 A+B](software/companion-memory.md) | 近期对话、明确偏好、摘录摘要、任务恢复、删除与升级 |
| 课程生成 | [个性化课程正文](software/generated-lessons.md) | 前测驱动的单元正文生成、校验、保存、展示与失败重试 |
| 迭代规划 | [课程保存与个性化学习闭环](mgmt/learning-loop-plan.md) | 规划草案，涵盖版本恢复、二次确认、能力画像和教学反馈试点 |
| 测试结果 | [AI 助手自测](testing/ai-assistant-results.md) | 真实模型流程、MongoDB 验证、回归结果与当前边界 |
| 测试用例（全功能） | [OwlOwlGo 测试用例](testing/owlowlgo-test-cases.md) | A–E 组 + RAG；`tests/unit`、`tests/integration` |
| 软件设计 | [API 边界](software/api-contract.md) | 前测、方向、计划生成/修订与学习接口及一致性约束 |
| 软件设计 | [架构决策记录](adr/README.md) | 决策的背景、选择与影响 |
| 开发与部署 | [MongoDB迁移运行说明](software/mongodb-migration-runbook.md) | 初始化、历史导入、对账、测试、恢复与本机切换状态 |
| 开发与部署 | [MongoDB接入计划](software/mongodb-integration-plan.md) | 副本集、集合分工、事务、历史迁移、对账与回退 |
| 开发与部署 | [开发与配置指南](development.md) | 环境变量、Docker Compose 与检查命令 |
| 项目管理 | [项目计划](mgmt/project-plan.md) | 17 周安排、工作项、里程碑与风险 |
| 项目管理 | [管理文档说明](mgmt/README.md) | 计划、沟通和风险文档的维护边界 |
| 迭代复盘 | [复盘文档说明](retrospection/README.md) | 迭代结果、问题与改进的记录要求 |

## 仓库职责与课程结构对应

参考课程的[成果目录建议](https://github.com/bettermorn/IntelligentSWEPractice#课程成果)，本仓库按文档、源码和测试职责组织：

| 职责 | 本仓库位置 | 维护约定 |
| --- | --- | --- |
| 需求文档 | `docs/requirements/` | 修改需求时同步更新规格与验收标准 |
| 算法文档 | `docs/algorithm/` | 保存调研、方案比较、策略说明和参数依据 |
| 软件设计 | `docs/software/`、`docs/adr/` | 架构说明与重要决策分别维护 |
| 项目管理 | `docs/mgmt/`、Issues/Projects | 计划记录里程碑，任务状态在协作平台维护 |
| 迭代复盘 | `docs/retrospection/` | 每次迭代追加结果与可跟踪的改进项 |
| 前后端源码 | `code/frontend/`、`code/backend/` | 各自维护依赖、启动命令与模块说明 |
| 核心规则 | `code/backend/app/domain/` | 规划中的纯领域逻辑不依赖 Web 框架 |
| 模块测试 | `code/backend/tests/`、`code/frontend/tests/` | 就近维护各模块的单元与集成测试 |
| 跨系统测试 | `tests/` | 端到端、API 契约、AI 评测与合成数据 |
| 图表 | `figures/` | 同时保留图表与可编辑源文件 |
| 部署与脚本 | `infrastructure/`、`scripts/` | 配置与辅助工具各自维护 |

算法调研、原型和复盘的具体成果随课程阶段补充，新增时同步登记本索引。当前已有可执行前后端业务与测试，部分领域及跨系统测试仍为骨架；实际状态以[功能状态核对](requirements/implementation-status.md)为准，目录存在不代表相关功能已经完成。

课程示例中的 `core_engine/` 职责目前由 `code/backend/app/domain/` 承担；纯领域逻辑集中在这里，数据库访问和 Web 编排放在后端其他层。后续出现独立复用需求时再拆分核心引擎。

会议纪要、FAQ、学习资料和过程讨论使用 GitHub Wiki。文档协作规则见[贡献指南](../CONTRIBUTING.md)。


- [RAG 基础模块与调用指南](software/rag.md)：MongoDB Vector Search迁移、资料入库、共享检索服务和接口契约。
