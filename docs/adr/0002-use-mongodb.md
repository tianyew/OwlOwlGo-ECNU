# ADR-0002：业务持久化与检索统一采用 MongoDB

- 日期：2026-12-01
- 状态：Accepted（目标选型已确认；实现与迁移待验收）
- 范围：数据库技术方案，延续[ADR-0001](0001-chinese-web-architecture.md)的模块化单体。

## 背景

五人按业务模块并行开发，数据结构仍在迭代。用户明确要求将数据库文档统一为 MongoDB。当前代码已有 PostgreSQL 账号和 pgvector 检索，学习数据仍在 JSON；这些是迁移来源，不是目标选型。

## 决策

1. 业务采用 MongoDB + PyMongo + Pydantic；各模块负责自己的集合、仓储、索引和结构升级，先统一公共 ID、接口和事务规则。
2. 业务 ID 沿用 UUID 字符串，数据库时间为 UTC BSON Date；历史事件独立存储，当前状态有限内嵌。采用唯一索引、条件更新和副本集事务保障幂等及一致性。
3. RAG 采用 MongoDB Vector Search，使用经验证的托管或自建搜索部署；普通 standalone 数据库不等于具备搜索与事务能力。
4. LangGraph 使用 MongoDB 检查点适配；可选 Mem0 通过 MongoDB 向量适配验证，独立集合和生命周期。两者不作为正式成绩来源。
5. 当前运行步骤归档在[迁移前说明](../software/current-storage-runtime.md)。按[迁移计划](../software/mongodb-integration-plan.md)实施，失败不自动回退旧存储。

## 影响与验证

灵活文档结构减少新增可选字段时的数据库变更步骤，但公共契约、索引、旧数据兼容和跨集合事务仍需管理。现有账号和知识仓储需要替换，RAG分数、可见性及索引更新延迟需重新验收。MongoDB副本集、搜索部署、备份恢复和CI需要配套，不因更换文档而完成。无需预先设计全部集合，也不承诺未压测的容量或性能。
