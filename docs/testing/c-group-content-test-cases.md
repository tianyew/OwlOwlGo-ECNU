# OwlOwlGo C 组学习内容：单元测试与集成测试用例

> **全功能总文档**：[owlowlgo-test-cases.md](owlowlgo-test-cases.md)（A/B/C/D/E + RAG + 前端）  
> 版本 v1.0 ｜ 参考：[健康智能助手测试用例](https://github.com/bettermorn/AIAgent/blob/main/code/IndustryAgent/HealthAssistant/HealthAssistant-%E6%B5%8B%E8%AF%95%E7%94%A8%E4%BE%8B.md)  
> 本节被测范围：学习偏好、规则化学习计划、题库 CSV 校验与发布规则（C 组）

---

## 0. 测试范围与目录

| 层级 | 目录 | 说明 |
| --- | --- | --- |
| 单元测试 | `tests/unit/` | `preferences`、`import_validation`、`bank_rules`、`scheduler` |
| 集成测试 | `tests/integration/` | 场景法：前测 → 偏好 → 生成/接受计划 |
| 模块内测 | `code/backend/tests/` | 与业务同仓维护的 pytest（CI 已跑） |
| 前端单测 | `code/frontend/tests/` | Vitest |

核心逻辑行覆盖目标：**≥ 60%**（`app.domain.planning.*`、`app.domain.content.import_validation`、`app.domain.content.bank_rules`、`app.schemas.preferences`）。

---

## 1. 测试用例表（≥10 条，含等价类 / 边界值 / 场景）

### 1.1 学习偏好 `daily_minutes`（等价类 + 边界值）

合法区间：**[10, 120]** 整数（见 `PreferencesUpdate`）。

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-001 | 合法下边界 | 无 | 构造 `PreferencesUpdate` | `daily_minutes=10` | 解析成功 | 高 |
| TC-002 | 合法上边界 | 无 | 同上 | `daily_minutes=120` | 解析成功 | 高 |
| TC-003 | 非法下边界 | 无 | 同上 | `daily_minutes=9` | `ValidationError` | 高 |
| TC-004 | 非法上边界 | 无 | 同上 | `daily_minutes=121` | `ValidationError` | 高 |
| TC-005 | 非整数 | 无 | 同上 | `daily_minutes=30.5` | `ValidationError`（strict int） | 中 |
| TC-006 | 空目标 | 无 | 校验 `goal` | `"   "` | `ValidationError`（须 1–200 字） | 高 |

### 1.2 题库 CSV 行校验（等价类）

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-007 | 合法选择题行 | 无 | 调用 `validate_csv` | 模板字段完整、答案索引 0 | `importable=1`，`error_count=0` | 高 |
| TC-008 | 未知大纲版本 | 无 | 同上 | `standard_id=unknown` | 该行有 `standard_id` 错误 | 高 |
| TC-009 | 答案索引越界 | 无 | 同上 | `answer_json=5`，选项 3 个 | `answer_json` 错误 | 高 |
| TC-010 | 表头顺序错误 | 无 | 同上 | 打乱列顺序 | 抛 `ValueError`（模板不一致） | 中 |

### 1.3 发布规则 `publishable`（边界）

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-011 | 可发布选择题 | 无 | `publishable(doc)` | 题干/解析/选项/答案齐全 | `True` | 高 |
| TC-012 | 缺解析不可发布 | 无 | 同上 | `explanation=""` | `False` | 高 |

### 1.4 场景法（关键业务流程）

| 用例编号 | 用例名称 | 前置条件 | 测试步骤 | 输入数据 | 预期结果 | 优先级 |
| --- | --- | --- | --- | --- | --- | --- |
| IT-SCN-01 | 前测后生成并接受学习安排 | 已注册 | 1. 提交前测 2. PUT 偏好 3. POST 计划候选 4. POST 接受 | `daily_minutes=30`，方向 `travel` | 计划 `accepted`；进度含 `topic=travel` | 高 |

对应自动化：`tests/integration/test_scenario_learning_plan.py`。

---

## 2. 执行命令

```bash
cd code/backend
python -m pip install -e ".[dev]"

cd ../..
set PYTHONUTF8=1
python -m pytest tests/unit tests/integration -q

# 核心逻辑覆盖率（门槛 ≥60%）
python -m pytest tests/unit tests/integration -q ^
  --cov=app.domain.planning.scheduler ^
  --cov=app.domain.planning.unit_policy ^
  --cov=app.domain.content.import_validation ^
  --cov=app.domain.content.bank_rules ^
  --cov=app.schemas.preferences ^
  --cov-report=term-missing ^
  --cov-fail-under=60
```

（Linux/macOS 将 `set PYTHONUTF8=1` 换为 `export PYTHONUTF8=1`，续行符换为 `\`。）

---

## 3. 用例与需求追溯

| 功能 | 用例编号 |
| --- | --- |
| FR：保存学习目标与时间偏好 | TC-001~006、IT-SCN-01 |
| FR：题库导入校验 | TC-007~010 |
| FR：审核发布规则 | TC-011~012 |
| FR：规则化学习计划 | IT-SCN-01、`tests/unit/test_scheduler_core.py` |