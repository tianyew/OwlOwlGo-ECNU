# Cross-system tests

该目录保存跨前后端测试资产：

- `e2e/`：完整用户流程；
- `contract/`：前后端 API 契约；
- `fixtures/`：去标识化、可公开的测试数据；
- `ai-evaluation/`：AI 内容正确性、难度、格式和提示泄露评测集。

前后端内部单元与集成测试分别放在 `code/backend/tests/` 和 `code/frontend/tests/`，按课程建议就近维护。当前目录主要为测试说明与占位结构，尚无完整测试用例。

数据库目标统一为MongoDB：业务端到端测试连接真实API和隔离副本集数据库，RAG测试另需可用的Vector Search环境。每个fixture创建并只清理自己的测试库；外部模型可模拟，存储、唯一约束和事务不能全部用mock代替。MongoDB测试基础尚未实现，旧数据库测试通过不代表新方案通过；详见[验收标准](../docs/testing/iteration-01-acceptance.md)。

