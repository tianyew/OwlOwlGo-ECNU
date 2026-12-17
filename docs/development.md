# 开发与配置指南

[完整容器部署](software/deployment.md)适合直接运行。修改页面或 API 时，可使用下列数据库容器加本机前后端的方式。使用 Python 3.12+、Node.js 22+、npm 10+，命令从仓库根目录开始。

## 1. 数据库

先按[部署说明](software/deployment.md)准备根目录与后端两份环境文件。后端直连地址使用 `127.0.0.1:27018` 和应用账号，确保密码、端口、库名与根配置一致。每位开发者使用独立开发环境，测试使用专用实例。

```bash
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build mongodb-vector-init
docker compose --env-file .env -f infrastructure/compose.yaml ps -a
```

等待初始化服务成功退出。已有可用 MongoDB 副本集时可跳过 Compose，用 `python -m app.db.mongo_manage init` 和 `check` 初始化与核对业务集合。启用 MongoDB 检索时还需要 Vector Search 和 [knowledge_cli](../code/backend/app/services/knowledge_cli.py) 的 `init`、`check`。

## 2. 两个终端

后端安装开发依赖后启动。Windows PowerShell 激活虚拟环境用 `.\.venv\Scripts\Activate.ps1`。

```bash
cd code/backend
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m app.db.mongo_manage check
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

另开终端运行前端。首次安装或锁文件变化后执行 `npm ci`。

```bash
cd code/frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

访问 <http://127.0.0.1:5173>。Vite 将 `/api` 转发至本机 8000，后端文档在 <http://127.0.0.1:8000/docs>。检查 `GET /api/v1/learning/curriculum` 后按[原型流程](software/prototype/README.md)注册并验收。

## 3. 环境选择与检查

[Settings](../code/backend/app/core/config.py)读取 `code/backend/.env` 和进程环境。`OWL_ACCOUNT_BACKEND=auto` 时有 URI 用 MongoDB，无 URI 用 JSON。JSON 模式依赖开发包 mongomock，内容与计划使用进程内数据库，重启不能验证持久化，默认伴学仓储不可用。后端模板显式指定 MongoDB。当前 Compose 不提供 PostgreSQL，旧库仅用于[迁移和兼容测试](software/current-storage-runtime.md)。

日常回归、真实库环境变量、浏览器依赖和命令见[测试入口](../tests/README.md)。[CI](../.github/workflows/ci.yml)检查仓库结构、前端测试和构建，后端使用 MongoDB、Vector Search 及 pgvector 测试服务执行 pytest 和 Ruff。根目录场景与 Chromium 需要另跑。
