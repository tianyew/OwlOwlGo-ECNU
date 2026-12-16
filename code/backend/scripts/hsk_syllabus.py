"""Prepare the 406-page PaddleOCR export of the November 2025 HSK syllabus."""

import argparse
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from html import unescape
from pathlib import Path

PREFIX = "hsk-2025-11-"
LABELS = {
    "task": "任务",
    "topic": "话题",
    "vocab": "词汇",
    "read": "认读字",
    "write": "书写字",
    "grammar": "语法",
}
LEVELS = ("1", "2", "3", "4", "5", "6", "7-9")
HEADINGS = dict(zip("一二三四五六", LEVELS[:6], strict=True))
HEADINGS.update({"七一九": "7-9", "七—九": "7-9", "七至九": "7-9", "一至二": "1-2"})
TITLE = "中文水平考试（HSK）考试大纲（2025-11 发布）"
HAN = r"[\u3400-\u9fff]"
CHUNK_LIMIT = 960


def level_of(title):
    text = title.replace("級", "级").replace("级）～（", "至")
    match = re.match(r"HSK（(.+?)级）", text)
    if not match or match[1] not in HEADINGS:
        raise ValueError(f"无法识别等级 {title[:45]}")
    return HEADINGS[match[1]]


def table_rows(table):
    """Expand PaddleOCR's simple HTML grid before splitting into independent rows."""
    pending = {}
    for row in re.findall(r"<tr>(.*?)</tr>", table, re.S):
        cells = {col: value for col, (_, value) in pending.items()}
        pending = {i: (n - 1, val) for i, (n, val) in pending.items() if n > 1}
        col = 0
        for attrs, value in re.findall(r"<td([^>]*)>(.*?)</td>", row, re.S):
            while col in cells:
                col += 1
            spans = {k: int(n) for k, n in re.findall(r'(rowspan|colspan)="(\d+)"', attrs)}
            width, height = spans.get("colspan", 1), spans.get("rowspan", 1)
            if not 1 <= width <= 5 or not 1 <= height <= 200:
                raise ValueError("异常表格跨度")
            value = unescape(re.sub(r"<[^>]*>", "", value)).strip()
            for offset in range(width):
                cells[col] = value if offset == 0 else ""
                if height > 1:
                    pending[col] = (height - 1, cells[col])
                col += 1
        yield [cells.get(i, "") for i in range(max(cells, default=-1) + 1)]


def vocab_rows(text):
    if text.startswith("<table"):
        for row in list(table_rows(text))[1:]:
            yield " ".join(row)
        return
    body = text.partition("词性")[2].strip()
    # Serial numbers are often glued to the preceding part of speech.
    # Split even when the following level is missing so the previous word stays intact.
    for item in re.split(
        r"(?<![\d-])(?=\d{2,5}\s+(?:[1-7（]|" + HAN + r"))|(?<![\d-])(?=\d\s+1[ （])", body
    ):
        if item.strip():
            yield item.strip()


def word_of(row):
    # Pronunciation and part of speech have OCR errors. Index the headword only.
    match = re.fullmatch(
        r"(\d+)\s+([1-6]|7-9)\s*(?:（[\d、\-]+）\s*)*"
        r"([\u3400-\u9fff]+[0-9]?)\s+.+",
        row,
        re.S,
    )
    return match.groups() if match else None


def page_label(first, last):
    return f"PDF 第{first}" + (f"–{last}" if last != first else "") + "页"


