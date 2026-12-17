# 源码

- [backend/](backend/README.md)：FastAPI 服务、业务编排、数据库与外部服务适配。
- [frontend/](frontend/README.md)：Vue H5 客户端、页面、状态与交互。

[core_engine/](core_engine/README.md) 提供核心规则索引。实际规则保留在 `backend/app/domain/`，应用服务与仓储负责模型请求和数据读写，没有新增引擎包。

模块测试就近放在 `backend/tests/` 和 `frontend/tests/`；跨系统测试位于根目录 [tests/](../tests/README.md)。从仓库根目录执行的启动与安装命令见 [README](../README.md#快速开始)。
