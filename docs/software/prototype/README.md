# 学习原型与交互说明

按[开发指南](../../development.md)启动，用新测试账号打开首页。当前入口由 [App.vue](../../../code/frontend/src/App.vue) 按用户创建学习空间，[LearningJourney.vue](../../../code/frontend/src/features/assessment/LearningJourney.vue) 控制视图切换。下面的节点是页面状态，可从同一个网址逐步访问。

## 从学习目标到复习

```mermaid
flowchart TD
  A[注册并登录] --> B[我的学习]
  B --> C[读写前测 · 16 题]
  C --> D[阅读分档与书写反馈]
  D --> E[选择方向 · 目标 · 每天分钟]
  E --> F[候选安排]
  F -->|修改设置| E
  F -->|接受计划| G[单元正文]
  G -->|生成失败| H[基础课程]
  G --> I[单元小测]
  H --> I
  I -->|有错题| J[画像与错题复习]
  J -->|回看课程或做变式| G
  I -->|全部答对| K[记录完成 · 继续学习]
  K --> L[方向后测与报告]
  B --> M[我的课程]
  M -->|恢复计划或切换正文| G
  G --> N[小鸮答疑与参考资料]
```

## 可操作的页面状态

| 页面与入口 | 用户动作 | 可见反馈与退出方式 |
| --- | --- | --- |
| [读写前测](../../../code/frontend/src/features/pretest/ReadingWritingPretest.vue) | 从“我的学习”开始，答题或选“暂不会，跳过本题” | 已保存后刷新可继续。提交后查看分档和逐题表现，独立测评期间隐藏伴学 |
| 学习方向 | 选择“旅游出行”，输入“学会旅游问路”和每天 30 分钟，生成安排 | 先显示候选，接受后进入“礼貌问路与方位”。已有课程时可预览并取消，切换须确认 |
| [单元正文](../../../code/frontend/src/features/assessment/GeneratedLesson.vue) | 查看已保存正文，或请求重新生成 | 新版先预览，可保留原文。无模型时看基础课程。自练答案独立展开 |
| [单元小测](../../../code/frontend/src/features/assessment/ServerUnitQuiz.vue) | 选择答案并提交，查看解析后重新练习 | 提交前隐藏答案。全对后显示完成 1 / 5，刷新后仍可查看 |
| [课程库](../../../code/frontend/src/features/assessment/CourseLibrary.vue) | 展开方向，回看其他版本，再返回课程列表 | 回看不改变在学正文。选用新版须确认，恢复历史计划时检查上次单元 |
| [小鸮](../../../code/frontend/src/features/companion/StudyCompanion.vue) | 在课程中请求讲解，展开参考资料或收起面板 | 有经校验的引用时可查看来源。切换单元后检查课程标题，避免沿用上一课的对话 |
| [错题复习](../../../code/frontend/src/features/assessment/ReviewQueue.vue) | 从画像进入，翻页、回看原课程、返回错题 | 保留当前题位置。变式练习单独反馈，原题改对后再检查队列 |

桌面用 Tab、空格和 Enter 完成选择与提交。手机可用 390 × 844 视口检查按钮换行、悬浮小鸮拖动、正文与错题页横向溢出。自动化走查见[浏览器脚本](../../../tests/e2e/test_learning_journey.py)，真人任务见[用户测试](../../../tests/owlowlgoagent_demo_user_test/README.md)。

## 原型存档

[原始页面清单](../../requirements/cards/screens.md) · [带标注的导航图](../../../figures/requirements/actual/navigation.png) · [可点击的本地导航](../../../figures/requirements/actual/navigation.html)

下图记录早期界面位置，便于对照开发卡。旧版拼音前测、预设安排与示例伴学的截图不能充当当前读写前测、课程生成和记忆功能的验收证据。

| 方向选择 | 单元作答 | 学习画像 |
| --- | --- | --- |
| ![方向选择原型](../../../figures/requirements/actual/F07-directions.png) | ![单元小测原型](../../../figures/requirements/actual/F11-unit-quiz.png) | ![学习画像原型](../../../figures/requirements/actual/F16-profile.png) |
