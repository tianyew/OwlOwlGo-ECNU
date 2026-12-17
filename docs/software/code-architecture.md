# 当前代码架构与维护边界

2026-12-17 按 `f5625ec` 更新。原始结构调整记录保留在后半部分。配套[部署说明](deployment.md)、[接口](api-contract.md)和[算法算例](../algorithm/README.md)。

## 总体判断

当前采用 Vue 3 + TypeScript 前端和 FastAPI 模块化单体后端，适合现有学习原型。
源码、部署、文档、模块测试分开维护是合理的，暂不需要微服务或独立的核心引擎包。
基础读写仍由部分路由直接调用仓储，正文、变式和伴学等跨模块用例通过服务层编排。

```mermaid
flowchart TD
    App[App.vue：账号切换时重建学习空间] --> Auth[AccountGate：账号与会话]
    App --> Journey[LearningJourney：导航与页面组合]
    Journey --> Progress[useLearningProgress：保存队列与学习状态]
    Journey --> Quiz[ServerUnitQuiz：取题与作答交互]
    Auth --> Client[shared/api：HTTP 接口与类型]
    Progress --> Client
    Quiz --> Client
    Client --> API[FastAPI：api/router]
    API --> Deps[api/dependencies：身份与同源校验]
    API --> Repo[db/repositories：持久化与原子更新]
    API --> Domain[domain：内容、判分、证据与画像]
    API --> Agents[services/agents：前测分析与输出校验]
    Repo --> Domain
    API --> Service[计划、正文、试卷、伴学与变式练习]
    Service --> Domain
    Service --> Repo
    Service --> RAG[教学资料检索]
    RAG --> Mongo
    Service --> LLM
    Repo --> Mongo[(MongoDB：业务数据与向量检索)]
    Repo -. 离线兼容 .-> JSON[(账号与学习文件)]
    Agents --> LLM[integrations/llm：DeepSeek 适配]
```

开发时 Vite 代理 `/api` 到后端；容器部署时 Nginx 分流前端静态资源和后端 API。
正式成绩、完成记录和画像都由后端生成；前端保存作答草稿并展示服务端结果。

API 源码直接使用 `api/router.py`、`api/dependencies.py` 和 `api/endpoints/`，不再保留 `v1` 目录层。
现有 HTTP 地址仍为 `/api/v1/...`，以保持前端及接口调用兼容；URL 前缀与源码目录不需要一一对应。

## 仓库和模块职责

| 位置 | 实际职责与入口 |
| --- | --- |
| `code/frontend/src/main.ts`、`App.vue` | Vue 启动、样式和根组件；按用户 ID 重建学习空间，隔离不同账号的局部状态 |
| `features/auth/` | `AccountGate.vue` 处理登录、注册、会话恢复与退出 |
| `features/assessment/` | 学习流程编排、通用测验、分析报告与画像；目前覆盖整个学习旅程，范围大于目录名 |
| `features/assessment/useLearningProgress.ts` | 加载课程和进度、串行保存、revision 冲突、草稿、提交、重测、分析缓存及组件生命周期 |
| `features/home/`、`phonetics/`、`companion/` | 首页、兼容拼音路径与伴学交互。`features/pretest/` 负责读写测评，`features/content/` 负责编审 |
| `shared/api/`、`shared/components/` | API 调用及类型、共享图标；不维护正式计分规则 |
| `code/backend/app/main.py` | 应用工厂、仓储及 Agent 装配、生命周期、异常与请求日志 |
| `api/router.py`、`api/endpoints/` | 统一挂载账号、学习、计划、知识库、前测、内容、伴学和正文路由；路由处理 HTTP 输入输出和错误映射 |
| `api/dependencies.py` | 公共账号仓储依赖、可选/必需登录用户与同源检查，路由之间不互相调用 |
| `schemas/` | 账号、进度和测验请求的数据结构与输入一致性校验 |
| `domain/content/` | 统一课程与题库、公开取题、答案校验、客观题判分 |
| `domain/learner/` | 作答证据、缓存指纹、首次作答画像；不依赖 FastAPI、数据库或模型适配器 |
| `services/agents/` | 前测分析事件分派、模型输出结构与证据引用校验；不是已实现的多 Agent 协作系统 |
| `integrations/llm/` | DeepSeek 请求适配和提示词版本 |
| `db/repositories/` | MongoDB 账号、正式作答、课程、知识库存储与伴学仓储，保留 JSON 兼容路径 |
| `db/json_store.py` | JSON 仓储共用的文件锁和临时文件原子替换，不包含账号或学习业务 |
| `code/*/tests/` | 可执行前后端回归测试；根目录 `tests/` 另有规则、API 场景和 Chromium 跨系统测试 |
| `infrastructure/`、`.github/workflows/ci.yml` | 容器、网关及 CI；CI 执行前端测试/构建和后端测试 |

`app/router` 尚未挂入前端入口，界面导航使用组件局部状态；Pinia 已安装并注册，但尚无实际业务 store。
[核心规则](../../code/core_engine/README.md)分布在领域与应用服务。错题队列在 `domain/learner/profile.py`，变式练习在 `services/review_variants.py`，不靠 `domain/review` 目录判断能力。游戏奖励、语音评分和手写识别尚未形成可执行主流程。

## 2026-11-26 结构调整记录

| 原问题 | 调整 | 维护收益 |
| --- | --- | --- |
| 学习路由导入账号端点，并直接调用 `/me` 处理函数 | 将身份、仓储和同源检查移到 `api/dependencies.py`；账号模型移到 `schemas/auth.py` | 各业务路由复用相同鉴权，不依赖另一个 HTTP 端点 |
| 路由文件只有占位，应用入口分别导入端点 | 由 `api/router.py` 聚合，`main.py` 只挂载路由 | 新增资源时有统一挂载入口 |
| `JsonLearningRepository` 继承整个账号仓储，只为复用文件操作 | 抽取 `JsonFileStore`，两个仓储分别继承 | 学习仓储不再带有注册、会话和限流方法，原子写入只有一份实现 |
| 进度 schema 加载题库并计算分析证据和缓存指纹 | 移到 `domain/learner/evidence.py`，复用课程目录的前测题目；提示版本通过参数传入 | schema 专注校验，领域规则无模型供应商依赖，避免重复加载题库 |
| `LearningJourney.vue` 同时负责导航、伴学上下文、保存队列和分析请求 | 抽取 `useLearningProgress.ts`，组件保留展示编排 | 可单独维护进度同步；状态仍属于当前用户的组件实例 |
| 前端已有回归测试，但 CI 只构建且仍允许缺锁文件时跳过 | CI 必须安装锁定依赖，执行 `npm test` 和构建 | 交互回归进入持续检查 |
| 部分 README 仍描述纯前端、刷新丢失的旧 Demo | 更新相关入口并补充本文 | 将当前实现与长期目标分开查阅 |

## 维护与验收边界

- 账号变化时由 App 重建学习空间。进度保存队列处理 revision，前测草稿、候选计划与正文选择分别使用自己的版本字段，见[调用契约](api-contract.md)。
- JSON 模式仅供兼容。真实事务、跨进程恢复和索引就绪需在专用 MongoDB 环境验证。外部请求失败不能覆盖已确认成绩或已选正文。
- 对照[回归矩阵](../testing/README.md)选择 API、页面和浏览器路径，另验真实库和模型。自动化结果见[执行记录](../testing/verification.md)。
