# 代码质量检查与重构报告

> 本报告保留 2026-12-03 的历史结论。原始日志未纳入 Git，现有材料见[证据说明](evidence/sonarqube-ide/README.md)。本轮只整理文档与运行回归，结果见[2026-12-17 验证](../testing/verification.md)。

[返回文档索引](../README.md) · [代码评审记录](code_review.md)

## 1. 检查目标与结论

依据课程《ISWEP.pdf》第 143、145 页，本次按“补充测试 → 静态检查 → 选择 Top 5 → 重构 → 回归与复扫”完成代码质量检查，提交扫描截图、原始日志及重构前后代码。页码按 PDF 从 1 开始计数。

本轮采用项目已有的 **VS Code SonarQube for IDE 6.4.0**。在选定的 6 个后端文件中发现 **9 条告警**：6 条认知复杂度告警、3 条可维护性告警。整改后这些文件的分析结果为 **0 条告警**。另通过接口测试复现并修复了图片题导入的类型校验缺陷。后端离线回归最终 **187 项通过、14 项跳过**。

插件用于定位具体问题；课件要求的圈复杂度和重复率另用 Ruff、Pylint 补充。各工具的数据分别记录，不把认知复杂度当作圈复杂度，也不把 IDE 文件分析写成全仓 SonarQube Quality Gate。

## 2. 版本与扫描范围

| 项目 | 记录 |
| --- | --- |
| 日期 | 2026-12-03，Asia/Shanghai |
| 仓库 HEAD | `2abcd7301ca30e832dcc1f8dd6cc5edbaee02ba2` |
| 本轮重构前 | 当时的工作区，已含此前的职责拆分；**不是干净 HEAD** |
| 本轮重构后 | 当前未提交工作区；没有新建提交或虚构提交 SHA |
| 版本证据 | [前后源文件快照与 SHA-256](evidence/sonarqube-ide/manifest.json)、[本轮完整补丁](evidence/sonarqube-ide/refactoring.patch) |
| SonarQube 设置 | Overall code；自动分析开启；S3776 阈值 15；未调高阈值或抑制告警 |
| 补充度量 | 后端 `app/` 下 91 个 Python 文件；Ruff 0.17.3、Pylint 4.1.5 |

SonarQube 文件范围与结果如下，路径均相对于 `code/backend/`：

| 文件 | 重构前 | 重构后 |
| --- | ---: | ---: |
| `app/domain/content/import_validation.py` | 3 | 0 |
| `app/db/repositories/learning.py` | 2 | 0 |
| `app/services/companion.py` | 1 | 0 |
| `app/main.py` | 3 | 0 |
| `app/schemas/learning.py` | 0 | 0 |
| `app/integrations/llm/companion.py` | 0 | 0 |
| **合计** | **9** | **0** |

最后两个文件本轮没有再次修改，复用其已完成分析及相同文件哈希；其余四个文件在修改后由插件重新分析。分析时间、文件集合与返回数量见 [sonar-results.json](evidence/sonarqube-ide/sonar-results.json)。结论仅覆盖上述文件及当前启用规则，不代表全项目无业务缺陷或安全漏洞。

## 3. 扫描报告截图与原始证据

### 3.1 重构前：9 条实际 SonarQube 告警

![重构前 VS Code Problems 展示 9 条 SonarQube 告警](evidence/sonarqube-ide/before-findings.png)

图中可直接核对来源 `sonarqube`、规则编号、文件、行号及复杂度数值。下面是反馈校验函数的规则详情：

![validate_feedback 的 S3776 规则详情与代码位置](evidence/sonarqube-ide/before-feedback.png)

### 3.2 重构后：分析结果与复核证据

[SonarQube 扫描索引](evidence/sonarqube-ide/sonar-results.json)记录各批次的文件和问题数，可按分析时间复核。

仓库缺少重构后的界面截图和原始复扫日志，复核时可对照扫描索引与前后代码快照。

