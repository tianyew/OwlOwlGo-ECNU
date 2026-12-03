"""TC-007~010: CSV import row validation unit tests."""

import json

import pytest

from app.domain.content.import_validation import TEMPLATE_FIELDS, validate_csv


def _row_csv(**overrides) -> bytes:
    row = {
        "external_id": "q-1",
        "version": "1",
        "standard_id": "hsk-3.0-draft",
        "level": "1",
        "skill": "reading",
        "question_type": "single_choice",
        "syllabus_reference": "方位",
        "knowledge_points": "问路",
        "prompt": "车站在哪儿？",
        "options_json": json.dumps(["左边", "右边"], ensure_ascii=False),
        "answer_json": "0",
        "explanation": "询问地点。",
        "material_id": "",
        "part_id": "",
        "material_order": "",
        "audio_path": "",
        "image_paths_json": "[]",
        "transcript": "",
        "source": "team",
        "usage_basis": "original",
        "author": "admin",
        "topic_ids": "travel",
        "unit_ids": "travel-0",
        "allowed_uses": "unit",
    }
    row.update(overrides)
    lines = [",".join(TEMPLATE_FIELDS)]
    values = []
    for field in TEMPLATE_FIELDS:
        value = str(row.get(field, ""))
        if "," in value or '"' in value:
            value = '"' + value.replace('"', '""') + '"'
        values.append(value)
    lines.append(",".join(values))
    return ("\n".join(lines) + "\n").encode("utf-8")


@pytest.mark.unit
def test_valid_row_importable():
    report = validate_csv(_row_csv())
    assert report.importable == 1
    assert report.error_count == 0


@pytest.mark.unit
def test_unknown_standard_errors():
    report = validate_csv(_row_csv(standard_id="unknown-std"))
    assert report.importable == 0
    assert any(i.field == "standard_id" for i in report.issues)


@pytest.mark.unit
def test_answer_out_of_range():
    report = validate_csv(_row_csv(answer_json="5"))
    assert report.importable == 0
    assert any(i.field == "answer_json" for i in report.issues)


@pytest.mark.unit
def test_bad_header_raises():
    bad = b"external_id,prompt\nx,y\n"
    with pytest.raises(ValueError, match="模板"):
        validate_csv(bad)