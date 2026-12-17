# 本地部署与运行验收

适用版本 `f5625ec`。本页按仓库的 [Compose](../../infrastructure/compose.yaml)、[网关](../../infrastructure/nginx/default.conf)和[应用工厂](../../code/backend/app/main.py)说明本地单机部署。直接修改前后端时可选[开发模式](../development.md)。生产环境的多节点、TLS、容量和恢复另见[部署约定](../../infrastructure/deployment/README.md)。

## 1. 准备环境

需要 Docker 与支持当前 Compose 文件的 Docker Compose。以下命令在仓库根目录执行，示例为 macOS / Linux。若已有环境文件，先核对目标库并保留原配置。

```bash
test -f .env || cp .env.example .env
test -f code/backend/.env || cp code/backend/.env.example code/backend/.env
```

| 文件 | 首次配置 | 易混淆的地方 |
| --- | --- | --- |
| [根模板](../../.env.example) → `.env` | 将 `MONGO_ROOT_PASSWORD` 与 `MONGO_APP_PASSWORD` 换成两个不同的随机十六进制值，库名默认 `owlowlgo` | Compose 使用 `MONGO_VECTOR_PORT`，默认 27018。旧 `MONGO_PORT` 和 PostgreSQL 示例不控制此服务 |
| [后端模板](../../code/backend/.env.example) → `code/backend/.env` | 开发机直连时填入同一个应用密码、端口、库名并保留 `directConnection=true`。初次可设 `RAG_ENABLED=false`、`OWL_SEED_DEMO_ACCOUNT=false` | 容器内 Compose 覆盖数据库地址和库名，使用 `mongodb-vector:27017`。本机 Python 读取后端文件，进程环境优先 |
| 同一后端文件 | 需要 AI 时分别配置学习功能 `DEEPSEEK_*`、伴学 `COMPANION_*` 和向量 `RAG_EMBEDDING_*` | 三组凭据分开管理。核对 `CONTENT_USERNAMES` 的题库权限和 `RAG_INGEST_USER_IDS` 的入库权限。勿将私密值放进前端或提交记录 |

新库首次启动时由 [vector-init.js](../../infrastructure/mongo/vector-init.js)创建应用账号。已有卷不会因修改环境变量自动换密码。升级已有库前按[迁移与恢复手册](mongodb-migration-runbook.md)备份并确认可恢复。

## 2. 启动与检查

```bash
docker compose --env-file .env -f infrastructure/compose.yaml config --quiet
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build
docker compose --env-file .env -f infrastructure/compose.yaml ps -a
docker compose --env-file .env -f infrastructure/compose.yaml logs --tail=80 mongodb-vector-init backend
```

`mongodb-vector` 健康后，`mongodb-vector-init` 运行 `python -m app.services.knowledge_cli init`，创建集合、普通索引与向量索引，预期成功退出（退出码 0）。随后启动 `backend`、`frontend` 和 `gateway`。即使业务检索关闭，这套 Compose 也会初始化搜索索引。

```bash
docker compose --env-file .env -f infrastructure/compose.yaml exec backend python -m app.services.knowledge_cli check
curl -fsS http://127.0.0.1:8080/
curl -fsS http://127.0.0.1:8080/api/v1/learning/curriculum
```

打开 <http://127.0.0.1:8080>，确认首页可用且目录返回四个方向。通过同一地址注册隔离测试账号，完成[首单元验收](prototype/README.md)，刷新并重新登录核对进度。网关只把 `/api/` 转发给后端，`/docs` 和 `/openapi.json` 可在直连开发模式的 8000 端口查看。

## 3. 逐项启用外部能力

1. 先用规则排课、基础课程和正式小测检查主流程。AI 说明失败时仍应能阅读规则依据。JSON 兼容模式缺少持久化伴学服务。
2. 按[模型配置](deepseek-api.md)启用正文和小鸮，用合成问题分别验证。观察生成、失败重试、回看与保存状态，区分模型服务故障和数据库故障。
3. 向量模板为 `text-embedding-v4`、1024 维。先确认资料可发送至所选服务，再按[检索配置与旧库切换](rag-api.md)检查模型、索引及资料版本。更换向量模型后先预检 `reembed`，未经核对不要批量重算。启用 `RAG_ENABLED=true` 后重新创建读取配置的容器，使用已审核材料验证命中与来源。联网请求可能计费。

## 4. 故障定位与停止

| 现象 | 检查顺序 |
| --- | --- |
| 初始化未退出或 API 无法启动 | 自检数据库健康、应用密码、目标库与索引维度，再看初始化日志。不要清空数据卷重试 |
| 页面可见但目录不可用 | 分别检查网关的 `/api/v1/learning/curriculum`、后端容器及启动期 schema 校验 |
| 注册后反复要求登录 | 保持协议、主机名和端口一致。本机 HTTP 下检查 `OWL_SECURE_COOKIES`，HTTPS 部署再开启 Secure |
| 课程可学但没有来源 | 核对 RAG 开关、向量模型与资料的 embedding_key、已发布资料和过滤条件。区分检索未启用、服务不可用与零命中 |

仅暂停用 `docker compose --env-file .env -f infrastructure/compose.yaml stop`。恢复原服务用同一前缀加 `start`，配置或镜像变化后用 `up -d --build`。回退应用前核对 schema 兼容性与新增记录，必要时从备份恢复到独立库，逐项对账并重建向量索引。保留原卷，不使用 `down -v`。
