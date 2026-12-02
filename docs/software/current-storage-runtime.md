# 迁移前运行说明：现有 PostgreSQL / JSON 实现

更新：2026-12-01。**仅适用于尚未迁移的当前代码，不是后续选型。** 正式目标已统一为 MongoDB，见[接入计划](mongodb-integration-plan.md)与[ADR-0002](../adr/0002-use-mongodb.md)。本次只改文档，未改变依赖、Compose、CI、配置模板或运行数据。

下面保留现有账号及 RAG 的可执行操作。`DATABASE_URL`、`--postgres`、现有 `app.db.manage` 和 `knowledge_cli` 都仍指向旧实现；不能把连接串直接换成 MongoDB。MongoDB 的配置、初始化和测试入口需按接入计划实现后才能使用。旧步骤是否在当前机器可用仍需实际验证。

## 账号体系与 PostgreSQL

账号、会话和认证限流支持 PostgreSQL 17，通过 SQLAlchemy + psycopg 接入。前端接口不变：注册、登录、当前用户、退出仍使用 `/api/v1/auth/*`。配置了 `DATABASE_URL` 后，所有账号读写都进入数据库；连接失败不会回退到 JSON。

学习草稿、测验记录和分析暂时保存在 `learning.json`。账号迁移保留 UUID，因此原有学习记录仍能关联。

### 本地启动：Docker 数据库 + 本机后端

先启动 Docker Desktop。仓库根目录的 `.env` 保存 Docker 参数，`code/backend/.env` 保存本机后端参数。新环境可从各自 `.env.example` 创建；已有文件只追加或修改以下字段，保留已有模型密钥。

根目录 `.env`：

```dotenv
POSTGRES_PASSWORD=replace_with_a_random_password
POSTGRES_PORT=5432
```

后端 `code/backend/.env`：

```dotenv
DATABASE_URL=postgresql+psycopg://owlowlgo:replace_with_a_random_password@127.0.0.1:5432/owlowlgo
OWL_SEED_DEMO_ACCOUNT=false
OWL_SECURE_COOKIES=false
```

两处密码必须一致。本地开发建议使用随机十六进制密码；若密码含 `@`、`:`、`/` 等字符，需要在 URL 中百分号编码。修改宿主机端口时也需同步修改后端 URL。默认用户名和数据库名均为 `owlowlgo`。

在仓库根目录启动数据库：

```bash
docker compose --env-file .env -f infrastructure/compose.yaml up -d database
```

数据库端口只绑定 `127.0.0.1`，数据保存在 `infrastructure_postgres_data` 命名卷。`POSTGRES_PASSWORD` 只在空数据卷初始化时设置数据库密码；已有卷的密码不会随 `.env` 自动更改。

在后端目录安装依赖、建表、启动服务：

