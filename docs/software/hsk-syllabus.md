# 新版 HSK 大纲预处理与导入

[离线脚本](../../code/backend/scripts/hsk_syllabus.py)适用于 2025 年 11 月发布、2026 年 7 月实施的 406 页 HSK 考试大纲 PaddleOCR-VL-1.8 JSON。其他版次、页序和 OCR 布局需要先核对章节起始页、词汇表每页 40 行及书写字跨页合并方式。原始 Markdown 仅供对照。

## 生成并检查片段

在仓库根目录执行。以下示例用于已完成审核并确认教学使用许可的资料。仅做内部预览时去掉 `--publish` 与 `--license`。

```sh
input="$HOME/Downloads/新版HSK考试大纲1219.pdf_by_PaddleOCR-VL-1.8.json"
out=code/backend/local-data/hsk-2025-11
code/backend/.venv/bin/python code/backend/scripts/hsk_syllabus.py prepare "$input" \
  --out "$out" --version 1 --publish \
  --license '用户确认已获本项目教学检索使用许可（2026-12-16）'
```

输出目录受 Git 和 Docker 构建上下文的忽略规则保护。再次执行会重写该目录下的三个输出文件。建议在新目录中复核修改。

- `syllabus.jsonl` 每行对应一个类别和等级，含元信息及预切好的 `chunks`。导入使用下方专用命令，以保留语义边界。
- `report.json` 记录来源 SHA-256、片段数量、合并页范围和排除原因。
- `excluded.jsonl` 保留待核对的 PDF 页码和 OCR 原文。修正时对照 PDF，避免仅凭序号推断缺字或等级。

任务按交际目标分段，话题、语法按表格行展开。词汇每组最多 20 条，仅使用词条及原有数字标记，省略易误识别的拼音和词性。认读字与书写字按编号排序，每组最多 50 字。页码从 PDF 封面计为第 1 页，跨页表格标明范围。自动检查不能保证所有 OCR 文字准确。

## Docker 导入与续跑

确保 Docker 后端、MongoDB 和 Ollama 已启动。先复制脚本并预检。重建容器后需要重新复制脚本。

```sh
compose_hsk() {
  docker compose --env-file .env -f infrastructure/compose.yaml "$@"
}
compose_hsk cp code/backend/scripts/hsk_syllabus.py backend:/tmp/hsk_syllabus.py
compose_hsk exec -T -e PYTHONPATH=/app backend python /tmp/hsk_syllabus.py \
  ingest --publish < "$out/syllabus.jsonl"
```

检查 `pending` 数量，确认需要写入后执行以下命令。内部草稿导入可省略 `--publish`。

```sh
compose_hsk exec -T -e PYTHONPATH=/app backend python /tmp/hsk_syllabus.py \
  ingest --publish --apply < "$out/syllabus.jsonl"
```

脚本复用后端的向量客户端和 MongoDB 发布流程。每份文档独立发布。中断后重跑相同命令，已导入的相同指纹和模型会跳过。相同版本发生内容或元数据变化时会拒绝覆盖。更新正文、审核状态或许可后用更高的 `--version` 重新生成。只读预检显示 `pending=0` 表示无待写入文档。

## 检索与引用

```sh
compose_hsk exec -T backend python -m app.services.knowledge_cli search \
  "HSK一级，怎么介绍自己的学校和课后活动？"
```

也可以通过知识库搜索接口使用 `filters.knowledge_point_id` 筛选 `hsk_syllabus`、`hsk_task`、`hsk_topic`、`hsk_vocab`、`hsk_read`、`hsk_write`、`hsk_grammar` 或 `hsk_level_3` 等标签。单一等级 1 至 6 同时标注 `difficulty`。合并等级用 `hsk_level_1-2` 或 `hsk_level_7-9`，不强行映射到单级。全方向通用的大纲未设置方向标签，按单一方向过滤时需另行检索通用资料。

按文档过滤可用 `{"query":"HSK三级词汇，图书馆","filters":{"document_id":"hsk-2025-11-vocab-3"}}`。本次测试中，单搜“图书馆”对应片段排第二，带级别和类别时排第一。向量相似度只能找相关内容，判断词汇等级时需核对词表中是否确实包含该词。
