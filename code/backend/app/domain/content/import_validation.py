"""Q-C row-level question import checks. Confirm never publishes."""

import csv
import hashlib
import io
import json
import zipfile
from dataclasses import dataclass, field

REGISTERED = {
    "hsk-3.0-draft": {
        "levels": {"1", "2", "3"},
        "skills": {"reading", "listening"},
        "question_types": {"single_choice", "listening_choice", "picture_choice"},
    },
    # 3–9 年级母语材料的 HSK 候选映射，不是已校准的正式等级。
    "hsk-3.0-candidate": {
        "levels": {str(level) for level in range(1, 7)},
        "skills": {"reading", "listening", "writing"},
        "question_types": {
            "single_choice",
            "listening_choice",
            "picture_choice",
            "judgment",
            "matching",
            "fill_or_short_answer",
            "open_response",
            "translation",
            "editing",
            "segmentation",
            "short_answer",
        },
    },
}
CHOICE_TYPES = {"single_choice", "listening_choice", "picture_choice"}
OPTIONAL_FIELDS = [
    "hsk_min_candidate",
    "hsk_max_candidate",
    "hsk_mapping_status",
    "hsk_mapping_basis",
    "mapping_version",
    "curriculum_band",
    "l2_level",
    "bloom_level",
    "language_dimension",
    "passage_id",
]
TEMPLATE_FIELDS = [
    "external_id",
    "version",
    "standard_id",
    "level",
    "skill",
    "question_type",
    "syllabus_reference",
    "knowledge_points",
    "prompt",
    "options_json",
    "answer_json",
    "explanation",
    "material_id",
    "part_id",
    "material_order",
    "audio_path",
    "image_paths_json",
    "transcript",
    "source",
    "usage_basis",
    "author",
    "topic_ids",
    "unit_ids",
    "allowed_uses",
]
MAX_CSV_BYTES = 2_000_000
MAX_ZIP_BYTES = 8_000_000
MAX_UNCOMPRESSED = 20_000_000


@dataclass
class RowIssue:
    row: int
    field: str
    message: str


@dataclass
class ImportReport:
    total: int = 0
    importable: int = 0
    error_count: int = 0
    duplicate_count: int = 0
    missing_material: int = 0
    issues: list[RowIssue] = field(default_factory=list)
    rows: list[dict] = field(default_factory=list)
    fingerprint: str = ""


def template_csv() -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=TEMPLATE_FIELDS)
    writer.writeheader()
    writer.writerow(
        {
            "external_id": "travel-demo-1",
            "version": "1",
            "standard_id": "hsk-3.0-draft",
            "level": "1",
            "skill": "reading",
            "question_type": "single_choice",
            "syllabus_reference": "方位表达 / 示例页",
            "knowledge_points": "问路;方位",
            "prompt": "请问，车站在哪儿？",
            "options_json": json.dumps(["在左边", "多少钱", "我叫车站"], ensure_ascii=False),
            "answer_json": "0",
            "explanation": "方位问句询问地点。",
            "material_id": "",
            "part_id": "",
            "material_order": "",
            "audio_path": "",
            "image_paths_json": "[]",
            "transcript": "",
            "source": "team",
            "usage_basis": "original",
            "author": "content",
            "topic_ids": "travel",
            "unit_ids": "travel-0",
            "allowed_uses": "unit",
        }
    )
    return buffer.getvalue()


def validate_csv(raw: bytes, zip_names: set[str] | None = None) -> ImportReport:
    if len(raw) > MAX_CSV_BYTES:
        raise ValueError("CSV 超出大小限制。")
    text = raw.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    names = list(reader.fieldnames or [])
    if names[: len(TEMPLATE_FIELDS)] != TEMPLATE_FIELDS:
        raise ValueError("请使用当前 UTF-8 CSV 模板，必填字段顺序与名称必须一致。")
    extra = names[len(TEMPLATE_FIELDS) :]
    unknown = [name for name in extra if name not in OPTIONAL_FIELDS]
    if unknown:
        raise ValueError(f"未登记的附加字段：{', '.join(unknown)}。")
    report = ImportReport(fingerprint=hashlib.sha256(raw).hexdigest())
    seen: dict[str, int] = {}
    zip_names = zip_names or set()
    for index, row in enumerate(reader, start=2):
        report.total += 1
        issues = _check_row(index, row, zip_names)
        key = f"{row.get('external_id', '').strip()}::{row.get('prompt', '').strip()}"
        if key in seen:
            issues.append(RowIssue(index, "external_id", "与本文件其他行重复。"))
            report.duplicate_count += 1
        else:
            seen[key] = index
        missing_asset = any(
            "素材" in item.message or item.field in {"audio_path", "image_paths_json"}
            for item in issues
        )
        if missing_asset:
            report.missing_material += 1
        if issues:
            report.issues.extend(issues)
            report.error_count += 1
        else:
            report.importable += 1
            report.rows.append(dict(row))
    return report


def inspect_zip(raw: bytes) -> set[str]:
    if len(raw) > MAX_ZIP_BYTES:
        raise ValueError("素材包超出大小限制。")
    names: set[str] = set()
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or name.startswith("\\") or ".." in name.split("/"):
                raise ValueError("素材包含有非法路径。")
            total += info.file_size
            if total > MAX_UNCOMPRESSED:
                raise ValueError("解压后体积超出限制。")
            if not info.is_dir():
                names.add(name)
    return names


