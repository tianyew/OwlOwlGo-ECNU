"""Question-bank mapping, public views and assembly. No RAG or memory."""

import json
from copy import deepcopy

from app.domain.content.import_validation import CHOICE_TYPES, REGISTERED

MACHINE_TYPES = CHOICE_TYPES | {"judgment"}
SECRET_FIELDS = {
    "answer",
    "explanation",
    "transcript",
    "source_question_id",
    "dimension",
    "bloom",
    "author_id",
}
MAX_GENERATION_COUNT = 8


def split_ids(value: str | list | None) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part.strip() for part in (value or "").replace(";", ",").split(",") if part.strip()]


def parse_json_field(value, default):
    if value in (None, ""):
        return default
    if not isinstance(value, str):
        return value
    return json.loads(value)


def question_from_row(
    row: dict,
    *,
    author_id: str,
    source_kind: str,
    batch_id: str | None = None,
    generation_id: str | None = None,
) -> dict:
    options = parse_json_field(row.get("options_json") or row.get("options"), [])
    raw_answer = row.get("answer_json") if "answer_json" in row else row.get("answer")
    answer = parse_json_field(raw_answer, None)
    return {
        "external_id": str(row.get("external_id") or "").strip(),
        "version": int(row.get("version") or 1),
        "standard_id": str(row.get("standard_id") or "").strip(),
        "level": str(row.get("level") or "").strip(),
        "skill": str(row.get("skill") or "").strip(),
        "question_type": str(row.get("question_type") or "").strip(),
        "syllabus_reference": str(row.get("syllabus_reference") or "").strip(),
        "knowledge_points": str(row.get("knowledge_points") or "").strip(),
        "prompt": str(row.get("prompt") or "").strip(),
        "options": options if isinstance(options, list) else [],
        "answer": answer,
        "explanation": str(row.get("explanation") or "").strip(),
        "material_id": str(row.get("material_id") or "").strip(),
        "audio_path": str(row.get("audio_path") or "").strip(),
        "image_paths": parse_json_field(row.get("image_paths_json") or row.get("image_paths"), []),
        "transcript": str(row.get("transcript") or "").strip(),
        "source": str(row.get("source") or source_kind).strip(),
        "usage_basis": str(row.get("usage_basis") or "").strip(),
        "csv_author": str(row.get("author") or "").strip(),
        "topic_ids": split_ids(row.get("topic_ids")),
        "unit_ids": split_ids(row.get("unit_ids")),
        "allowed_uses": split_ids(row.get("allowed_uses")),
        "hsk_min_candidate": str(row.get("hsk_min_candidate") or "").strip(),
        "hsk_max_candidate": str(row.get("hsk_max_candidate") or "").strip(),
        "hsk_mapping_status": str(row.get("hsk_mapping_status") or "").strip(),
        "bloom_level": str(row.get("bloom_level") or "").strip(),
        "language_dimension": str(row.get("language_dimension") or "").strip(),
        "author_id": author_id,
        "source_kind": source_kind,
        "batch_id": batch_id,
        "generation_id": generation_id,
        "schema_version": 1,
    }


def quiz_item(doc: dict) -> dict:
    return {
        "id": doc["id"],
        "prompt": doc["prompt"],
        "options": list(doc.get("options") or []),
        "category": doc.get("skill") or doc.get("category") or "reading",
        "answer": doc.get("answer"),
        "explanation": doc.get("explanation") or "",
        "source_question_id": doc["id"],
        "knowledge_point": doc.get("knowledge_points", ""),
        "dimension": doc.get("language_dimension") or doc.get("skill") or "other",
        "bloom": doc.get("bloom_level") or "other",
        "version": doc.get("version", 1),
        "question_type": doc.get("question_type"),
    }


def public_item(question: dict) -> dict:
    return {
        key: deepcopy(value)
        for key, value in question.items()
        if key not in SECRET_FIELDS
    }


def public_quiz_questions(items: list[dict]) -> list[dict]:
    return [
        {
            "id": item["id"],
            "prompt": item["prompt"],
            "options": list(item.get("options") or []),
            "category": item.get("category") or "reading",
        }
        for item in items
    ]


def staff_view(doc: dict) -> dict:
    payload = deepcopy(doc)
    payload.pop("_id", None)
    return payload


def matches_blueprint(doc: dict, blueprint: dict) -> bool:
    if not doc.get("published") or doc.get("review_status") != "approved":
        return False
    if doc.get("question_type") not in MACHINE_TYPES:
        return False
    uses = set(doc.get("allowed_uses") or [])
    allowed = set(blueprint.get("allowed_uses") or [])
    if allowed and uses and not uses.intersection(allowed):
        return False
    topic = blueprint.get("topic")
    if topic and topic not in (doc.get("topic_ids") or []):
        return False
    unit_id = blueprint.get("unit_id")
    if unit_id and unit_id not in (doc.get("unit_ids") or []):
        return False
    types = set(blueprint.get("question_types") or MACHINE_TYPES)
    if doc.get("question_type") not in types:
        return False
    if not isinstance(doc.get("answer"), int):
        return False
    if len(doc.get("options") or []) < 2:
        return False
    return True


def publishable(doc: dict) -> bool:
    if not (doc.get("prompt") and doc.get("explanation") and doc.get("syllabus_reference")):
        return False
    if doc.get("question_type") in MACHINE_TYPES:
        options = doc.get("options") or []
        answer = doc.get("answer")
        if len(options) < 2 or type(answer) is not int or not 0 <= answer < len(options):
            return False
    if doc.get("question_type") == "listening_choice" and not doc.get("audio_path"):
        return False
    if doc.get("question_type") == "picture_choice" and not doc.get("image_paths"):
        return False
    return True


def registered_gap_keys() -> list[tuple[str, str, str]]:
    keys = []
    for standard_id, spec in REGISTERED.items():
        for level in sorted(spec["levels"]):
            for skill in sorted(spec["skills"]):
                keys.append((standard_id, level, skill))
    return keys
