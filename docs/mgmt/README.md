# 项目管理与交付交接

2026-12-17。详见[五人分工与实际贡献](iteration-01-plan.md)。下表按交付内容列出核对范围，同一用例可跨多个模块，签收结果另行登记。

| 成员 | 主要交付内容 | 对应检查与剩余证据 |
| --- | --- | --- |
| 管佳欣 | 账号、MongoDB、服务端判分与画像基础、RAG、[个性化课程正文](../software/generated-lessons.md)、计划说明、[伴学检索和记忆](../software/companion-memory.md)、前后端联调与系统集成 | R01、R03–R06、R08–R09，核对课程保存、模型回退、资料引用与记忆隔离，汇总真实库和浏览器结果 |
| 钱俊 | [读写前测](../software/pretest.md)、分项诊断与应用服务器部署 | R02，核对前测恢复、部署版本和服务可用性 |
| 郑仲佑 | 后测、学习画像、错题复习、伴学护栏文件编写与测试执行 | R06–R08，核对判分、画像及[护栏测试](../testing/week-11-test-cases.md)结果 |
| 黄云舒 | 参与规则排课、计划保存和题库导入 | R03、R10 |
| 周子涵 | 参与初版伴学会话与分级提示开发 | R08 |

## 交付顺序

1. 按[状态表](../requirements/implementation-status.md)确认本版范围，使用[回归矩阵](../testing/README.md)定位脚本。反馈问题记录版本、配置开关、预期与实际、复现步骤、脱敏证据。
2. 对照[执行记录](../testing/verification.md)区分已执行、跳过和待验事项。真实数据库与线上服务按[部署说明](../software/deployment.md)分别验证。
3. 按[真人任务](../../tests/owlowlgoagent_demo_user_test/README.md)观察使用困难，将问题归到功能负责人。按[复盘](../retrospection/README.md)跟踪复测结果。

[学期计划](project-plan.md) · [学习闭环计划](learning-loop-plan.md) · [沟通计划](communication_mgmt_plan.md) · [风险登记](risk_mgmt_plan.md) · [历史签收表](../testing/iteration-01-acceptance.md)
