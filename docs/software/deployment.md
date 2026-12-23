# OwlOwlGo 服务部署指南（Docker Compose）

适用于本机开发、课程演示和单台测试服务器。按下列步骤从源码构建，浏览器统一访问 **http://127.0.0.1:8080**。首次验收无需模型密钥。

如果服务器已有独立的发布目录和线上 `compose.yaml`，请保留原配置，按[服务器部署约定](../../infrastructure/deployment/README.md)操作。本文使用[仓库 Compose 文件](../../infrastructure/compose.yaml)，默认提供 HTTP 和单机 Atlas Local，未配置公网 HTTPS、自动备份或多节点容灾。

## 1. 检查主机

以下命令在仓库根目录的 Bash 或 Zsh 中执行。主机需要 Docker 引擎、[Compose 2.24.0 或更高版本](https://docs.docker.com/compose/how-tos/environment-variables/set-environment-variables/)（支持 `env_file.required`）、OpenSSL 和 curl。Node.js 和 Python 随镜像构建。首次构建需要能拉取镜像并下载 npm 和 Python 依赖。

```bash
docker info >/dev/null
docker compose version
openssl version
curl --version
```

确认上述命令成功。检查主机的 8080 和 27018 端口是否可用。网关默认映射 `8080:80`，可能被其他主机访问。在共享服务器上仅供自己演示时，先将 Compose 中的映射改成 `127.0.0.1:8080:80`，再按第 3 节启动。

| 服务 | 用途 | 预期状态 |
| --- | --- | --- |
| `mongodb-vector` | MongoDB 与向量搜索，宿主机仅监听 `127.0.0.1:27018` | healthy |
| `mongodb-vector-init` | 等待数据库健康，创建集合、普通索引和向量索引 | Exited (0) |
| `backend` | 初始化成功后启动 FastAPI，容器内端口 8000 | Up |
| `frontend` | 由 Nginx 提供 Vue 静态页面，容器内端口 80 | Up |
| `gateway` | [网关](../../infrastructure/nginx/default.conf)将 `/api/` 转给后端，其余请求转给前端 | Up |

## 2. 首次配置

**仅在全新环境执行下面的生成步骤。** 如果已有数据库卷，请先找回原来的密码、库名和 Compose 项目名。新库首次启动时由 [vector-init.js](../../infrastructure/mongo/vector-init.js) 创建应用账号，修改环境文件不会更新已有账号密码。

下面生成两组独立随机密码，并复制后端模板。已有文件会保留。

```bash
(
  set -eu
  umask 077
  if [ ! -e .env ]; then
    root_password=$(openssl rand -hex 24)
    app_password=$(openssl rand -hex 24)
    printf 'MONGO_ROOT_PASSWORD=%s\nMONGO_APP_PASSWORD=%s\nMONGODB_DATABASE=owlowlgo\nMONGO_VECTOR_PORT=27018\n' \
      "$root_password" "$app_password" > .env
  fi
  test -e code/backend/.env || cp code/backend/.env.example code/backend/.env
  chmod 600 .env code/backend/.env
)
```

- **根目录 `.env`** 只需上述四项。若从[根模板](../../.env.example)复制，请替换两个密码占位符。修改宿主机数据库端口用 `MONGO_VECTOR_PORT`，旧字段 `MONGO_PORT` 不生效。
- **[后端配置](../../code/backend/.env.example) `code/backend/.env`** 控制登录、模型和知识检索。Compose 会覆盖数据库连接、库名和存储后端，容器通过 `mongodb-vector:27017` 连接。仅在[直接运行 Python 后端](../development.md)时才需将模板中的连接串改为真实密码和宿主机地址，并保留 `directConnection=true`。
- 首次保留 `RAG_ENABLED=false`、`OWL_SEED_DEMO_ACCOUNT=false`。开放注册前检查 `CONTENT_USERNAMES`，确保题库管理用户名由可信人员控制。不要提交或分享两份环境文件。

## 3. 启动并验收

在当前终端定义快捷函数，后续命令均使用它。新开终端时回到仓库根目录，重新执行函数定义。

```bash
owl_compose() {
  docker compose --env-file .env -f infrastructure/compose.yaml "$@"
}
```

```bash
owl_compose config --quiet && owl_compose up -d --build
owl_compose ps -a
owl_compose logs --tail=80 mongodb-vector-init backend
```

`config --quiet` 检查配置格式，不会识别密码占位符。首次启动需等待索引就绪，即使关闭业务检索也会执行初始化。确认初始化服务退出码为 0，其他四个服务运行后再检查。

```bash
owl_compose exec -T backend python -m app.services.knowledge_cli check
curl -fsS -o /dev/null -w '首页 HTTP %{http_code}\n' http://127.0.0.1:8080/
curl -fsS http://127.0.0.1:8080/api/v1/learning/curriculum
```

1. 索引检查应输出 `MongoDB RAG schema and vector index verified.`，首页应返回 200，课程接口应返回包含四个学习方向的 JSON。
2. 本机打开 <http://127.0.0.1:8080>。远程演示可在自己电脑上运行 `ssh -N -L 8080:127.0.0.1:8080 user@server`，将 `user@server` 换成服务器登录信息，保持连接后打开相同地址。
3. 注册独立测试账号，按[首单元验收](prototype/README.md)完成学习和小测，退出后重新登录，确认进度保留。网关未开放后端的 `/docs` 和 `/openapi.json`。

## 4. 可选的 AI 与知识检索

1. 先用规则排课、基础课程和正式小测检查主流程。AI 说明失败时仍应能阅读规则依据。
2. 按[模型配置](deepseek-api.md)启用正文和小鸮，用合成问题分别验证。观察生成、失败重试、回看与保存状态，区分模型服务故障和数据库故障。
3. 向量模板为 `text-embedding-v4`、1024 维。先确认资料可发送至所选服务，再按[检索配置与旧库切换](rag-api.md)检查模型、索引及资料版本。更换向量模型后先预检 `reembed`，未经核对不要批量重算。启用 `RAG_ENABLED=true` 后重新创建读取配置的容器，使用已审核材料验证命中与来源。联网请求可能计费。

## 5. 更新、停止与恢复

仅调整后端模型密钥、会话等配置时，在数据库和索引正常的前提下执行以下命令。重新创建容器才能加载新的环境变量。重启网关让 Nginx 重新解析后端地址。

```bash
owl_compose config --quiet && owl_compose up -d --no-deps --force-recreate backend
owl_compose restart gateway
```

更新代码或索引配置前，记录当前提交和配置版本，按[迁移与恢复手册](mongodb-migration-runbook.md)备份并验证可恢复性。切换到目标版本后重新执行第 3 节，必要时重启网关。若需回退，先确认旧版本兼容当前数据库结构。已有新写入时，先恢复到独立库并核对差异，避免覆盖新进度。

| 操作 | 命令 |
| --- | --- |
| 跟踪请求日志，Ctrl+C 退出查看 | `owl_compose logs -f --tail=100 gateway backend` |
| 暂停服务 | `owl_compose stop` |
| 恢复运行 | `owl_compose up -d` |
| 移除容器和默认网络，保留命名卷 | `owl_compose down` |

数据保存在 `vector_data`、`vector_config`、`vector_search` 三个命名卷。**不要执行 `down -v`，它会删除这些卷。** 更换项目名可能挂载另一组卷，若发现数据为空，先检查项目名和 `docker volume ls`。

## 6. 故障排查

| 现象 | 检查顺序 |
| --- | --- |
| 端口被占用 | 在根目录 `.env` 修改 `MONGO_VECTOR_PORT`，或修改网关映射左侧的 8080。重新执行第 3 节，访问和检查时使用新端口 |
| 初始化失败或后端未启动 | 运行 `owl_compose logs --tail=100 mongodb-vector mongodb-vector-init`，检查健康状态、原卷密码、库名和向量维度。修正后执行 `owl_compose up -d` |
| 首页可见但课程请求返回 502 | 运行 `owl_compose logs --tail=100 backend gateway`，检查后端启动时的数据库校验。若后端已重建且运行正常，执行 `owl_compose restart gateway` |
| 注册后反复要求登录 | 保持协议、主机名和端口一致。本机 HTTP 下检查 `OWL_SECURE_COOKIES`，HTTPS 部署再开启 Secure |
| 课程可学但没有来源 | 核对 RAG 开关、向量模型与资料的 embedding_key、已发布资料和过滤条件。区分检索未启用、服务不可用与零命中 |