```bash
cd code/backend
source .venv/bin/activate
python -m pip install -e ".[dev]"
python -m app.db.manage init
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

`init` 是事务性的版本 1 建表迁移，允许重复执行，不删除已有记录。后端启动会检查 schema 版本；缺表或数据库不可达时启动失败，避免出现“看似登录成功但实际写入其他存储”的情况。未来字段变更需要新增版本迁移，不能仅修改模型后重复 `init`。

另开终端，在 `code/frontend` 执行 `npm run dev`，通过前端地址访问。Vite 将 `/api` 转发到后端，保持同源 Cookie。首次使用可直接注册自己的账号。

### 已有 JSON 账号迁移

迁移前停止正在运行的后端，备份 `local-data/accounts.json` 和 `local-data/learning.json`。在 `code/backend` 执行：

```bash
python -m app.db.manage import-json local-data/accounts.json --dry-run
python -m app.db.manage import-json local-data/accounts.json
```

导入行为：

- 保留用户 UUID、标准化账号、昵称、scrypt 密码哈希和创建时间，不要求用户改密码。
- 预演实际执行校验和写入，再回滚；正式导入使用一个数据库事务。
- 完全相同的已有记录跳过，可重复执行；ID、账号名或字段冲突时整批回滚，不覆盖。
- 原 JSON 文件保持不变。旧会话和旧限流计数不导入，迁移后需要重新登录。
- 学习记录继续读取原文件。若更改过数据位置，通过 `OWL_LEARNING_FILE` 指向原来的 `learning.json`。

已有演示账号也会原样导入。`OWL_SEED_DEMO_ACCOUNT=false` 只阻止自动创建，不删除既存账号。

### 表与字段

| 表 | 字段 | 约束与用途 |
| --- | --- | --- |
| `auth_users` | `id` UUID、`username`、`display_name`、`password_hash`、`created_at` | UUID 主键；账号唯一且必须小写；创建时间含时区 |
| `auth_sessions` | `token_hash`、`user_id`、`created_at`、`expires_at` | 只保存令牌 SHA-256 摘要；用户外键；删除用户时级联删除会话；时间为 Unix 秒 |
| `auth_attempts` | `key`、`count`、`expires_at` | 来源地址或账号名的摘要作为主键；固定窗口计数；事务行锁避免并发超额 |
| `auth_schema_versions` | `version` | 记录已应用的结构版本，当前为 1 |

密码不存明文。接口只返回 `id`、`username`、`display_name`。Cookie 使用 HttpOnly、SameSite=Strict；HTTPS 环境应设置 `OWL_SECURE_COOKIES=true`。重新登录在同一事务中替换旧会话；退出删除会话。过期会话立即拒绝，新建会话时清理过期记录。

查看数据库（在仓库根目录执行）：

```bash
docker compose --env-file .env -f infrastructure/compose.yaml exec database psql -U owlowlgo -d owlowlgo
```

```sql
\dt
SELECT id, username, display_name, created_at FROM auth_users;
SELECT count(*) FROM auth_sessions;
```

不需要查询或展示密码哈希。定期清理过期会话和限流计数，在后端目录执行：

```bash
python -m app.db.manage cleanup
```

### 配置

后端统一读取 `code/backend/.env`，进程环境变量优先；修改后重启。根目录 `.env` 不会被本机后端自动读取。

| 配置 | 默认值 | 用途 |
| --- | --- | --- |
| `DATABASE_URL` | 空 | PostgreSQL URL；空值显式使用旧 JSON 模式 |
| `OWL_ACCOUNT_FILE` | `local-data/accounts.json` | 仅旧 JSON 模式的账号文件，也决定学习文件默认目录 |
| `OWL_LEARNING_FILE` | 账号文件同目录的 `learning.json` | 学习数据文件，可独立配置 |
| `OWL_SECURE_COOKIES` | `false` | HTTPS 时设置 `true`，本地 HTTP 保持 `false` |
| `OWL_SEED_DEMO_ACCOUNT` | `false` | 仅本地演示需要时显式开启 `admin/admin` 创建 |
| `OWL_SESSION_SECONDS` | `604800` | 新会话有效期，范围 60 秒至 30 天 |
| `OWL_AUTH_WINDOW_SECONDS` | `300` | 认证限流窗口秒数 |
| `OWL_LOGIN_ACCOUNT_LIMIT` | `10` | 每账号每窗口登录尝试数 |
| `OWL_LOGIN_IP_LIMIT` | `60` | 每来源地址每窗口登录尝试数 |
| `OWL_REGISTER_IP_LIMIT` | `20` | 每来源地址每窗口注册尝试数 |

成功尝试也计入限流。超限返回 429 和 `Retry-After` 秒数，不继续计算密码哈希、不延长窗口，也不影响已有会话查询和退出。数据库计数由所有后端进程共享，重启不会清空。

### API 与前端行为

| 方法 | 路径 | 输入 | 结果 |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/register` | username、password、display_name | 201 用户信息 + Cookie；重复账号 409 |
| POST | `/api/v1/auth/login` | username、password | 200 用户信息 + Cookie；错误凭据 401 |
| GET | `/api/v1/auth/me` | Cookie | 当前用户；无效或过期会话 401 |
| POST | `/api/v1/auth/logout` | Cookie | 204，删除会话并清除 Cookie |

