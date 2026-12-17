# OwlOwlGo 单元测试与集成测试用例（全功能）

> 保留原有 TC / IT 编号。当前版本增加的读写前测、课程恢复、变式练习、记忆与真实向量测试见[回归矩阵](README.md)。运行环境和结果见[执行记录](verification.md)。

> 版本 v1.0 ｜ 参考：[HealthAssistant 测试用例](https://github.com/bettermorn/AIAgent/blob/main/code/IndustryAgent/HealthAssistant/HealthAssistant-%E6%B5%8B%E8%AF%95%E7%94%A8%E4%BE%8B.md)  
> 被测系统：OwlOwlGo 学习旅程（账号 A、前测 B、规划/题库 C、学习/伴学 D、画像 E、RAG、Mongo 账号）

---

## 0. 测试范围与策略

### 0.1 功能边界（按路由/分工）

| 功能域 | 模块 | API 前缀 | 自动化位置 |
| --- | --- | --- | --- |
| A 账号与会话 | `auth`、Mongo 账号 | `/api/v1/auth` | `tests/integration/test_scenario_auth.py`；`code/backend/tests/integration/test_auth.py`、`test_mongo_accounts.py` |
| B 前测与诊断 | `pretest`、评估测验 | `/api/v1/learning/pretest`、`…/quizzes` | `tests/integration/test_scenario_assessment.py`；`test_pretest.py` |
| C 偏好与计划、题库 | `planning`、`content` | `…/preferences`、`…/plans`、`…/content` | `tests/unit/*`、`test_scenario_learning_plan.py`；`test_planning.py`、`test_content_import.py`、`test_question_bank.py` |
| D 单元学习/小测/伴学 | `learning`、`companion` | `…/learning`、`…/practice-sessions` | `test_scenario_learning_progress.py`；`test_learning*.py`、`test_unit_quiz.py`、`test_companion.py` |
| E 画像与错题 | `learner.profile` | `…/progress`、`…/profile` | `tests/unit/test_learner_profile.py`；`test_learning.py` |
| 知识库 RAG | `knowledge` | `/api/v1/knowledge` | `test_rag.py`、`test_retrieval.py` |
| 前端交互 | Vue 页面 | `VITE_API` | `code/frontend/tests/*.test.ts` |

### 0.2 需求追溯矩阵

| 功能编号 | 名称 | 代表用例 | 自动化 |
| --- | --- | --- | --- |
| F-A01 | 注册登录退出 | TC-A01~04 | IT-A-*、`test_auth.py` |
| F-B01 | 前测/评估测验 | TC-B01~03 | IT-B-*、`test_pretest.py` |
| F-C01 | 学习偏好 | TC-C01~06 | `test_preferences_equivalence.py` |
| F-C02 | 题库导入 | TC-C07~10 | `test_import_validation.py` |
| F-C03 | 学习计划 | IT-C01 | `test_scenario_learning_plan.py` |
| F-D01 | 进度与目录 | TC-D01~02 | IT-D01、`journey.test.ts` |
| F-D02 | 伴学 | TC-D03 | `companion.test.ts`、`test_companion.py` |
| F-E01 | 学习者画像 | TC-E01 | `test_learner_profile.py` |
| F-R01 | RAG（可选） | TC-R01 | `test_mongo_rag.py`（Vector Search）、`test_rag.py`（兼容 pgvector） |

---

## 1. 测试用例表（规范模板）

### 1.1 A 组：账号与会话

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-A01 | 正常注册 | 无 | POST `/auth/register` | 合法用户名/密码/昵称 | 201；Set-Cookie | 高 |
| TC-A02 | 重复用户名 | 已注册 | 再次注册 | 相同用户名 | 409 | 高 |
| TC-A03 | 登录后访问 /me | 已注册 | POST login → GET /me | 正确密码 | 200；含 id、username | 高 |
| TC-A04 | 未登录访问受保护 API | 无 Cookie | GET `/learning/progress` | — | 401 | 高 |

### 1.2 B 组：前测与评估

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-B01 | 评估测验提交 | 已登录 | POST `quizzes/assessment/submissions` | 正确答案 | 200；进度含 assessment | 高 |
| TC-B02 | 前测需登录 | 无 | GET `/learning/pretest/current` | — | 401 | 高 |
| TC-B03 | 蓝图题量 | 无 | 读 `BLUEPRINT` | — | 含 12 道阅读、2 道基础书写和 2 道开放题 | 中 |

### 1.3 C 组：偏好、计划、题库

（详见 [`c-group-content-test-cases.md`](c-group-content-test-cases.md) 中 TC-001~012、IT-SCN-01。）

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-C01 | `daily_minutes` 下边界 | 无 | Pydantic 校验 | 10 | 通过 | 高 |
| TC-C07 | CSV 合法行 | 无 | `validate_csv` | 模板行 | importable=1 | 高 |
| IT-C01 | 前测后接受计划 | 已前测 | 偏好→候选→接受 | travel/30min | topic=travel | 高 |

### 1.4 D 组：学习进度、单元、伴学

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-D01 | 公开目录 | 已登录 | GET 进度/目录相关 API | — | 含四方向结构 | 高 |
| TC-D02 | 跨用户隔离 | 两账号 | 用户 B 读进度 | — | 不泄露 A 的数据 | 高 |
| TC-D03 | 伴学未配置 Mongo | JSON 账号模式 | POST practice-sessions | 合法 body | 503 或明确不可用 | 中 |

### 1.5 E 组：画像与证据

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-E01 | 正式作答生成画像 | 单元测 | `build_profile(submissions)` | 模拟提交 | 含维度矩阵字段 | 高 |

### 1.6 RAG（工程子系统）

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- |
| TC-R01 | RAG 关闭时不建引擎 | `RAG_ENABLED=false` | `create_app` | — | ingestion/retrieval 为 None | 中 |

---

## 2. 场景法端到端（跨 A→B→C→D）

| 用例编号 | 场景 | 步骤概要 | 自动化 |
| --- | --- | --- | --- |
| IT-FULL-01 | 新用户主路径 | 注册 → 评估 → 偏好 → 计划 → 读进度 | `tests/integration/test_scenario_full_journey.py` |
| IT-FULL-02 | 仅账号冒烟 | 注册 → login → logout → /me 401 | `tests/integration/test_scenario_auth.py` |

---

## 3. 目录结构（课程提交 + 仓库内测）

```text
tests/
├── conftest.py
├── pytest.ini
├── unit/                          # 全项目核心纯函数
│   ├── test_preferences_equivalence.py
│   ├── test_import_validation.py
│   ├── test_bank_rules.py
│   ├── test_scheduler_core.py
│   ├── test_learner_profile.py
│   ├── test_content_catalog.py
│   └── test_pretest_blueprint.py
├── integration/                   # 场景法 / API 冒烟
│   ├── test_scenario_auth.py
│   ├── test_scenario_assessment.py
│   ├── test_scenario_learning_plan.py
│   ├── test_scenario_learning_progress.py
│   └── test_scenario_full_journey.py
code/backend/tests/                # CI 全量回归
code/frontend/tests/               # Vitest
```

---

## 4. 执行与覆盖率

```bash
# 课程目录（离线，JSON 账号 + mongomock 内容）
cd code/backend && pip install -e ".[dev]"
cd ../..
set PYTHONUTF8=1
python -m pytest -c tests/pytest.ini tests/unit tests/integration -q

# 全仓库后端回归（与 CI 一致，需 Mongo/Postgres 时加 --mongo / DATABASE_URL）
cd code/backend && python -m pytest -q --mongo

# 前端
cd code/frontend && npm test

# 核心域 ≥60%（规划+内容+偏好+画像+目录）
python -m pytest -c tests/pytest.ini tests/unit tests/integration -q ^
  --cov=app.domain.planning.scheduler ^
  --cov=app.domain.planning.unit_policy ^
  --cov=app.domain.content.import_validation ^
  --cov=app.domain.content.bank_rules ^
  --cov=app.domain.content.catalog ^
  --cov=app.domain.learner.profile ^
  --cov=app.schemas.preferences ^
  --cov-report=term-missing --cov-fail-under=60
```

---

## 5. 用例统计

| 层级 | 文档编号 | 自动化文件数（示意） |
| --- | --- | --- |
| A 账号 | TC-A01~04 | 2+ |
| B 前测 | TC-B01~03 | 2+ |
| C 规划/题库 | TC-C*、IT-C01 | 6+ |
| D 学习/伴学 | TC-D01~03 | 5+ |
| E 画像 | TC-E01 | 1+ |
| RAG | TC-R01 | 2+ |
| **合计（文档）** | **≥20 条** | **backend 17 文件 + frontend 8 文件 + tests 12 文件** |
