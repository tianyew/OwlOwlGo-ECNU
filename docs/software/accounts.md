# 账号体系与 MongoDB

> 2026-12-01分工：本模块由管佳欣独立完成迁移与验证，优先于上下文记忆建设。其他模块先独立开发，最终接线和记忆接入均由管佳欣处理。

更新：2026-12-02。PostgreSQL账号运行实现、表模型与建表工具已删除，仅保留旧账号只读导入。MongoDB账号仓储、注册/会话事务、共享限流、初始化、导入和真实副本集测试已实现。前端与HTTP契约保持不变。现有业务库与本机私有 `.env` 不会因代码更新自动迁移；按下文完成配置和切换。RAG仍使用PostgreSQL/pgvector，学习历史仍使用JSON，整体迁移状态见[MongoDB计划](mongodb-integration-plan.md)。

## 集合与约束

| 集合 | 字段 | 约束与用途 |
| --- | --- | --- |
| `users` | `_id` UUID字符串、`username`、`display_name`、`password_hash`、`created_at` | username小写归一后唯一；Pydantic与validator检查格式 |
| `sessions` | `_id`为token摘要、`user_id`、`created_at`、`expires_at` | 只存SHA-256摘要；user_id查询索引；expires_at为BSON Date并建立TTL索引 |
| `auth_attempts` | `_id`为来源/账号摘要、`count`、`expires_at` | 共享固定窗口计数；多键预留在同一事务中完成；到期后台清理 |
| `schema_migrations` | `_id`迁移编号、`applied_at`、校验摘要 | 显式记录已完成的集合、索引及validator升级 |

数据库时间用UTC BSON Date；仓储适配现有认证代码的Unix秒输入。会话 `_id` 和限流 `_id` 沿用摘要语义，不强行改成UUID。MongoDB不提供用户外键级联；删除/停用用户必须拒绝其后续认证，并由服务按删除契约处理会话和关联数据。

## 必须保持的认证行为

