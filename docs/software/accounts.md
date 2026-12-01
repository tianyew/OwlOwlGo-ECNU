# 账号体系与 MongoDB

> 2026-12-01分工：本模块由管佳欣独立完成迁移与验证，优先于上下文记忆建设。其他模块先独立开发，最终接线和记忆接入均由管佳欣处理。

更新：2026-12-01。**本文为待实施的 MongoDB 目标契约。** 当前代码仍使用旧账号仓储，不能直接切换连接串。可运行的旧启动/导入命令见[迁移前说明](current-storage-runtime.md)；新接入与切换见[MongoDB计划](mongodb-integration-plan.md)。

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

## 配置与初始化（待实现）

新增 `MONGODB_URI` 与 `MONGODB_DATABASE`；保留现有 `OWL_SESSION_SECONDS`、`OWL_AUTH_WINDOW_SECONDS`、登录/注册限额、`OWL_SECURE_COOKIES`、`OWL_SEED_DEMO_ACCOUNT` 的语义。进程环境优先于后端 `.env`，真实凭据不进入仓库。共享环境关闭默认演示账号。

启动前完成副本集初始化、用户授权、集合/索引/validator升级；API启动检查连接和版本，不自动清库或大批量改数据。初始化工具与Compose仍待实现，现有 `python -m app.db.manage init` 不会初始化MongoDB。

## 迁移与验证

迁移源按实际环境选择旧数据库或JSON；保留用户UUID、标准化账号、昵称、密码哈希和创建时间。旧会话与限流记录不导入，切换后重新登录；学习历史用相同UUID关联。以隔离副本演练，重复导入相同记录不增加副本，冲突停止并报告。

真实副本集测试覆盖重复注册竞争、会话过期但尚未被TTL删除、退出、重启、多键限流竞争、用户删除、事务回滚、导入及故障503。新fixture创建随机隔离数据库；当前 `--postgres` 不是MongoDB测试入口。完成定义见[验收标准](../testing/iteration-01-acceptance.md)。
