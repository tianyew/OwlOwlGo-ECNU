# MongoDB 持久化文档模型

目标集合包括用户、学习进度、正式作答、诊断、计划修订、复习、内容版本和知识片段。使用Pydantic定义应用数据契约，为关键字段配置MongoDB validator；唯一索引与版本升级一起管理。公共字段和集合归属见[数据模型](../../../../../docs/software/data-model.md)。

PostgreSQL账号表模型已删除；账号集合validator与索引在 `app/db/mongo.py` 中定义。历史事件独立存储，关联删除由业务服务负责，不依赖外键级联。
