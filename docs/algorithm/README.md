# 学习规则、参数与算例

[论文调研](research.md)记录参考方案。下文对应 `f5625ec` 的[实际实现](../../code/core_engine/README.md)，参数是当前工程规则，教学效果仍待学习者验证。

## 1. 读写前测

[蓝图](../../code/backend/app/domain/content/pretest_items.json)包含四档各三道阅读题、两道基础书写和两道开放表达。[判分器](../../code/backend/app/domain/learner/pretest.py)生成试卷时洗牌选择项并同步更新答案索引。未提交的公开试卷去除正确答案、样例和评分要点。

阅读从低到高逐档检查 `3 × 正确数 ≥ 2 × 本档题数`，且必须连续达标。若各档答对 3、2、1、3 题，报告停在第 2 档。跳过单列且不计正确。基础书写经 NFKC 规范化、去空白与标点后比对可接受答案。开放题记为待评价，反馈与阅读分档分开。对 n 道题、k 档，分档筛选扫描 k 次，固定四档时为线性时间，报告占 O(n) 空间（题目长度有上限）。

## 2. 先修顺序与每日预算

[策略表](../../code/backend/app/domain/planning/unit_policy.py)把每个方向串成五个单元，默认时长依次为 20、25、20、25、20 分钟。数据库可覆盖审核状态与时长。[排课器](../../code/backend/app/domain/planning/scheduler.py)保留已完成成果，将其从必学集合移除，按先修边统计入度。初始可选单元和每次新解锁的单元分别按目录顺序入队。

按出队顺序逐个装入当天，超过预算就开新的一天，不拆课。以下同一方向均从零进度开始。

| 每天分钟数 | 结果 | 原因 |
| --- | --- | --- |
| 9 | 拒绝 | 偏好要求 10–120 的整数 |
| 20 | `budget_too_small` | 第一课能放下，后面的 25 分钟单元放不下 |
| 30 | 5 天 | 任意相邻两课合计 45 分钟 |
| 60 | 3 天，45 / 45 / 20 | 前两天各两课，最后一天一课 |

未满足且缺失的先修返回 `missing_prerequisite`，环返回 `prerequisite_cycle`。已全部完成时返回 `all_completed`。V 个单元、E 条边，建图和遍历用 O(V+E)，计入分批排序的时间上界为 O(V log V+E)，空间 O(V+E)。计划说明可回退为规则文本，模型无权更换排课结果。见[调度测试](../../code/backend/tests/unit/test_scheduler.py)。

## 3. 由作答生成画像与复习队列

[画像](../../code/backend/app/domain/learner/profile.py)按提交时间整理正式记录，排除 `legacy_answers`，按 `source_question_id` 分别取首次和最近结果。七个能力维度与六个认知层级交叉统计。对 N 道不同题源，得分为正确题源数除以 N 再乘 100，保留一位小数。N 为零时分数为空。`confidence = min(1, N / 5)` 表示证据数量，不能解释为掌握概率。

例如先答错 A、答对 B、再答对 A，首次 50 分，最近 100 分，独立题源 2，重复 1，置信字段 0.4。最近仍错的题进入复习队列，最多返回 10 道。针对性排序优先保留未通过变式的题，再看至少有两道题源的能力格最近表现，同优先级按时间从新到旧。变式结果单列，正式原题改对才能消除该错题。

对 R 次正式提交、M 条题目结果，提交排序为 O(R log R)，单次题源汇总为 O(M)，另对 W 个未改正题源排序需 O(W log W)。[考点映射](../../code/backend/app/domain/learner/points.py)区分内置技能、生成词汇、题库标签与旧题类别。新课只取本方向最近得分低于 70 且通过文本检查的最多三个弱项，分数相同时优先证据多的考点。

## 4. 课程和小测如何使用检索

[HSK 材料选择](../../code/backend/app/services/hsk_materials.py)优先采用阅读档位，缺少报告时按自报水平映射，裁剪到 1–6。任务与语法各检索一次，每次最多 2 段、最低相似度 0.32、上下文上限 1700 字符。按片段 ID 去重，过滤空白和不合适文本，至多得到 4 段。远端向量化和检索延迟单独计量。

- 正文缺少命中时仍可用固定大纲生成，生成失败可查看基础课程。
- 绑定已选正文的[个性化试卷](../../code/backend/app/services/lesson_quiz.py)缺少有效资料或持续校验失败时整卷回退到内置题。相同正文复用冻结试卷。正式判分取服务端保存的答案。
- 排课直接使用先修关系与预算。伴学使用独立的[检索逻辑](../../code/backend/app/services/companion_retrieval.py)，不能把 HSK 出题参数套给所有调用方。

验证入口见[课程与变式测试](../../code/backend/tests/integration/test_personalization.py)、[试卷测试](../../code/backend/tests/integration/test_lesson_quiz.py)及[用户测试](../../tests/owlowlgoagent_demo_user_test/README.md)。
