# Chromium 学习主流程

在[隔离副本](../README.md)安装前端依赖和后端开发依赖。激活后端虚拟环境后，从仓库根目录运行。

```bash
python -m pip install -e "./code/backend[dev,e2e]"
python -m playwright install chromium
python -m pytest -c tests/pytest.ini tests/e2e -q
```

[测试脚本](test_learning_journey.py)自行选择本机端口，启动 Uvicorn、Vite 和无头 Chromium，退出时停止进程。需允许绑定本机端口。服务日志和截图位于 pytest 临时目录，失败时先检查 `backend.log` 和 `frontend.log`。

| 参数 | 具体检查 |
| --- | --- |
| `generated_lessons=False` | 新账号注册、前测逐题跳过、接受安排、基础课程、错题与画像、回看课程后返回原位置、重新全对和刷新恢复 |
| `generated_lessons=True` | 计划说明重试、生成正文、保留原文、资料引用与记忆、手机视口、课程库版本切换、切换方向再恢复原课程 |

两条路径均使用真实页面和 HTTP、临时 JSON 记录及进程内内容库。生成分支注入测试模型、伴学仓储和模拟检索。这里的“跳过”用于验证流程，可用性测试请按[真人任务](../owlowlgoagent_demo_user_test/README.md)让学习者独立作答。