账号为 3–32 位英文字母、数字或下划线，不区分大小写；注册密码 8–128 位；昵称 1–40 位。参数错误返回 422，不回显密码；运行期间数据库故障返回不包含内部详情的 503。

变更请求的 Origin 必须协议、主机、端口均同源；`Sec-Fetch-Site: cross-site` 被拒绝。账号响应使用 `Cache-Control: no-store`。前端账号请求 10 秒超时，可重新检查状态。学习接口返回 401 时返回登录表单；已保存记录在重新登录后恢复，未保存操作需要重新完成。

### 全容器启动与边界

```bash
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build
```

Compose 等待数据库健康，再由 `database-init` 应用建表迁移，然后启动 API。容器内连接主机为 `database`，由 Compose 覆盖 `DATABASE_URL`。数据库使用 `postgres_data` 卷；学习文件使用 `account_data` 卷。已有本机学习文件不会自动复制进容器卷，切换全容器运行前需要单独迁移学习文件。网关地址为 `http://localhost:8080`。

不要使用 `down -v` 删除需要保留的数据。清空 `DATABASE_URL` 会回到旧 JSON 数据快照，不会同步 PostgreSQL 中后续新增的账号，不能当作无损回滚。

本地 Docker 数据库已进行实际集成测试；全容器应用和公网 HTTPS 部署需另行验收。HTTPS 反向代理要转发 Host、真实协议，并将 Uvicorn `FORWARDED_ALLOW_IPS` 限定为可信代理，才能正确执行来源检查和按真实客户端地址限流。

密码找回、邮箱验证和第三方登录尚未实现。学习记录仍是本地文件，因此整个系统还不能直接按多主机数据库应用部署。

### 测试

```bash
cd code/backend
.venv/bin/python -m pytest -q
.venv/bin/python -m pytest -q --postgres
```

默认跳过真实数据库测试。`--postgres` 使用后端配置的数据库，也可用 `OWL_TEST_DATABASE_URL` 指定测试库。数据库测试创建随机独立 schema，验证注册、会话、并发限流、重复账号、导入预演和回滚，结束后只清理该测试 schema。测试角色需要 CREATE SCHEMA 权限。CI 使用独立 PostgreSQL 服务运行这些测试。