class Syllabus:
    def __init__(self, data):
        if len(data) != 406:
            raise ValueError("仅支持本版 406 页 PaddleOCR JSON，禁止套用其他版次的页码")
        self.pages = {}
        for number, page in enumerate(data, 1):
            blocks = page["prunedResult"]["parsing_res_list"]
            self.pages[number] = [
                (block["block_label"], block["block_content"].strip())
                for block in blocks
                if block["block_content"].strip()
                and block["block_label"] not in {"header", "footer", "number", "image", "seal"}
            ]
            if self.pages[number] and self.pages[number][-1][1] == str(number - 3):
                self.pages[number].pop()
        if "2025-11" not in self.text(1) or "HSK" not in self.text(1):
            raise ValueError("请核对大纲版次")
        for p, name in zip(
            (4, 58, 79, 355, 385), ("任务", "话题", "词汇", "汉字", "语法"), strict=True
        ):
            if self.text(p) != name + "大纲":
                raise ValueError(f"第 {p} 页章节不匹配")
        self.chunks = defaultdict(list)
        self.issues = []
        self.counts = Counter()
        self.merged = []

    def text(self, page):
        return " ".join(t for _, t in self.pages[page])

    def flag(self, page, reason, raw):
        self.issues.append({"pdf_page": page, "reason": reason, "ocr": raw})

    def add(self, kind, level, first, last, rows, size=20, heading=""):
        if not rows:
            return
        label = f"HSK {level}级｜{LABELS[kind]}｜{page_label(first, last)}"
        head = f"【{label}】\n" + (heading + "\n" if heading else "")
        group = []
        for row in rows:
            if not row.strip() or len(head) + len(row) > CHUNK_LIMIT:
                self.flag(first, "空行或单行过长", row)
                continue
            if len(group) >= size or len(head + "\n".join([*group, row])) > CHUNK_LIMIT:
                self.chunks[kind, level].append(head + "\n".join(group))
                group = []
            group.append(row)
        if group:
            self.chunks[kind, level].append(head + "\n".join(group))

    def tasks(self):
        level = heading = scene = ""
        first = last = 0
        rows = []
        for p in range(5, 58):
            for label, text in self.pages[p]:
                if label in {"doc_title", "paragraph_title"}:
                    if rows:
                        self.add("task", level, first, last, rows, heading=scene + heading)
                        self.counts["task"] += 1
                        rows = []
                    first = p
                    if text.startswith("HSK"):
                        level, scene, heading = level_of(text), "", ""
                    elif text.endswith("场景"):
                        scene, heading = text + "｜", ""
                    else:
                        heading = text
                elif label == "text":
                    rows.append(text.lstrip("▶➢● "))
                    last = p
        if rows:
            self.add("task", level, first, last, rows, heading=scene + heading)
            self.counts["task"] += 1

    def tables(self, kind, start, stop):
        level = ""
        for p in range(start, stop):
            for label, text in self.pages[p]:
                if text.startswith("HSK"):
                    level = level_of(text)
                elif label == "table":
                    last = p
                    while last + 1 < stop and not any(
                        tag == "table" or t.startswith("HSK") for tag, t in self.pages[last + 1]
                    ):
                        last += 1
                    if last > p:
                        self.merged.append([p, last])
                    grid = list(table_rows(text))
                    width = 3 if kind == "topic" else 4
                    if not grid or len(grid[0]) != width:
                        raise ValueError(f"第 {p} 页表头异常")
                    rows = []
                    for row in grid[1:]:
                        if row and re.fullmatch(r"\d+个", row[0]):
                            continue
                        row = ["" if cell == "汉考国际" else cell for cell in row]
                        if kind == "topic" and row and row[0] in {"国际", "国际自然与环境"}:
                            row[0] = row[0].removeprefix("国际")
                        if len(row) != width or not any(row) or "汉考" in "".join(row):
                            self.flag(p, "表格列数异常、空行或疑似水印", row)
                            continue
                        if kind == "grammar":
                            # Merged category cells are unreliable. Prefer the specific subtopic.
                            if row[1] in {"前缀", "后缀"} and "一" in row[-1]:
                                self.flag(p, "词缀连接号疑似被识别为一", row)
                                continue
                            row = row[2:] if row[2] and row[3] else row[1:]
                            if not any(row):
                                self.flag(p, "缺少语法内容", row)
                                continue
                        line = " / ".join(filter(None, row))
                        if len(line) > 500:
                            self.flag(p, "表格行过长或重复", line)
                            continue
                        rows.append(line)
                    self.counts[kind] += len(rows)
                    self.add(kind, level, p, last, rows, size=8)
                else:
                    self.flag(p, "表格外的零散文本", text)

    def words(self):
        for p in range(80, 355):
            text = self.text(p)
            if not text:
                continue
            last = p
            while last < 354 and not self.text(last + 1):
                last += 1
            if last > p:
                self.merged.append([p, last])
            items = list(vocab_rows(text))
            if len(items) != 40 * (last - p + 1):
                self.flag(p, "词汇行数与版面不符", text)
                continue
            groups = defaultdict(list)
            for offset, item in enumerate(items):
                expected = 40 * (p - 80) + offset + 1
                word = word_of(item)
                if not word:
                    self.flag(p, "词汇缺等级或格式异常", item)
                    continue
                serial, level, value = word
                if int(serial) != expected:
                    self.flag(p, "词汇序号异常", item)
                    continue
                groups[level].append(value)
                self.counts["vocab"] += 1
            for level, words in groups.items():
                self.add(
                    "vocab",
                    level,
                    p,
                    last,
                    ["、".join(words[i : i + 20]) for i in range(0, len(words), 20)],
                    size=1,
                )

    def characters(self):
        # Pages 377–380 are one OCR block with four independently numbered lists.
        merged = re.split(r"(?<!\d)(?=1\.\s*" + HAN + ")", self.text(377))[1:]
        if len(merged) != 4 or any(re.search(r"\d+\.", self.text(p)) for p in (378, 379, 380)):
            raise ValueError("书写字跨页结构发生变化，请核对第 377–380 页")
        self.merged.append([377, 380])
        level = ""
        for p in range(356, 385):
            kind = "read" if p < 377 else "write"
            text = self.text(p)
            if text.startswith("HSK"):
                level = level_of(text)
            if 377 <= p <= 380:
                text = merged[p - 377]
            entries = defaultdict(set)
            for number, value in re.findall(r"(\d+)[.．、]\s*(" + HAN + "?)", text):
                entries[int(number)].add(value)
            if not entries:
                raise ValueError(f"第 {p} 页汉字解析失败")
            chars = []
            for n in range(min(entries), max(entries) + 1):
                if len(entries[n]) != 1 or "" in entries[n]:
                    self.flag(p, "汉字缺失或冲突", [n, sorted(entries[n])])
                    continue
                chars.append(next(iter(entries[n])))
            self.counts[kind] += len(chars)
            self.add(
                kind,
                level,
                p,
                p,
                ["、".join(chars[i : i + 50]) for i in range(0, len(chars), 50)],
                size=1,
            )

    def parse(self):
        self.tasks()
        self.tables("topic", 59, 79)
        self.words()
        self.characters()
        self.tables("grammar", 386, 407)
        for kind in LABELS:
            expected = set(LEVELS) if kind != "write" else {"1-2", *LEVELS[2:]}
            if {level for k, level in self.chunks if k == kind} != expected:
                raise ValueError(f"缺少等级或等级异常 {kind}")