| 证据 | 重构前 | 重构后 |
| --- | --- | --- |
| SonarQube 分析索引 | [扫描索引 before](evidence/sonarqube-ide/sonar-results.json) | [扫描索引 after](evidence/sonarqube-ide/sonar-results.json) |
| SonarQube 问题明细 | [界面文字记录](evidence/sonarqube-ide/before-findings.txt) | [按文件汇总](evidence/sonarqube-ide/sonar-results.json) |
| Ruff 常规规则 | [JSON](evidence/sonarqube-ide/ruff-before.json) | [JSON](evidence/sonarqube-ide/ruff-after.json) |
| 圈复杂度超阈值项 | [JSON](evidence/sonarqube-ide/complexity-before.json) | [JSON](evidence/sonarqube-ide/complexity-after.json) |
| 全部函数圈复杂度 | [JSON](evidence/sonarqube-ide/complexity-all-before.json) | [JSON](evidence/sonarqube-ide/complexity-all-after.json) |
| 重复度 | [Pylint 输出](evidence/sonarqube-ide/duplication-before.txt) | [Pylint 输出](evidence/sonarqube-ide/duplication-after.txt) |
| 后端测试 | [既有回归摘要](evidence/sonarqube-ide/README.md)、[新增测试复现摘要](evidence/sonarqube-ide/README.md) | [最终回归摘要](evidence/sonarqube-ide/README.md) |

## 4. 重构前后指标

| 指标 | 重构前 | 重构后 | 口径 |
| --- | ---: | ---: | --- |
| SonarQube 可维护性问题 / Code Smell | 9 | 0 | 选定 6 个文件，含下列 S3776 |
| SonarQube S3776 | 6 | 0 | 认知复杂度 >15 |
| 已复现业务 Bug | 1 | 0 个未关闭 | 图片题导入异常，仅指本轮复现项 |
| Ruff F 类潜在错误 | 0 | 0 | 91 个后端源码文件；不代表业务 Bug 总数 |
| Ruff E/F/I/B/UP 告警 | 0 | 0 | 同上 |
| Ruff C901 超阈值项 | 2 | 0 | 圈复杂度 >10 |
| 最大函数圈复杂度 | 11 | 10 | 同一批 91 个文件 |
| Pylint 重复行比例 | 0.000% | 0.000% | R0801，最少相似行数 6，忽略注释、文档字符串及 import |
| 后端离线测试 | 165 通过、14 跳过 | 187 通过、14 跳过 | 新增 22 个测试用例，数量不同的原因见第 6 节 |
| 覆盖率、全仓安全漏洞数、服务端 Quality Gate | 未测量 | 未测量 | 不填虚构百分比或通过结论 |

Pylint 的重复度只是当前配置下的文本相似度结果，不等于前后端整个项目的重复率。补充工具的调用参数与退出码保存在 [commands.json](evidence/sonarqube-ide/commands.json)。

## 5. Top 5 问题及重构前后对比

按 SonarQube 原始认知复杂度降序选择五项。同为 21 的两项均纳入。下表行号来自重构前快照；“告警消除”表示复扫未再触发阈值 15，不据此编造重构后的精确认知复杂度。

| 编号 | 原位置与问题 | 重构前 | 重构后 |
| --- | --- | ---: | --- |
| SQ-01 | `import_validation.py:239`，`_check_choices` 混合选项与答案解析 | 25 | 拆为 `_check_options`、`_check_answer`；S3776 消除 |
| SQ-02 | `repositories/learning.py:59`，`migrate` 深层嵌套迁移规则 | 22 | 分离前测草稿、前测结果迁移；S3776 消除 |
| SQ-03 | `services/companion.py:53`，`validate_feedback` 混合多类校验 | 21 | 分离绑定、角色、文本与答案泄露检查；S3776 消除 |
| SQ-04 | `main.py:55`，`create_app` 装配分支集中 | 21 | 分离账号、检索与内容仓储装配；S3776 消除 |
| SQ-05 | `repositories/learning.py:215`，`submit_quiz` 混合重放与准入判断 | 18 | 提取重放校验、提交上下文校验；S3776 消除 |

