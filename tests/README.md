# Cross-system tests

该目录保存跨前后端测试资产：

- `e2e/`：完整用户流程；
- `contract/`：前后端 API 契约；
- `fixtures/`：去标识化、可公开的测试数据；
- `ai-evaluation/`：AI 内容正确性、难度、格式和提示泄露评测集。

前后端内部单元与集成测试分别放在 `code/backend/tests/` 和 `code/frontend/tests/`，按课程建议就近维护。

**C 组课程交付（本周）**

| 资产 | 路径 |
| --- | --- |
| **全功能**测试用例文档 | [owlowlgo-test-cases.md](../docs/testing/owlowlgo-test-cases.md) |
| C 组细则 | [c-group-content-test-cases.md](../docs/testing/c-group-content-test-cases.md) |
| 单元测试（等价类/边界值/核心逻辑） | `tests/unit/` |
| 场景法集成测试 | `tests/integration/` |

在仓库根目录执行：`python -m pytest -c tests/pytest.ini tests/unit tests/integration -q`（需先安装 `code/backend` 开发依赖）。

数据库目标统一为MongoDB：业务端到端测试连接真实API和隔离副本集数据库，RAG测试另需可用的Vector Search环境。每个fixture创建并只清理自己的测试库；外部模型可模拟，存储、唯一约束和事务不能全部用mock代替。MongoDB测试基础尚未实现，旧数据库测试通过不代表新方案通过；详见[验收标准](../docs/testing/iteration-01-acceptance.md)。

