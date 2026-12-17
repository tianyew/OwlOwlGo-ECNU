# 测试入口

[回归矩阵](../docs/testing/README.md) · [最近执行记录](../docs/testing/verification.md) · [真人试用](owlowlgoagent_demo_user_test/README.md)

| 层次 | 入口 | 覆盖范围 |
| --- | --- | --- |
| 规则与 API 场景 | [unit](unit/README.md) · [integration](integration/README.md) | 根目录等价类、边界、模块衔接 |
| 模块回归 | [后端](../code/backend/tests/) · [前端](../code/frontend/tests/) | 领域规则、仓储、接口、Vue 组件与交互 |
| 浏览器 | [e2e](e2e/README.md) | Chromium、Vite、FastAPI，临时数据与模拟模型 |
| 人工验收 | [用户任务](owlowlgoagent_demo_user_test/README.md) | 独立完成率、卡点和口头反馈 |
| 补充材料 | [契约](contract/README.md) · [评测](ai-evaluation/README.md) · [样例](fixtures/README.md) | 目前是约定，未形成三个独立自动化套件 |

## 本机回归

先按[开发指南](../docs/development.md)安装前后端依赖。下列命令从仓库根目录运行，Python 使用后端虚拟环境。运行根目录测试前选用隔离的开发副本，不带真实密钥、业务连接和本地数据。`tests/pytest.ini` 默认只收集根目录 unit 和 integration。

```bash
source code/backend/.venv/bin/activate
python scripts/run_offline_backend_tests.py -q -rs
python -m pytest -c tests/pytest.ini tests/unit tests/integration -q
(cd code/backend && python -m ruff check app tests)
(cd code/frontend && npm test && npm run build)
```

[离线脚本](../scripts/run_offline_backend_tests.py)清除服务配置并隔离后端启动文件。向量客户端测试会绑定本机随机端口。浏览器需另装 [Playwright 与 Chromium](e2e/README.md)。

## 数据库回归

用专用测试部署配置 `OWL_TEST_MONGODB_URI`（副本集）、`OWL_TEST_VECTOR_URI`（真实 Vector Search）和 `OWL_TEST_DATABASE_URL`（兼容 pgvector）。进入 `code/backend` 运行 `python -m pytest -q -rs --mongo --vector`。不要使用离线脚本执行此组。前两个开关会要求对应连接，旧库测试是否运行仍要看跳过原因。核对[测试夹具](../code/backend/tests/conftest.py)和 [CI 环境](../.github/workflows/ci.yml)，禁止指向业务库。
