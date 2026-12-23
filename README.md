# OwlOwlGo

[![CI](https://github.com/tianyew/OwlOwlGo-ECNU/actions/workflows/ci.yml/badge.svg)](https://github.com/tianyew/OwlOwlGo-ECNU/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

OwlOwlGo 是面向成年汉语学习者的 Vue 3 + TypeScript 学习网页，后端使用 Python + FastAPI。学习者完成 16 题读写前测后，可从旅游出行、日常生活、校园交流和古诗入门中选择方向，按每天可用时间安排五个单元，完成小测与后测，再从学习画像进入错题复习。旧版 8 题拼音前测仍兼容。

**[课程交付清单](docs/delivery.md) · [当前功能与缺口](docs/requirements/implementation-status.md) · [交互原型](docs/software/prototype/README.md) · [本次验证](docs/testing/verification.md)**

正式判分由服务端完成。规则排课可独立运行。[课程正文和单元小测](docs/software/generated-lessons.md)可参考 HSK 检索资料，[小鸮伴学](docs/software/ai-assistant.md)提供课程答疑、引用和记忆管理。正式存储使用 MongoDB，检索默认关闭，启用后默认使用 MongoDB Vector Search。

## 快速开始

已有 Docker Compose 时，按[Docker 单机部署与验收指南](docs/software/deployment.md)准备两份环境文件，设置独立的数据库密码，在仓库根目录启动。

```bash
docker compose --env-file .env -f infrastructure/compose.yaml up -d --build
docker compose --env-file .env -f infrastructure/compose.yaml ps -a
curl -fsS http://127.0.0.1:8080/api/v1/learning/curriculum
```

初始化服务成功退出、网关就绪后，访问 <http://127.0.0.1:8080>。从“我的学习”开始前测。没有模型密钥时，可验证基础课程和服务端判分。

本机开发请看[开发与配置指南](docs/development.md)，前端默认 5173，后端 8000。运行[自动化测试](tests/README.md)或按[用户任务](tests/owlowlgoagent_demo_user_test/README.md)检查完整流程。已有数据的环境升级前先读[迁移与恢复手册](docs/software/mongodb-migration-runbook.md)。

## 仓库结构

```text
OwlOwlGo-ECNU/
├─ docs/                     # 正式文档与课程交付物
│  ├─ requirements/          # 问题定义、功能与非功能需求
│  ├─ algorithm/             # 算法说明、技术调研与选型依据
│  ├─ software/              # 原型、架构、接口、评审与部署
│  │  ├─ prototype/          # 原型流程与截图入口
│  │  └─ deployment.md       # 部署与运行验收
│  ├─ testing/               # 测试矩阵与执行记录
│  ├─ mgmt/                  # 项目计划、沟通与风险管理
│  ├─ retrospection/         # 迭代复盘与经验总结
│  ├─ adr/                   # 架构决策记录
│  └─ development.md         # 配置、部署与开发命令
├─ code/                     # 源码与各模块依赖
│  ├─ backend/               # API、业务编排、数据访问与后端测试
│  │  └─ app/domain/         # 内容、前测、排课、干预与画像规则
│  ├─ frontend/              # H5 客户端与前端测试
│  └─ core_engine/           # 核心规则索引，实际实现保留在后端
├─ tests/                    # 回归用例与用户测试
│  ├─ unit/                  # 规则与输入边界
│  ├─ integration/           # API 场景
│  ├─ e2e/                   # Chromium 主流程
│  └─ owlowlgoagent_demo_user_test/  # 真人试用任务与记录表
├─ figures/                  # 图表及可编辑源文件
├─ infrastructure/           # Docker、Nginx 与部署配置
├─ scripts/                  # 开发辅助脚本
├─ .github/                  # CI、Issue 与 PR 模板
├─ .env.example              # 环境变量模板
├─ CONTRIBUTING.md           # 协作规范
├─ LICENSE                   # MIT 许可证
└─ README.md                 # 项目入口
```

源码按前后端独立维护；模块测试分别放在 `code/backend/tests/` 和 `code/frontend/tests/`，跨系统测试放在根目录 `tests/`。核心策略见[引擎索引](code/core_engine/README.md)，各层职责见[后端说明](code/backend/README.md)和[前端说明](code/frontend/README.md)。

## 文档与协作

| 入口 | 内容 |
| --- | --- |
| [文档索引](docs/README.md) | 正式文档与课程成果导航 |
| [工程问题定义](docs/requirements/problem_definition.md) | 背景、目标用户与 MVP 边界 |
| [功能规格](docs/requirements/functional_spec.md) / [非功能需求](docs/requirements/nonfunctional_spec.md) | 详细需求与验收标准 |
| [系统架构](docs/software/architecture.md) | 技术栈、模块关系与设计约束 |
| [当前代码架构](docs/software/code-architecture.md) | 已实现模块、调用关系、结构评估与维护边界 |
| [开发与配置指南](docs/development.md) | 环境配置、容器启动与开发检查 |
| [项目计划](docs/mgmt/project-plan.md) | 17 周安排、完成度与风险 |
| [贡献指南](CONTRIBUTING.md) | 分支、提交、Issue 与 PR 流程 |

本项目为[智能软件工程实践课程](https://github.com/bettermorn/IntelligentSWEPractice)作品。正式需求与设计随代码保存在 `docs/`；会议纪要、FAQ 和讨论资料使用 GitHub Wiki；任务与缺陷使用 Issues/Projects 管理。

## 汉语产品与架构设计

- [产品定义与目标用户](docs/requirements/problem_definition.md)
- [页面设计与功能优先级](docs/software/product-design.md)
- [系统架构与模块职责](docs/software/architecture.md)
- [数据模型与集合](docs/software/data-model.md)
- [API 调用契约](docs/software/api-contract.md)

RAG 入库、检索与团队调用见[基础模块指南](docs/software/rag.md)。


## License

[MIT License](LICENSE)
