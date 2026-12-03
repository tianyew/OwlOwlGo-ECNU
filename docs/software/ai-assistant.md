# AI 学习助手

2026-12-02，基于 main `faf4c6c`，范围为周子涵当前的助手生成、提示控制、失败处理和本模块数据保存。课程、小测、后测、题库和正式判分仍由各自模块负责。本模块不接上下文记忆，不向模型发送其他会话的对话历史。

## 使用入口

登录后进入旅游方向首单元，打开右下角「AI 伴学」。可以直接提问或选择「讲讲本课句型」「换个例句」「情境练习」，也可以进入浮窗中的「独立练习」后作答、逐级求助及明确请求完整讲解。

当前使用助手自带的两道教学样例，界面标注「示例独立练习」「不计正式成绩」，不冒充已发布题库，也不要求其他成员先完成内容模块。独立练习的作答、提示和生成材料均不修改正式成绩、进度、画像或题库。其他课程当前明确提示尚未开放，不显示虚假的已接入入口。

## 配置与运行

按现有 [MongoDB 账号说明](accounts.md)准备 MongoDB 副本集、配置 `MONGODB_URI`、`MONGODB_DATABASE`，并执行账号初始化。助手复用现有连接和 Cookie 认证，自行维护自己的集合与升级入口。

在 `code/backend/.env` 填写以下配置，完整模板见 `code/backend/.env.example`：

```dotenv
COMPANION_BASE_URL=
COMPANION_MODEL=
COMPANION_API_KEY=
COMPANION_TIMEOUT=45
```

地址为供应商提供的 HTTPS OpenAI 兼容基地址（通常以 `/v1` 结尾），请求追加 `/chat/completions`。密钥只放后端本地环境，不发往浏览器。这组配置独立于前测的 `DEEPSEEK_*`，不会替换其他成员使用的模型。临时测试使用的服务地址、模型名和密钥均不保留在交付文件中。

在 `code/backend` 的 Python 环境中执行：

```bash
python -m pip install -e ".[dev]"
python -m app.db.mongo_manage init
python -m app.services.companion_manage init
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

前端按原入口在 `code/frontend` 执行 `npm run dev`。助手升级命令可重复执行，只维护自己的集合及迁移记录；不会清空账号、学习数据或其他模块集合。没有 MongoDB 或未初始化时返回明确的 503，不退回 JSON 存储。

无模型配置时，分级提示、讲解、例句、情境仅在存在匹配且通过校验的备用内容时回退，界面标注「备用提示」；普通自由提问没有通用模板，返回暂不可用。身份或数据库错误不会伪装成模板生成成功。

## 提示和重试规则

| 情况 | 行为 |
| --- | --- |
| 初始状态／首次答错 | 级别 0／1，仅基础正误反馈，不自动请求模型 |
| 主动请求提示 | 先到 2，再到 3；重复请求停留在 3 |
| 明确点击完整讲解 | 才允许到 4；已经获得的级别不因再次答错降低 |
| 例句、情境或自由提问 | 不升级当前题的帮助级别，仍检查当前题答案泄露 |
| 主动提示开关 | 默认关闭；开启后连续两错只显示求助邀请，不自动生成 |
| 超时、限流、额度或返回校验失败 | 优先使用与题目及用途匹配的备用内容；没有则明确失败，不升级 |
| 网络结果未知／处理中 | 使用原事件 ID 和请求体重放／查询；不自动重复付费调用 |
| 已成功或已回退的事件 | 返回原反馈，不再次调用模型、不重复升级 |
| 进程中断 | 150 秒处理租约到期后标记失败，同事件可由用户明确重试 |
| 切题、换课程、开始正式测验 | 旧响应不能覆盖当前界面；服务器提交前重验版本及测验状态 |

生成请求只携带当前课程版本、题目版本、当前作答与允许级别；完整参考答案仅在明确允许级别 4 后提供。返回内容检查题目引用、级别、知识点、结构和明显的答案泄露。规则检查不能替代正式教学内容审核。

## 接口

前缀为 `/api/v1/learning`，写请求沿用 Cookie 和同源检查；用户身份来自服务器，不接受客户端传 `user_id`、分数或帮助级别。

| 方法和路径 | 说明 |
| --- | --- |
| `POST /practice-sessions` | `{request_id, unit_id, content_version}` 创建／恢复本人练习；相同请求幂等 |
| `GET /practice-sessions/current?unit_id=travel-0` | `{session: null或当前练习}`；不会创建会话或调用模型 |
| `GET /practice-sessions/{id}` | 恢复本人状态、最近 50 条事件和待处理事件；其他用户 404 |
| `POST /practice-sessions/{id}/events` | `{event_id, revision, question_id, action, selected_index?, message?}`；仅 answer 带选项，仅 chat 带消息 |
| `GET /intervention-preferences` | `{version, proactive_hints}`，首次为 0、false |
| `PUT /intervention-preferences` | 乐观锁保存本人设置；版本过期 409 |

action 为 `answer/hint/explain/example/scenario/chat/select_question/pause`。事件响应为 `{event_id, session, feedback, pending}`；处理中 HTTP 202，已确认结果 200。反馈包含 `text/level/source/reason/model/prompt_version/policy_version/template_version/content_kind`。公开题目没有正确答案、解析或模板。

错误为 `{detail, code}`，包含未登录 401、非本人 404、版本／重复请求内容冲突／正式测验中 409、未开放课程或非法动作 422、模型或存储不可用 503。正式测验的检查依据服务端已有前测实例及测验草稿，不信任浏览器声称的学习场景。

## 存储与最终接入

集合为 `companion_sessions`、`companion_events`、`companion_preferences`、`companion_requests`，迁移记录为 `schema_migrations` 中的 `companion`。UUID 沿用项目约定；时间为 UTC BSON Date；会话按用户、单元、内容版本唯一，事件按用户和事件 ID 唯一。状态和事件使用短事务共同保存，外部模型调用不占用数据库事务。

`create_app` 提供 `companion_repository/companion_content/companion_model` 显式替换入口，测试替身不会成为生产存储选项。内容提供者实现 `lesson(unit_id, content_version)` 和 `fallback(question, action, level)`，返回固定版本的课程、练习题和备用内容。正式内容接入时替换 `SamplePracticeContent`，按真实课程权限调整服务端授权读取；不要把未审核样例改个状态当作正式题库。

当前测验防护读取现有 learning 仓储，前后测和课程服务迁移后由最终汇总者接入对应的真实活动状态。其他模块输入以及跨页汇总不是本模块开发的前置任务。截图按用户本次要求未采集；验证记录见 [助手测试结果](../testing/ai-assistant-results.md)。
