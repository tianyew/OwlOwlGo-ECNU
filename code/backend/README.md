# Backend

OwlOwlGo 后端使用 FastAPI、Pydantic；账号已支持 PyMongo 与 MongoDB 副本集。注册、会话替换与多键限流使用事务。学习状态、正式作答、前测历史、内容、计划、伴学和 RAG 已接入 MongoDB；RAG 使用真实 Vector Search。历史数据不会随代码自动导入，切换步骤与验收边界见[迁移运行说明](../../docs/software/mongodb-migration-runbook.md)。PostgreSQL账号仓储与建表工具已删除，JSON账号适配保留作测试与导入兼容；旧PostgreSQL账号仅支持只读导入。

注册、登录、会话查询和退出已实现。课程目录、全部前测/单元/后测的判分、幂等提交、草稿恢复和证据画像也已实现，见[完整学习链路](../../docs/software/server-unit-demo.md)。MongoDB 启动、配置、导入和测试入口见[账号说明](../../docs/software/accounts.md)；RAG操作见[PostgreSQL RAG说明](../../docs/software/current-storage-runtime.md)。真实 MongoDB 测试需指定 `OWL_TEST_MONGODB_URI`，使用 `pytest --mongo` 可强制要求测试环境。

采用分层结构：

- `app/api/`：HTTP 路由、依赖和版本入口；
- `app/core/`：配置、安全、日志和通用基础设施；
- `app/domain/`：不依赖 Web 框架的核心学习领域规则；
- `app/services/`：应用用例编排；
- `app/db/`：数据库会话、模型和仓储实现；
- `app/schemas/`：输入输出数据结构；
- `app/integrations/`：LLM 等外部服务适配；
- `tests/`：后端自动化测试。

公共身份与同源校验位于 `api/dependencies.py`，账号数据结构位于 `schemas/auth.py`，
路由由 `api/router.py` 聚合。JSON 仓储共用 `db/json_store.py` 的锁和原子写入，
账号与学习仓储互不继承。分析证据和指纹位于 `domain/learner/evidence.py`。
实际调用关系、现存边界和后续调整顺序见[当前代码架构](../../docs/software/code-architecture.md)。

## 本地阅读题库后测

在启动后端的 PowerShell 中设置增强版题库的实际路径：

```powershell
$env:OWL_LOCAL_POSTTEST_BANK = 'C:\path\成人二语汉语学习抽样题库_700篇_增强版.json'
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

后测按方向选取 10 道格式可解析的单选题，每篇材料最多一题。题量不足时，该方向会提示没有可用试卷。题目按内容标识生成固定试卷，可恢复同版草稿。请在有未交卷草稿时保留同一份题库配置。已有提交的报告继续从原结果快照读取。未设置此变量时使用内置演示题。该入口用于本地验收，原始题库放在仓库外。

## 日志

启动后端后，应用日志同时输出到控制台和 `code/backend/logs/app.log`，目录自动创建。
日志包含时间、级别、模块、启动/停止事件，以及请求的方法、路由模板、状态码和耗时。
请求日志不记录请求体、查询参数、Cookie 或 Authorization；异常记录调用栈和类型，省略可能包含数据库参数等敏感信息的异常消息。
Uvicorn 和第三方库保留原有日志配置，不写入此应用日志文件。

在 `code/backend/.env` 中可设置 `OWL_LOG_FILE`（相对路径以后端目录为基准）、
`OWL_LOG_LEVEL`（默认 `INFO`，支持 `DEBUG/INFO/WARNING/ERROR/CRITICAL`）、
`OWL_LOG_MAX_BYTES`（默认 10 MiB）和 `OWL_LOG_BACKUP_COUNT`（默认 5）。
达到大小上限后自动轮转为 `app.log.1` 等文件；日志目录已被 Git 忽略。
当前文件轮转适用于单进程后端；多 worker 部署时应为每个进程配置独立文件或使用集中日志服务。
Docker 中如需保留日志，可将 `OWL_LOG_FILE` 设为 `/app/local-data/logs/app.log`，使用现有持久卷。

业务代码使用模块名获取 logger，避免在日志消息中加入密码、令牌或用户提交的内容：

```python
import logging

logger = logging.getLogger(__name__)
logger.info("assessment_completed")
```


## RAG 教学知识检索

已实现独立的入库/检索服务和OpenAI兼容Embedding适配器；默认使用 MongoDB Vector Search；PostgreSQL 适配仅用于显式兼容与迁移对照。默认关闭，需显式初始化和配置。HTTP 提供 `POST /api/v1/knowledge/search` 检索及 `POST /api/v1/knowledge/documents` 入库；入库账号须在 `RAG_INGEST_USER_IDS` 中授权，两者复用登录鉴权。后台同学也可直接调用 `RetrievalService` 或 `IngestionService`。部署、仓储替换与验收方案见 [RAG 指南](../../docs/software/rag.md)。

调用已部署服务请看 [RAG 接口与调用方法](../../docs/software/rag-api.md)，包含完整字段、Cookie 登录、curl/Python/前端示例与错误处理。
