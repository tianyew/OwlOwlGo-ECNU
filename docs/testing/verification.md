# 2026-12-17 文档整理回归记录

基线 `gjx` / `f5625ec`。使用 Git 跟踪文件的临时副本、现有 Python 3.12.16 虚拟环境和复制的前端依赖（Node.js 26.10.0）。未复制个人 `.env`、业务数据或旧构建产物。构建、临时日志及测试数据留在隔离环境。命令见[测试说明](../../tests/README.md)。

| 检查 | 实际执行 | 本次结果 |
| --- | --- | --- |
| 后端离线 | 根目录 `python scripts/run_offline_backend_tests.py -q` | 376 通过，45 跳过 |
| 根目录规则与场景 | `python -m pytest -c tests/pytest.ini tests/unit tests/integration -q` | 33 通过 |
| 前端 | `code/frontend` 内 `npm test` | 10 个文件，111 通过 |
| 类型与生产构建 | `code/frontend` 内 `npm run build` | vue-tsc 与 Vite 均成功 |
| 浏览器 | `python -m pytest -c tests/pytest.ini tests/e2e -q` | 2 通过，包含基础课程与模拟生成两条路径 |
| 后端静态检查 | `code/backend` 内 `python -m ruff check app tests` | 通过 |
| Compose 结构 | 干净副本内 `docker compose --env-file .env.example -f infrastructure/compose.yaml config --quiet` | 模板解析通过，未启动容器 |

共 522 项自动化测试通过。最初运行时，受限环境不允许绑定本机端口，导致两项本地向量客户端测试和两条浏览器流程无法启动。允许临时端口后重跑对应套件，结果如上。运行中有 pytest 重写、Starlette TestClient 兼容和 Node 本地存储提示，未造成用例失败。

## 文档与实现核对

- 逐项比对 [API 表](../software/api-contract.md)与 FastAPI 生成的 OpenAPI，37 个方法和路径组合均能找到对应操作。该检查不验证所有请求体与返回值。
- 在隔离副本直接调用评分、排课和题源统计函数。[算法说明](../algorithm/README.md)中的阅读算例得到第 2 档，每天 60 分钟的安排为 45 / 45 / 20 分钟，重复题算例首次 50 分、最近 100 分、独立题源 2 个。
- 检查 Markdown 相对链接和章节锚点、图片要求中的交付路径及 Git 非 Markdown 文件。同步文档后再次运行根目录单元与场景用例、前端测试、构建和 Compose 模板解析，结果一致。

## 证据边界

- 按离线报告的跳过原因，32 项缺 `OWL_TEST_MONGODB_URI`，7 项缺 `OWL_TEST_VECTOR_URI`，6 项缺 `OWL_TEST_DATABASE_URL`。按首次缺少的条件分组，部分测试需要多个服务。未验证真实副本集事务、向量索引或 pgvector 迁移。
- [浏览器用例](../../tests/e2e/README.md)实际启动 Vue 与 FastAPI 并完成注册、前测、计划、小测和刷新。模型与检索采用固定响应，无法证明在线供应商、课程语义质量或生产服务可用性。
- 未执行线上部署、全新依赖安装、负载测试、真机试用或[真人可用性测试](../../tests/owlowlgoagent_demo_user_test/README.md)。历史签审和用户完成率保持原状态。
