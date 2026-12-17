# Learner

[pretest.py](pretest.py) 按[读写蓝图](../content/pretest_items.json)生成并评定 16 题前测。[points.py](points.py) 关联题源与考点，[study_focus.py](study_focus.py) 根据正式证据给出学习重点。下列八题资料用于旧版兼容。

`assessment_items.json` 保存八题文字辨识前测。
`evidence.py` 使用内容目录中的前测生成逐题证据和缓存指纹；提示词版本由调用方传入，不依赖 LLM 适配器。
`profile.py` 按正式提交重建七个语言维度 × 六类认知目标的证据矩阵。
当前规则 `first-evidence-v1` 使用不同来源题目的首次作答正确率，最近练习表现单独展示。
同题重测或后测中的选项变序不增加覆盖，未测评的分数为 null。

现有题目覆盖拼音声调、词汇句式和古诗理解的部分记忆/理解/应用目标。
提示权重、开放表达、耗时基线和架构草案的动态加权能力算法仍待实现及校准。
数据规则与迁移见 `docs/software/server-unit-demo.md`。