def _check_row(index: int, row: dict, zip_names: set[str]) -> list[RowIssue]:
    issues: list[RowIssue] = []

    _check_required(index, row, issues)
    standard = REGISTERED.get((row.get("standard_id") or "").strip())
    if standard is None:
        issues.append(RowIssue(index, "standard_id", "不是已登记的大纲版本。"))
        return issues
    if (row.get("level") or "").strip() not in standard["levels"]:
        issues.append(RowIssue(index, "level", "等级不在已登记范围内。"))
    if (row.get("skill") or "").strip() not in standard["skills"]:
        issues.append(RowIssue(index, "skill", "技能不在已登记范围内。"))
    question_type = (row.get("question_type") or "").strip()
    if question_type not in standard["question_types"]:
        issues.append(RowIssue(index, "question_type", "题型不在已登记范围内。"))
    _check_choices(index, row, question_type, issues)
    _check_mapping(index, row, issues)
    _check_assets(index, row, zip_names, question_type, issues)
    return issues


def _check_required(index, row, issues):
    def need(column: str, label: str):
        if not (row.get(column) or "").strip():
            issues.append(RowIssue(index, column, f"{label}不能为空。"))

    for column, label in (
        ("external_id", "题目编号"),
        ("standard_id", "大纲版本"),
        ("level", "等级"),
        ("skill", "技能"),
        ("question_type", "题型"),
        ("syllabus_reference", "大纲依据"),
        ("knowledge_points", "知识点"),
        ("prompt", "题干"),
        ("explanation", "解析"),
        ("source", "来源"),
        ("usage_basis", "使用依据"),
        ("author", "作者"),
    ):
        need(column, label)
    try:
        version = int((row.get("version") or "0").strip())
        if version < 1:
            raise ValueError
    except ValueError:
        issues.append(RowIssue(index, "version", "版本须为正整数。"))


def _check_choices(index, row, question_type, issues):
    options = _check_options(index, row, question_type, issues)
    _check_answer(index, row, question_type, options, issues)


def _check_options(index, row, question_type, issues):
    options: list = []
    if question_type in CHOICE_TYPES or (row.get("options_json") or "").strip():
        try:
            options = json.loads(row.get("options_json") or "")
            too_short = question_type in CHOICE_TYPES and len(options) < 2
            if not isinstance(options, list) or too_short:
                raise ValueError
        except (ValueError, TypeError):
            issues.append(RowIssue(index, "options_json", "选项须为至少两项的 JSON 数组。"))
            options = []
    return options


def _check_answer(index, row, question_type, options, issues):
    if question_type in CHOICE_TYPES or (row.get("answer_json") or "").strip():
        try:
            answer = json.loads(row.get("answer_json") or "")
        except json.JSONDecodeError:
            issues.append(RowIssue(index, "answer_json", "答案 JSON 无法解析。"))
            answer = None
        if question_type in CHOICE_TYPES and options:
            if type(answer) is not int or not 0 <= answer < len(options):
                issues.append(RowIssue(index, "answer_json", "正确答案不在选项中。"))
    elif not (row.get("answer_json") or "").strip():
        issues.append(RowIssue(index, "answer_json", "答案不能为空。"))


def _check_mapping(index, row, issues):
    mapping_status = (row.get("hsk_mapping_status") or "").strip()
    if mapping_status and mapping_status not in {"ai_estimated", "unmapped", "calibrated"}:
        issues.append(RowIssue(index, "hsk_mapping_status", "HSK 映射状态无效。"))
    for bound in ("hsk_min_candidate", "hsk_max_candidate"):
        raw_level = (row.get(bound) or "").strip()
        if raw_level and raw_level not in {str(level) for level in range(1, 7)}:
            issues.append(RowIssue(index, bound, "HSK 候选等级须为 1–6。"))


def _check_assets(index, row, zip_names, question_type, issues):
    if question_type == "listening_choice":
        audio = (row.get("audio_path") or "").strip()
        if not audio:
            issues.append(RowIssue(index, "audio_path", "听力题缺少音频素材。"))
        elif audio not in zip_names:
            issues.append(RowIssue(index, "audio_path", "音频文件不在素材包中。"))
    if question_type == "picture_choice":
        _check_images(index, row, zip_names, issues)


def _check_images(index, row, zip_names, issues):
    try:
        images = json.loads(row.get("image_paths_json") or "[]")
    except json.JSONDecodeError:
        images = []
        issues.append(RowIssue(index, "image_paths_json", "图片路径须为 JSON 数组。"))
    if not isinstance(images, list):
        issues.append(RowIssue(index, "image_paths_json", "图片路径须为 JSON 数组。"))
        return
    if not images:
        issues.append(RowIssue(index, "image_paths_json", "图片题缺少图片素材。"))
    for path in images:
        if not isinstance(path, str) or not path.strip():
            issues.append(RowIssue(index, "image_paths_json", "图片路径须为非空字符串。"))
        elif path not in zip_names:
            issues.append(RowIssue(index, "image_paths_json", "图片文件不在素材包中。"))
