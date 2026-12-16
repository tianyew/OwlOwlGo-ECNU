# OwlOwlGo 的 DeepSeek API 配置

项目有两个独立的模型客户端。学习功能读取 `DEEPSEEK_*`，AI 伴学读取 `COMPANION_*`。两者可以使用同一把 DeepSeek API Key，但必须分别赋值。只配置第一组时，伴学不会自动继承密钥、模型或超时。

## 在服务器上复用当前配置

1. 准备可用的 [DeepSeek API Key](https://platform.deepseek.com/api_keys)，确认账户有余额，后端能通过 HTTPS 访问 `api.deepseek.com:443`。使用官方 [OpenAI 兼容接口](https://api-docs.deepseek.com/zh-cn/)，无需在服务器下载 DeepSeek 模型。
2. 在仓库根目录编辑 `code/backend/.env`。新环境可以从 [后端模板](../../code/backend/.env.example) 创建该文件。已有文件只更新对应行，保留数据库、RAG 等其他配置。下方两个空值均需填写原始密钥，不加 `Bearer ` 前缀。
3. 密钥只放在后端私有环境文件或部署平台的密钥配置中。使用文件时可运行 `chmod 600 code/backend/.env`。不要写入前端、Git、镜像或公开日志。MongoDB 备份不包含这些环境变量。

```dotenv
# 学习功能
DEEPSEEK_API_KEY=
DEEPSEEK_MODEL=deepseek-flash
DEEPSEEK_TIMEOUT=45

# AI 伴学
COMPANION_API_KEY=
COMPANION_BASE_URL=https://api.deepseek.com/v1
COMPANION_MODEL=deepseek-flash
COMPANION_TIMEOUT=45
```

第一组仅密钥必填，模型和超时有上面的默认值。第二组密钥、基地址、模型都必填。两组超时单位为秒，范围 1–120，默认 45。显式填空的模型名会覆盖默认值。

| 客户端 | 发出的 POST 请求 | 地址配置 |
| --- | --- | --- |
| [学习功能](../../code/backend/app/integrations/llm/deepseek.py) | `https://api.deepseek.com/chat/completions` | 固定在代码里，未读取 `DEEPSEEK_BASE_URL` |
| [AI 伴学](../../code/backend/app/integrations/llm/companion.py) | `https://api.deepseek.com/v1/chat/completions` | 自动在基地址后追加 `/chat/completions`。基地址必须使用 HTTPS，不能含登录信息、查询参数或片段 |

[Settings](../../code/backend/app/core/config.py) 不读取根目录模板里的 `LLM_PROVIDER`、`LLM_API_KEY`、`LLM_MODEL`。同一份后端配置里的 `RAG_EMBEDDING_*` 用于[通义千问向量服务](rag-api.md)，需要独立的百炼密钥。更换 DeepSeek 密钥无需重建向量。

## 配置生效与验证

后端只读取 `code/backend/.env`，进程环境变量优先。直接运行 FastAPI 时改完后重启后端进程。[Compose](../../infrastructure/compose.yaml) 使用根目录 `.env` 替换数据库参数，不再将其整份注入后端。服务的 `environment` 配置优先。

已有 Docker 部署、数据库正常运行时，在仓库根目录执行以下命令。若部署时用了额外的 Compose 文件，每次都按原顺序加上相应的 `-f` 选项。修改环境变量后需要重建容器，单独 `restart` 不会重新读取环境文件。

```bash
owl_compose() {
  docker compose --env-file .env -f infrastructure/compose.yaml "$@"
}
owl_compose up -d --no-deps --force-recreate backend
owl_compose restart gateway
```

下面的检查只读取配置，不调用 API，也不输出密钥。两行的密钥状态应为 `True`，伴学基地址检查也应为 `True`。直接运行 FastAPI 时，在 `code/backend` 目录将第一行换成 `.venv/bin/python - <<'PY'`。

```bash
owl_compose exec -T backend python - <<'PY'
from app.core.config import Settings
s = Settings()
print("学习密钥已填", bool(s.deepseek_api_key.get_secret_value().strip()),
      "模型", s.deepseek_model, "超时", s.deepseek_timeout)
print("伴学密钥已填", bool(s.companion_api_key.get_secret_value().strip()),
      "模型", s.companion_model, "超时", s.companion_timeout,
      "基地址匹配", s.companion_base_url.rstrip("/") == "https://api.deepseek.com/v1")
PY
```

**真实调用会产生用量。** 用测试账号和虚构内容分别验证两条路径，在浏览器开发者工具的网络面板查看业务接口响应。不要用历史回复或已缓存的计划说明判断当前密钥是否有效。

| 操作 | 成功标志 | 回退或失败 |
| --- | --- | --- |
| 为一份新学习计划生成 AI 说明 | `source=ai`，`model=deepseek-flash` | `source=rule` 时查看 `failure_reason` |
| 在课程单元的 AI 伴学中发送一条新提问 | 新反馈含 `source=ai` 和模型名 | `source=template` 为备用内容，查看 `reason`。无合适备用内容时可能返回 503 |

## 功能与调用参数

两个客户端使用 HTTPX、Bearer 鉴权、非流式输出和 JSON 对象响应，都要求 `finish_reason=stop`。学习功能显式关闭思考，伴学未指定 `thinking`，沿用[模型默认模式](https://api-docs.deepseek.com/zh-cn/quick_start/pricing/)。两者均未显式设置温度。以下为代码中每次请求的 `max_tokens`，实际用量按请求和响应计算。

| 功能 | 配置组 | 输出上限 |
| --- | --- | ---: |
| [前测分析](../../code/backend/app/services/agents/assessment.py) | DEEPSEEK | 4000 |
| [开放写作反馈](../../code/backend/app/services/agents/pretest.py) | DEEPSEEK | 1600 |
| [学习计划说明](../../code/backend/app/services/planning.py) | DEEPSEEK | 1500 |
| [个性化课程正文](../../code/backend/app/services/lessons.py) | DEEPSEEK | 6500 |
| [单元小测出题](../../code/backend/app/services/lesson_quiz.py) | DEEPSEEK | 1600 |
| [错题变式](../../code/backend/app/services/review_variants.py) | DEEPSEEK | 850 |
| [题库候选题生成](../../code/backend/app/db/repositories/questions.py) | DEEPSEEK | 900 |
| [伴学聊天、提示、讲解、例句和情境练习](../../code/backend/app/services/companion.py) | COMPANION | 1500 |

计划说明、单元小测和错题变式在生成结果未通过特定校验时可能再次请求一次。单元小测需要检索到合适资料才能走 AI 出题路径，否则会使用题库。伴学收到回复不代表 RAG 一定命中，资料使用情况看 `retrieval.status`。

## 伴学可选配置

省略下列变量即可使用当前默认值。它们控制[对话上下文和记忆](companion-memory.md)，不会修改上表的模型输出上限。

| 变量 | 默认值 | 范围与作用 |
| --- | ---: | --- |
| `COMPANION_RECENT_ROUNDS` | 6 | 1–12 轮近期对话 |
| `COMPANION_CONTEXT_TOKENS` | 6000 | 3000–32000，伴学输入预算，按 UTF-8 字节保守估算 |
| `COMPANION_SUMMARY_TOKENS` | 800 | 500–2000，摘录摘要预算 |
| `COMPANION_MEMORY_DAYS` | 30 | 1–90 天，伴学记忆有效期 |
| `COMPANION_MEMORY_WORKER_SECONDS` | 2 | 0.1–60 秒，记忆后台任务的轮询间隔 |

## 排查顺序

1. 单独一个功能组异常，先核对对应的密钥、模型、地址和容器是否重建。伴学地址不要重复填写 `/chat/completions`。
2. 对照 [DeepSeek 上游错误码](https://api-docs.deepseek.com/zh-cn/quick_start/error_codes/)。401 检查密钥，402 检查余额，429 检查请求速率和并发。应用会隐藏上游响应详情，部分错误统一显示为 `provider_unavailable`。网站自身的 401 也可能是登录过期。
3. 出现 `timeout` 时检查服务器外网、代理和网关等待时间，再按需调整对应组的超时。多次生成和 RAG 检索可能让总耗时超过单次模型请求的超时。
4. 若返回内容被截断或 JSON、引用校验失败，检查对应调用点的输出上限、思考模式及业务校验规则。不要在排查时打印完整环境变量、请求头或学习者原文。