def document(kind, level, chunks, version, license_text, public):
    return {
        "document_id": f"{PREFIX}{kind}-{level}",
        "title": f"{TITLE} · {level}级{LABELS[kind]}",
        "source": f"中外语言交流合作中心《{TITLE}》，PDF 页码见片段首行",
        "license": license_text,
        "content_version": version,
        "review_status": "approved" if public else "draft",
        "visibility": "public" if public else "internal",
        "answer_visibility": "teaching",
        "language": "zh",
        "knowledge_point_ids": ["hsk_syllabus", f"hsk_{kind}", f"hsk_level_{level}"],
        "difficulty": int(level) if level in LEVELS[:6] else None,
        "chunks": chunks,
    }


def prepare(args):
    if args.publish and not args.license:
        raise ValueError("公开教学检索需确认审核及使用许可，并提供 --license")
    data = args.input.read_bytes()
    syllabus = Syllabus(json.loads(data))
    syllabus.parse()
    docs = [
        document(*key, chunks, args.version, args.license or "待确认", args.publish)
        for key, chunks in syllabus.chunks.items()
    ]
    report = {
        "source_sha256": hashlib.sha256(data).hexdigest(),
        "documents": len(docs),
        "chunks": sum(len(d["chunks"]) for d in docs),
        "counts": syllabus.counts,
        "merged_pdf_pages": syllabus.merged,
        "excluded": Counter(item["reason"] for item in syllabus.issues),
    }
    args.out.mkdir(parents=True, exist_ok=True)
    for name, records in [("syllabus", docs), ("excluded", syllabus.issues)]:
        (args.out / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8"
        )
    (args.out / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False))