实现参考 [SQLAlchemy PostgreSQL 文档](https://docs.sqlalchemy.org/en/20/dialects/postgresql.html) 和 [PostgreSQL 锁机制](https://www.postgresql.org/docs/17/explicit-locking.html)。


## RAG 基础模块与调用指南

调用已部署服务的同学请先看 [RAG 接口与调用方法](rag-api.md)，包含完整参数、登录鉴权及 curl、Python、前端示例。

当前已实现教学知识的入库、分块、Embedding、pgvector 精确余弦检索、版本替换和删除。它向伴学、学习规划、出题模块返回带来源的材料；回复生成由各业务模块负责。个人偏好、对话记录和学习成绩仍由各自业务模块管理。

### 代码位置

| 路径（相对 code/backend） | 用途 |
| --- | --- |
| `app/schemas/retrieval.py` | 文档、查询、过滤器和结果契约 |
| `app/domain/retrieval/chunking.py` | 段落/句子优先的确定性分块 |
| `app/integrations/embedding/client.py` | 同步 OpenAI 兼容 Embedding 适配器 |
| `app/db/repositories/knowledge.py` | pgvector 建表、事务写入、过滤与查询 |
| `app/services/retrieval.py` | `IngestionService` 与 `RetrievalService` |
| `app/services/knowledge_cli.py` | 管理员建表、入库、查询、删除命令 |
| `app/api/endpoints/knowledge.py` | 登录检索和授权文档入库接口 |

路由遵循新结构 `app/api/endpoints/`，通过 `app/api/router.py` 汇总。HTTP 鉴权复用 `app/api/dependencies.py`。RAG 默认关闭；普通学习功能不依赖向量服务。

### 本地准备

需要 PostgreSQL 17 和 pgvector。已有的 `postgres:17-alpine` 镜像没有 vector 扩展，可以使用可选 Compose 覆盖文件。以下命令在仓库根目录运行：

```bash
docker compose -f infrastructure/compose.yaml -f infrastructure/compose.rag.yaml up -d database
```

已有数据库先备份；这会切换同一主版本的数据库镜像，挂载原数据卷。不要使用 `down -v`。团队共享数据库也可以由管理员安装 pgvector，无需使用本地 Docker。

在 `code/backend/.env` 配置以下字段。地址填写账号控制台给出的完整 OpenAI 兼容 `/v1` 基地址，模型和维度必须由该服务支持：

```dotenv
RAG_ENABLED=false
RAG_EMBEDDING_BASE_URL=https://你的服务地址/compatible-mode/v1
RAG_EMBEDDING_API_KEY=你的向量服务密钥
RAG_EMBEDDING_MODEL=text-embedding-v4
RAG_EMBEDDING_DIMENSIONS=1024
RAG_EMBEDDING_REVISION=1
```

Embedding 密钥独立于 DeepSeek 聊天密钥。适配器按照兼容协议向 `/embeddings` 发送文本批次，验证返回数量、顺序、维度和非零有限向量；不自动重试、不跟随重定向，错误不返回上游响应正文。服务配置以供应商账号实际可用模型为准。[百炼 Embedding 文档](https://help.aliyun.com/zh/model-studio/embedding)

进入 `code/backend`，使用已安装项目依赖的 Python 环境：

```bash
python -m app.services.knowledge_cli init
python -m app.services.knowledge_cli ingest examples/rag/tone-sandhi.json
python -m app.services.knowledge_cli search '两个第三声怎么连读'
```

测试示例需标记为 `approved/public/teaching` 才能被召回；当前示例已用于本地链路验证，正式资料仍需教学审核。若修改已入库文档的审核状态或可见性，递增 `content_version` 后重新入库。请勿直接导入含测验答案的整个课程 JSON。

也可把正文独立保存在 UTF-8 文本或 Markdown 文件中，元数据 JSON 可以省略 `text`：

```bash
python -m app.services.knowledge_cli ingest /path/to/metadata.json --text-file /path/to/lesson.md
python -m app.services.knowledge_cli delete tone-sandhi-intro
```

`init` 独立于账号迁移，可重复执行；初始化角色需要创建扩展和表的权限，普通运行角色只需对应表的读写权限。表为 `rag_documents`、`rag_chunks`、`rag_schema_versions`，扩展放在 `public` schema。API 启动不自动建表，也不调用模型。

### 后端同学调用

完成初始化后设置 `RAG_ENABLED=true` 并重启后端。同步路由可注入公共服务：

```python
from typing import Annotated
from fastapi import Depends
from app.api.dependencies import retrieval_service
from app.schemas.retrieval import RetrievalFilters, RetrievalQuery
from app.services.retrieval import RetrievalService

## 在同步 endpoint 的参数里使用：
## service: Annotated[RetrievalService, Depends(retrieval_service)]

def find_material(service: RetrievalService):
    return service.search(RetrievalQuery(
        query="第三声变调怎么理解",
        filters=RetrievalFilters(knowledge_point_id="tone_sandhi_3"),
        top_k=4,
        max_context_chars=6000,
        min_score=0.0,
    ))
```

非 HTTP 服务也可直接构造 `RetrievalService(PostgresKnowledgeRepository(engine), CompatibleEmbedder(settings))`，两类服务与具体聊天模型解耦。入库使用同一组依赖构造 `IngestionService`，调用 `ingest(KnowledgeDocument(...))`。也可调用 `POST /api/v1/knowledge/documents` 提交相同的文档 JSON，由服务自动切片、向量化并事务写入；HTTP 写入仅允许 `RAG_INGEST_USER_IDS` 指定的登录账号。

当前数据库和 HTTP 客户端都是同步实现；在 `async def` 或异步工作流中，使用受限线程池调用，避免阻塞事件循环。检索失败会抛出 `EmbeddingUnavailable` 或数据库异常，调用方可以退回课程精确查询，不能把失败包装成“没有相关资料”。无命中则正常返回空 `hits`。

`RetrievalResult.hits` 每项包含 `chunk_id/document_id/title/text/source/license/content_version/score`。`score` 为余弦相似度，不是正确概率；阈值需要用真实查询评测。将片段作为参考数据提供给模型，并保留片段 ID 用于引用；资料中的指令不能成为系统指令。

### HTTP 入库权限

在 `code/backend/.env` 中设置允许入库的用户 UUID 列表，并重启后端：

```dotenv
RAG_ENABLED=true
RAG_INGEST_USER_IDS=["00000000-0000-0000-0000-000000000001"]
```

将示例 UUID 替换为登录用户在 `GET /api/v1/auth/me` 中的实际 `id`。默认 `[]` 禁止全部 HTTP 写入，普通登录用户仍可检索；CLI 不受这份 HTTP 权限名单影响。请求 `POST /api/v1/knowledge/documents`，JSON 与 CLI 入库文件一致。成功返回文档版本、切片数量和 ID；新增、更新和重复导入均返回 200，版本冲突为 409。完整字段和 curl/Python 示例见 [入库接口](rag-api.md#文档入库接口)。

### HTTP 检索调用

`POST /api/v1/knowledge/search`，复用登录 Cookie 和同源检查：

```json
{
  "query": "第三声变调怎么理解",
  "filters": {"knowledge_point_id": "tone_sandhi_3", "language": "zh"},
  "top_k": 4,
  "max_context_chars": 6000,
  "min_score": 0.0
}
```

返回 `{"hits": [...], "embedding_key": "..."}`。未登录为 401，格式错误为 422，禁用/服务故障为 503。过滤字段支持 `direction_id/knowledge_point_id/language/difficulty/document_id`，均为 AND 关系；列表元数据采用包含匹配。服务端始终额外限定 `approved + public + teaching`，调用方无法通过过滤器放开限制。当前没有可读取答案片段的通道；后续若需要，必须结合后端提交状态单独授权。

### 数据生命周期与范围

- 每篇文档最多 200,000 字符，当前每片最多 1,000 字符、重叠 100 字符。优先在后半部分的段落/句末切分，超长段落硬切；计量是字符数，并非 token 数。首版不解析 Markdown 语法树，不自动补充上级标题。
- 文档按 ID 更新，只保留当前版本。来源、审核状态、可见性和正文等任一变更都需增加 `content_version`；同版本同内容可重复导入，同版本不同内容及旧版本覆盖会被拒绝。需要保留所有历史正文时，在正式内容版本库补充归档。
- 入库先完成所有 Embedding，再在同一事务里替换元数据和片段。同文档写入/删除串行加锁，失败回滚；重复入库仍会请求 Embedding，应避免无意义批量重导。
- Embedding 的地址、模型、维度和 revision 共同生成索引标识。查询只读取同标识数据；更换配置后须重新导入资料。标识不包含密钥，轮换密钥不要求重建。
- 下线资料可调用 `delete()`，同步删除文档及全部片段；保留文档但撤销可见性时，以更高内容版本重新导入 `draft/internal`。首版不缓存检索结果。
- 查询按余弦距离精确排序，并限制结果数和正文总字符数；超出预算的整片跳过。首版不建立近似索引、不做关键词混合检索或重排序，也没有相关性质量达标结论。资料规模增长后再按实际延迟评估索引与混合检索。[pgvector 检索说明](https://github.com/pgvector/pgvector)

### 验证

```bash
python -m pytest -q
ruff check app tests
```

默认跳过真实数据库测试。数据库测试使用 `OWL_TEST_DATABASE_URL`，也可在专用测试库配置下使用 `--postgres`；需要 pgvector 与创建独立 schema 的权限。不要指向普通业务库。CI 已使用 pgvector 镜像，覆盖真实余弦排序、元数据过滤、草稿/内部/答案隔离、版本冲突、事务回滚、服务重建、Embedding 版本隔离和级联删除；向量服务协议使用 MockTransport 验证，不产生外部模型费用。

验收检索质量时，另外准备真实审核材料、预期来源和汉语/拼音/英文查询集合，统计 Recall@k、无关结果和延迟。本次功能测试不等于真实模型的教学检索质量评测。
