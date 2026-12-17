# 本轮 SonarQube for IDE 证据

> Git 忽略 `*.log`。本目录提及的 5 份历史日志未随仓库分发，以下记录其原用途。可核对[扫描索引](sonar-results.json)、[检查命令](commands.json)和[文件快照清单](manifest.json)。测试数量沿用原报告，无法从仓库复查完整日志。

对应 [代码质量报告](../../code_quality.md) 和 [代码评审记录](../../code_review.md)，执行日期为 2026-12-03。

- `before-findings.png`：直接截取 VS Code Problems，展示 9 条来源为 SonarQube 的告警。
- `before-feedback.png`：直接截取反馈校验函数及 S3776 规则详情。
- `before-import.png`：扫描过程中的补充截图；只显示当时已加载文件的部分结果，不作为最终总数依据。
- `before-findings.txt`：Problems 面板无障碍树的文字摘录，不是插件原生导出格式。
- `sonar-before.log` / `sonar-after.log`：已安装插件的实际分析日志摘录。保留文件路径、分析规则信息、时间、完成状态和问题数量。扫描中未修改的两个文件复用同一版本的已完成结果。
- `sonar-results.json`：上述日志的文件与时间索引；多文件一次分析的数量属于该次分析，不能重复相加。
- `before/` / `after/`：六个扫描目标的源文件快照；`refactoring.patch` 只比较本轮前后，不包括此前重构。
- `manifest.json`：HEAD、基线说明、前后哈希及补充扫描的全部 91 个源码文件清单。
- `ruff-*`、`complexity-*`、`duplication-*`：Ruff/Pylint 的原始输出，不能称为 SonarQube 的指标。
- `commands.json`：补充扫描命令与退出码；临时目录路径是当时运行位置，不要求仍存在。
- `tests-before.log`：原有 165 项测试通过、14 项跳过。
- `tests-new-before.log`：生产修改前的新增边界测试与已有导入用例，3 个失败用于证明图片输入缺陷。
- `tests-after.log`：最终 187 项通过、14 项跳过；`lint-after.txt` 覆盖源码及测试。

截图未经改写或合成。重构后截图因桌面连接不可用暂缺，实际复扫日志已经保存。不要把旧目录 `../code-quality/` 的结果混入本轮基线；它记录的是此前 Ruff 重构阶段。

Ruff/Pylint 的重构前全量源码通过复制当前 `app/`，再用 `before/` 中六个文件覆盖得到。只有这六个目标中的四个文件在本轮发生修改；其余文件的前后哈希一致。由此保证前后都是相同的 91 个文件，区别是本轮代码改动。