def validated(lines):
    from app.schemas.retrieval import KnowledgeDocument

    records = {}
    for line in lines:
        row = json.loads(line)
        chunks = row.pop("chunks")
        if not isinstance(chunks, list) or not chunks:
            raise ValueError("片段列表不能为空")
        doc = KnowledgeDocument(**row, text="\n\n".join(chunks))
        key = doc.document_id
        if not key.startswith(PREFIX) or key in records:
            raise ValueError(f"无效或重复的大纲 ID {key}")
        kind, level = key.removeprefix(PREFIX).split("-", 1)
        if level not in (*LEVELS, "1-2") or kind not in LABELS:
            raise ValueError(f"未知章节 {key}")
        head = f"【HSK {level}级｜{LABELS[kind]}｜PDF 第"
        if any(
            len(c) > CHUNK_LIMIT or not c.startswith(head) or not c.partition("\n")[2].strip()
            for c in chunks
        ):
            raise ValueError(f"片段标题、正文或长度错误 {key}")
        payload = {"metadata": doc.model_dump(exclude={"text"}), "chunks": chunks}
        fingerprint = hashlib.sha256(
            json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()
        ).hexdigest()
        records[key] = (doc, chunks, fingerprint)
    if not records:
        raise ValueError("没有大纲资料")
    return records


def load_documents(records, repo, embedder, apply, public):
    from app.db.repositories.mongo_knowledge import check_version

    pending = []
    for key, (doc, chunks, fingerprint) in records.items():
        if doc.visibility == "public" and (
            not public or doc.review_status != "approved" or doc.license == "待确认"
        ):
            raise ValueError("公开检索必须明确指定 --publish 并确认审核和许可")
        old = repo.db.rag_documents.find_one({"_id": key})
        check_version(old, doc.content_version, fingerprint)
        if old and old.get("deleted"):
            raise ValueError(f"拒绝自动恢复已删除的文档 {key}")
        if (
            old
            and old.get("fingerprint") == fingerprint
            and old.get("embedding_key") == embedder.key
        ):
            continue
        pending.append((doc, chunks, fingerprint))
    print(f"documents={len(records)} pending={len(pending)} apply={apply}", flush=True)
    if not apply:
        return
    for i, (doc, chunks, fingerprint) in enumerate(pending, 1):
        vectors = embedder.embed(chunks)
        ids = repo.replace(doc, fingerprint, embedder.key, chunks, vectors)
        print(f"{i}/{len(pending)} {doc.document_id} chunks={len(ids)}", flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="command", required=True)
    prep = commands.add_parser("prepare", help="离线解析 JSON，输出分组片段及排除记录")
    prep.add_argument("input", type=Path)
    prep.add_argument("--out", type=Path, required=True)
    prep.add_argument("--version", type=int, default=1)
    prep.add_argument("--license")
    prep.add_argument("--publish", action="store_true", help="仅用于已审核且获准教学检索的资料")
    ingest = commands.add_parser("ingest", help="从标准输入读取 syllabus.jsonl，默认仅预检")
    ingest.add_argument("--apply", action="store_true", help="写入当前 MongoDB 知识库")
    ingest.add_argument("--publish", action="store_true", help="允许写入已审核的公开教学资料")
    args = cli.parse_args()
    if args.command == "prepare":
        if args.version < 1:
            cli.error("版本号必须是正整数")
        prepare(args)
        return

    from app.core.config import Settings
    from app.db.mongo import mongo_client
    from app.db.repositories.mongo_knowledge import MongoKnowledgeRepository
    from app.db.vector_index import check_vector_index
    from app.integrations.embedding.client import CompatibleEmbedder

    records = validated(sys.stdin)
    settings = Settings()
    if settings.rag_backend != "mongodb" or not settings.rag_enabled:
        cli.error("请先启用 MongoDB RAG")
    with mongo_client(settings) as client:
        db = client[settings.mongodb_database]
        dimensions = settings.rag_embedding_dimensions
        check_vector_index(db, settings.rag_vector_index, dimensions)
        repo = MongoKnowledgeRepository(
            db, settings.rag_vector_index, dimensions, settings.rag_publication_timeout
        )
        load_documents(records, repo, CompatibleEmbedder(settings), args.apply, args.publish)


if __name__ == "__main__":
    main()