以下代码为结构摘录，注释表示省略部分；完整实现可核对[前后补丁](evidence/sonarqube-ide/refactoring.patch)及 [before](evidence/sonarqube-ide/before/) / [after](evidence/sonarqube-ide/after/) 快照。

### SQ-01：选项与答案分别校验

```python
# 前：同一函数中连续解析 options_json 和 answer_json，并嵌套检查类型、范围。
def _check_choices(index, row, question_type, issues):
    # options = json.loads(...)；校验数组及长度
    # answer = json.loads(...)；校验答案类型及选项下标
    # except (ValueError, TypeError, json.JSONDecodeError)

# 后：入口明确表达校验次序。
def _check_choices(index, row, question_type, issues):
    options = _check_options(index, row, question_type, issues)
    _check_answer(index, row, question_type, options, issues)
```

保留先选项后答案的错误顺序、布尔值不能作为答案下标等约束。同时移除 `ValueError` 已覆盖的 `JSONDecodeError`，关闭 S5713；没有扩大异常捕获范围。

### SQ-02：迁移按数据形态拆分

```python
# 前：content_version → quiz.stage → current 范围 → selected → try 校验，多层嵌套。
# 后：migrate 保留版本入口、旧数据归档和 pilot 提交迁移。
if state.get("content_version") == 1:
    if quiz.get("stage") == "quiz":
        _migrate_assessment_draft(state, quiz)
    elif quiz.get("stage") == "result":
        _migrate_assessment_result(record, quiz)
```

辅助函数用提前返回处理非法游标、答案数量不匹配和无法评分的旧数据。已有草稿使用 `setdefault` 保留，旧完成记录仍归档，迁移版本标记与幂等行为不变。测试覆盖部分前测草稿、旧版测验成绩、pilot 单元结果、非法游标及重复迁移。

### SQ-03：反馈校验成为清晰的步骤

```python
# 前：一个函数内依次验证绑定、知识点、角色、各动作文本、长度和泄露规则。
# 后：
def validate_feedback(value, question, action, level):
    _validate_feedback_binding(value, question, level)
    text = _feedback_text(value, action)
    if level < 4:
        _reject_answer_leakage(text, question)
    return text
```

仍严格拒绝布尔类型的 `level`；场景角色会拼入文本后参与泄露检查；只有第 4 级允许完整答案。保留单字段 2500 字符、合并文本 6000 字符和原有角色格式。测试验证全角答案提示、角色字段泄露、未知知识点、超长内容及第 4 级放行。

### SQ-04：应用装配按资源职责划分

```python
# 前：create_app 内直接处理检索、账号、学习与内容仓储的各类分支。
# 后：创建 FastAPI、记录 settings/backend 后顺序装配。
_configure_retrieval(application, engine)
_configure_accounts(application, mongo_db, data_path)
_configure_content(application, mongo_db, client)
_configure_assistant(
    application, mongo_db, companion_repository, companion_content, companion_model,
)
```

依赖创建顺序、JSON 演示账号初始化时点、模型替身注入、生命周期释放与异常映射保持不变。另将助手仓储选择改为显式 `if`，消除嵌套条件表达式 S3358；将两个相同对象的 `startswith` 合并为元组参数，消除 S8513。RAG 无 URL 提前失败、退出释放 engine、HTTP 鉴权与 `no-store` 均有测试保护。

### SQ-05：保留幂等重放优先级，提取业务判断

```python
# 前：submit_quiz 锁内直接比较历史答案、前测 epoch、诊断状态和学习方向。
# 后：仍在原锁内，先重放检查，再 revision 检查，再业务准入。
if submission_id in submissions:
    old = submissions[submission_id]
    _validate_submission_replay(old, result, record["assessment_epoch"])
    return {"result": old, "progress": record}
if record["revision"] != revision:
    raise ProgressConflict
state = record["state"]
_validate_submission_context(record, result)
```

保留同次提交不得更改答案、旧前测 epoch 不得重放、未诊断不得提交单元测验等约束。写文件、更新 revision、清理草稿与分析缓存的顺序保持不变；没有把检查移出锁或增加数据库操作。