- 注册重复用户名由唯一索引兜底，映射409；不能只先查询再插入。
- 创建用户与首次会话在同一事务中提交，失败不留下部分注册记录；Cookie在提交成功后设置。网络中断造成的提交结果不确定时，仍可能需要通过登录确认结果。
- 重新登录替换旧会话时使用事务；退出撤销会话并清Cookie；普通重启保留未过期会话。
- **每次认证检查到期时间**，不能等待TTL删除才视为过期。TTL后台清理不保证即时发生。[TTL说明](https://www.mongodb.com/docs/manual/core/index-ttl/)
- 成功尝试也计入限流；超过限额返回429与Retry-After，不继续密码哈希、不延长窗口。所有进程共享计数，多键限流不能部分更新。
- 密码保留现有scrypt哈希，不存明文；Cookie保持HttpOnly、SameSite=Strict，HTTPS设置Secure。响应不回显密码、摘要或数据库内部错误。
- 写请求保持同源校验，接口保持Cache-Control: no-store；数据库故障返回503，不切回文件存储。

## 保持现有 HTTP 契约

| 方法 | 路径 | 输入 | 结果 |
| --- | --- | --- | --- |
| POST | `/api/v1/auth/register` | username、password、display_name | 201用户信息与Cookie；重名409 |
| POST | `/api/v1/auth/login` | username、password | 200与Cookie；错误凭据401 |
| GET | `/api/v1/auth/me` | Cookie | 当前用户；无效/过期401 |
| POST | `/api/v1/auth/logout` | Cookie | 204，撤销会话并清Cookie |

账号3–32位英文字母、数字或下划线且不区分大小写；注册密码8–128位；昵称1–40位。公共用户对象继续返回id、username、display_name。参数错误422；前端无需接触MongoDB或ObjectId。

## 配置与初始化

保留现有 `OWL_SESSION_SECONDS`、`OWL_AUTH_WINDOW_SECONDS`、登录/注册限额、`OWL_SECURE_COOKIES`、`OWL_SEED_DEMO_ACCOUNT` 的语义。进程环境优先于后端 `.env`，真实凭据不进入仓库。共享环境关闭默认演示账号。

| 配置 | 作用 |
| --- | --- |
| `OWL_ACCOUNT_BACKEND=mongodb` | 新部署显式选择MongoDB；保留 `json` 用于测试/导入兼容，不再支持 `postgres` |
| `MONGODB_URI` | 含认证及副本集配置的连接串，故障不回退其他存储 |
| `MONGODB_DATABASE=owlowlgo` | 业务数据库名，应与Compose初始化的库一致 |
| `MONGODB_TIMEOUT_MS=5000` | 连接选择和账号操作总时间预算，包含事务重试 |
| `DATABASE_URL` | 仅供RAG或旧账号只读导入源使用 |

未设置 `OWL_ACCOUNT_BACKEND` 时默认 `auto`，用于兼容旧部署：有MongoDB URI就选MongoDB，否则选择JSON；DATABASE_URL不再参与账号存储选择。建议正式部署显式选择，防止遗漏配置导致选错存储；此行为不是数据库连接失败后的降级。传入 `create_app(data_path=...)` 的旧测试仍显式使用JSON fixture。

启动前完成副本集初始化、用户授权、集合/索引/validator升级；API启动检查可写主节点、schema版本、validator及必要索引，不自动清库。`python -m app.db.mongo_manage init` 执行MongoDB版本化初始化；旧PostgreSQL账号初始化命令已删除。

### 本机后端 + Docker数据库

1. 在根目录 `.env` 添加两个不同的随机十六进制密码，可分别执行 `openssl rand -hex 24` 生成；保留已有配置：

   ```dotenv
   MONGO_ROOT_PASSWORD=替换为管理员随机十六进制密码
   MONGO_APP_PASSWORD=替换为应用随机十六进制密码
   MONGO_PORT=27017
   MONGODB_DATABASE=owlowlgo
   ```

2. 从仓库根目录启动数据库与初始化任务（建议Docker Compose 2.24.4+）：

   ```bash
   docker compose --env-file .env -f infrastructure/compose.yaml up -d --build mongodb-init
   docker compose --env-file .env -f infrastructure/compose.yaml logs mongodb-rs-init mongodb-init
   ```

   日志应分别显示副本集/应用用户就绪与账号schema就绪。MongoDB绑定本机端口，使用独立 `mongo_data` 与 `mongo_keys` 卷。应用用户拥有该业务库的 `readWrite` 和 `dbAdmin`，不使用管理员账号运行API。部署时也可分离迁移账号与运行账号，运行账号需允许启动校验读取集合/索引元数据。

3. 在 `code/backend/.env` 添加以下配置，密码替换为上面的应用密码：

   ```dotenv
   OWL_ACCOUNT_BACKEND=mongodb
   MONGODB_URI=mongodb://owl_app:应用密码@127.0.0.1:27017/owlowlgo?replicaSet=owl-rs&directConnection=true
   MONGODB_DATABASE=owlowlgo
   MONGODB_TIMEOUT_MS=5000
   OWL_SEED_DEMO_ACCOUNT=false
   ```

   本地单节点副本集声明Docker内部主机名，宿主机通过 `directConnection=true` 访问映射端口；多节点部署使用正常可解析的副本集地址，不照搬此参数。修改端口或库名时同步调整URI。URI中的特殊密码字符须百分号编码；Compose模板建议使用十六进制密码。

4. 安装依赖、检查初始化、启动API：

   ```bash
   cd code/backend
   source .venv/bin/activate
   python -m pip install -e ".[dev]"
   python -m app.db.mongo_manage init
   python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

   已有账号需先完成下节导入再启动。前端仍按原方式运行，继续通过同源 `/api/v1/auth/*` 使用Cookie。

### 全容器启动

```bash
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build
```

API使用内部 `mongodb` 地址，等待schema初始化完成；网关仍为 `http://localhost:8080`。RAG关闭时不启动PostgreSQL。使用旧RAG时叠加 `-f infrastructure/compose.rag.yaml`，并按[RAG运行说明](current-storage-runtime.md)初始化知识库、设置 `RAG_ENABLED`。学习文件仍在 `account_data` 卷，宿主机历史文件需要单独迁移。

修改 `.env` 不会自动修改已有数据库用户的密码；引导脚本检测应用认证失败时会退出，需要使用现有管理员凭据执行正常的密码轮换。不要删除数据卷来更新密码。此单节点环境用于本地开发，生产需要独立评估多节点、TLS、备份与恢复。

## 迁移与验证

迁移源按实际环境选择旧数据库或JSON；保留用户UUID、标准化账号、昵称、密码哈希和创建时间。旧会话与限流记录不导入，切换后重新登录；学习历史用相同UUID关联。以隔离副本演练，重复导入相同记录不增加副本，冲突停止并报告。

导入前备份并在副本上演练；正式切换时停止旧账号写入。在后端目录按源选择一组：

```bash
# 旧PostgreSQL，DATABASE_URL指向源库，MongoDB配置指向目标库
python -m app.db.mongo_manage import-postgres --dry-run
python -m app.db.mongo_manage import-postgres

# 或旧JSON
python -m app.db.mongo_manage import-json local-data/accounts.json --dry-run
python -m app.db.mongo_manage import-json local-data/accounts.json
```

每次导入先验证全部用户字段，再在一个事务中写入；预演执行后回滚。相同记录跳过，ID/用户名/字段冲突整批回滚，源数据不修改。BSON Date精度为毫秒，创建时间统一截断到毫秒后比较。该工具用于当前小规模账号集合，单批有30秒预算；大规模迁移需另设计批次与恢复协议。导入后核对用户数量、UUID、密码哈希及旧账号实际登录，再开放新库写入。新库出现新增数据后，回退必须保全增量，不能直接恢复旧快照。

真实副本集测试覆盖重复注册竞争、会话过期但尚未被TTL删除、退出、重启、多键限流竞争、用户删除、事务回滚、导入及故障503。测试使用专用连接与随机隔离数据库：

```bash
# 连接专用测试副本集，不能使用普通开发/业务库凭据
export OWL_TEST_MONGODB_URI='mongodb://127.0.0.1:27028/?replicaSet=owl-test-rs&directConnection=true'
python -m pytest -q --mongo
ruff check app tests
```

`--mongo` 缺少测试连接时失败；不带参数且未配置连接则跳过真实MongoDB测试。fixture只清理自己创建的 `test_auth_<随机UUID>` 数据库，测试账号须有创建/删除测试库权限。同时配置专用 `OWL_TEST_DATABASE_URL` 可验证PostgreSQL导入与RAG兼容。CI启动真实MongoDB副本集和pgvector服务，不把mock作为数据库验收。完整定义见[验收标准](../testing/iteration-01-acceptance.md)。

2026-12-01本地验证：独立MongoDB 8.0副本集与pgvector/PostgreSQL 17环境下，后端113项测试通过；前端51项测试通过；Ruff与diff空白检查通过。独立带认证Compose环境完成keyfile/副本集/应用用户/schema初始化，容器内API注册、登录、会话查询和退出通过；RAG覆盖配置通过Compose校验。这些结果不代表既有业务数据已切换，也不代表公网部署或完整学习数据MongoDB迁移已验收。

2026-12-02清理后验证：删除PostgreSQL账号运行实现及专用测试，保留独立只读导入；真实MongoDB与pgvector环境下后端110项测试通过，Ruff、Compose配置与diff空白检查通过。本次未删除既有数据库表或历史数据。
