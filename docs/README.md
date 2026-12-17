# 项目文档与课程成果

[项目首页](../README.md) · [按图片逐项核对交付物](delivery.md) · [功能差距](requirements/implementation-status.md) · [本次回归结果](testing/verification.md)

演示项目时，先按[部署说明](software/deployment.md)启动，沿[原型路径](software/prototype/README.md)完成首个单元，再用[测试矩阵](testing/README.md)核对功能。带日期的计划、截图和扫描记录保留原版本背景。

| 分类 | 文档 | 内容 |
| --- | --- | --- |
| 需求分析 | [用户故事与验收](requirements/user_stories.md) | 初始 US-01 至 US-08 与恢复、正文选择、变式、记忆控制 |
| 交互原型 | [页面与流程](software/prototype/README.md) | 用户入口、状态迁移、桌面和手机走查、历史截图 |
| 核心规则 | [实现索引](../code/core_engine/README.md) | 定位真实领域模块、应用服务与数据读写 |
| 开发与部署 | [部署与故障排查](software/deployment.md) | 容器启动顺序、配置、就绪与回退 |
| 学习功能 | [账号](software/accounts.md) · [读写前测](software/pretest.md) · [学习演示](software/server-unit-demo.md) | 当前进入方式、测评与历史路径 |
| 测试验收 | [回归矩阵](testing/README.md) · [运行方法](../tests/README.md) · [用户试用](../tests/owlowlgoagent_demo_user_test/README.md) | 场景与自动化对应，真人结果单列 |
| 项目管理 | [沟通计划](mgmt/communication_mgmt_plan.md) · [风险计划](mgmt/risk_mgmt_plan.md) | 交接条件、风险触发与关闭依据 |
| 需求分析 | [工程问题定义](requirements/problem_definition.md) | 5W1H、目标用户、痛点与产品边界 |
| 需求分析 | [功能规格](requirements/functional_spec.md) | 角色、功能树、业务规则、领域模型与验收标准 |
| 需求分析 | [非功能需求](requirements/nonfunctional_spec.md) | 性能、可靠性、安全、隐私与 AI 质量 |
| 实现核对 | [实际功能状态](requirements/implementation-status.md) | 2026-12-17 实现范围与历史差异 |
| 开发卡片 | [真实页面对应的25张需求卡](requirements/cards/README.md) | 早期截图、区块定位、页面跳转与验收要求 |
| 迭代执行 | [五人分工与实际贡献](mgmt/iteration-01-plan.md) | 成员分工、交付内容与原计划 |
| 测试验收 | [本轮验收清单](testing/iteration-01-acceptance.md) | 历史验收编号、扩展项和签收模板 |
| 算法设计 | [算法文档说明](algorithm/README.md) | 读写评分、排课算例、画像去重、检索与复杂度 |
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
| 迭代规划 | [课程保存与个性化学习闭环](mgmt/learning-loop-plan.md) | 已落地的学习闭环与后续计划 |
| 测试结果 | [AI 助手自测](testing/ai-assistant-results.md) | 真实模型流程、MongoDB 验证、回归结果与当前边界 |
| 测试用例（全功能） | [OwlOwlGo 测试用例](testing/owlowlgo-test-cases.md) | A–E 组 + RAG；`tests/unit`、`tests/integration` |
| 软件设计 | [API 边界](software/api-contract.md) | 前测、方向、计划生成/修订与学习接口及一致性约束 |
| 软件设计 | [架构决策记录](adr/README.md) | 决策的背景、选择与影响 |
| 开发与部署 | [MongoDB迁移运行说明](software/mongodb-migration-runbook.md) | 初始化、历史导入、对账、测试、恢复与本机切换状态 |
| 开发与部署 | [MongoDB接入计划](software/mongodb-integration-plan.md) | 副本集、集合分工、事务、历史迁移、对账与回退 |
| 开发与部署 | [开发与配置指南](development.md) | 环境变量、Docker Compose 与检查命令 |
| 项目管理 | [项目计划](mgmt/project-plan.md) | 17 周安排、工作项、里程碑与风险 |
| 项目管理 | [管理文档说明](mgmt/README.md) | 计划、沟通和风险文档的维护边界 |
| 迭代复盘 | [迭代复盘](retrospection/README.md) | 课程、伴学与复习的变化、验证和待办 |


## 配套资料

[教学资料检索](software/rag.md) · [HSK 大纲处理](software/hsk-syllabus.md) · [前端设计](software/frontend-design.md) · [题库与认知标签](software/question-bank-bloom-methodology.md) · [架构决策](adr/README.md)

日常讨论与纪要使用 Wiki，任务与缺陷使用 Issues/Projects。提交规范见[贡献指南](../CONTRIBUTING.md)。