### 额外整改：素材复杂度与实际 Bug

`_check_assets` 的认知复杂度为 16，排在 Top 5 之后，本轮一并拆出 `_check_images`，关闭第六条 S3776。这里还修复一个独立功能缺陷：解析后的图片路径可能是整数、`null` 或含列表的数组，原先直接遍历或执行集合查找，导致 HTTP 500。

```python
# 前：json.loads 成功不意味着结果是字符串数组。
for path in images:
    if path not in zip_names:
        # 追加缺少素材错误

# 后：先确认容器类型，再确认元素类型。
if not isinstance(images, list):
    issues.append(RowIssue(index, "image_paths_json", "图片路径须为 JSON 数组。"))
    return
# 保留空数组的缺少图片提示
for path in images:
    if not isinstance(path, str) or not path.strip():
        issues.append(RowIssue(index, "image_paths_json", "图片路径须为非空字符串。"))
    elif path not in zip_names:
        issues.append(RowIssue(index, "image_paths_json", "图片文件不在素材包中。"))
```

该修复改变了非法输入的异常行为，应记为 Bug 修复；其余拆分为行为保持式重构。接口测试确认非法输入返回 HTTP 202 的校验报告、`can_confirm=false`，合法图片路径和素材 ZIP 仍可确认导入。

## 6. 测试与验证过程

1. 生产代码修改前运行原有测试：**165 passed，14 skipped**。
2. 先新增 15 个反馈/迁移测试和 6 个非法图片形状测试，与原导入用例一起执行：**22 passed，3 failed**。失败输入正是 `1`、`null`、`[[]]`，均实际触发 HTTP 500；其余断言通过。
3. 完成重构与类型修复，并补充合法图片素材的确认导入回归，共新增 **22 个用例**。
4. 最终全套后端离线回归：**187 passed，14 skipped**；常规 Ruff 对 `app` 与 `tests` 检查通过；插件复扫关闭本轮 9 条告警。

新测试见 [test_sonar_refactoring.py](../../code/backend/tests/unit/test_sonar_refactoring.py) 与 [test_content_import.py](../../code/backend/tests/integration/test_content_import.py)。既有学习流程、幂等提交、暂停期间反馈失效、鉴权和资源生命周期测试也一起运行。

14 个跳过项为 8 个真实 MongoDB 测试及 6 个 PostgreSQL/pgvector 测试。离线入口隔离本地 `.env` 与启动存储，没有访问真实模型或业务数据库。日志保留了 pytest 插件导入和 Starlette/httpx 弃用警告。没有运行覆盖率或性能基准，不作覆盖率与速度提升承诺。

## 7. 复现步骤与提交材料

在 VS Code 依次打开第 2 节列出的六个 Python 文件，执行命令面板中的 `Analyze Current File with SonarQube`，等待分析完成。在 Problems 或 SonarQube Findings 中查看全部结果；可通过 `Show SonarQube for IDE Output` 核对分析完成日志。截图应包含文件名、规则和结果数量，不要截取 `.env` 内容。

项目根目录执行补充检查：

```bash
code/backend/.venv/bin/ruff check code/backend/app code/backend/tests
code/backend/.venv/bin/ruff check code/backend/app --select C901 --output-format=json
code/backend/.venv/bin/python scripts/run_offline_backend_tests.py -q -rs
```

完整圈复杂度度量通过将 Ruff `lint.mccabe.max-complexity` 临时设为 0 导出；这只是取数命令，不修改仓库阈值。Pylint 使用 [quality.pylintrc](../../code/backend/quality.pylintrc)，显式传入 `app/` 下全部 91 个 Python 文件；具体参数见 `commands.json`。

提交材料包括两份 Markdown、`evidence/sonarqube-ide/`、对应源码与测试。该目录是本轮 SonarQube 报告的证据源；旧的 `evidence/code-quality/` 保留为此前 Ruff 重构的历史记录，不混用其基线数值。成员评审、真实数据库补验和正式提交信息见[评审记录](code_review.md)。
