import io
import json
import zipfile
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.content.import_validation import TEMPLATE_FIELDS, template_csv
from app.main import create_app
from tests.helpers import login


def valid_row(**overrides):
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
        "options_json": json.dumps(["左边", "多少钱", "我叫车站"], ensure_ascii=False),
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
    return row


def csv_bytes(rows, fields=TEMPLATE_FIELDS):
    lines = [",".join(fields)]
    for row in rows:
        values = []
        for field in fields:
            value = str(row.get(field, ""))
            if "," in value or '"' in value:
                value = '"' + value.replace('"', '""') + '"'
            values.append(value)
        lines.append(",".join(values))
    return ("\n".join(lines) + "\n").encode("utf-8")


def test_ordinary_user_cannot_import(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="", content_usernames="admin")
    app = create_app(tmp_path / "accounts.json", settings=settings)
    other = TestClient(app)
    other.post(
        "/api/v1/auth/register",
        json={"username": "learner", "display_name": "Learner", "password": "test-password"},
    )
    denied = other.get("/api/v1/content/question-template")
    assert denied.status_code == 403


@pytest.mark.parametrize("images", ["1", "null", "{}", '"image.png"', "[[]]", "[1]"])
def test_invalid_image_shape_returns_row_error_not_server_error(tmp_path, images):
    app = create_app(tmp_path / "accounts.json", settings=Settings(_env_file=None))
    client = TestClient(app, raise_server_exceptions=False)
    login(client)
    response = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={"questions": ("images.csv", csv_bytes([valid_row(
            question_type="picture_choice", image_paths_json=images,
        )]), "text/csv")},
    )
    assert response.status_code == 202, response.text
    assert response.json()["can_confirm"] is False
    errors = client.get(f"/api/v1/content/imports/{response.json()['id']}/errors").json()["issues"]
    assert any(error["field"] == "image_paths_json" for error in errors)


def test_valid_picture_paths_can_be_confirmed(tmp_path):
    app = create_app(tmp_path / "accounts.json", settings=Settings(_env_file=None))
    client = TestClient(app)
    login(client)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("images/q1.png", b"test-image")
    response = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={
            "questions": ("images.csv", csv_bytes([valid_row(
                question_type="picture_choice", image_paths_json='["images/q1.png"]',
            )]), "text/csv"),
            "materials": ("images.zip", buffer.getvalue(), "application/zip"),
        },
    )
    assert response.status_code == 202
    assert response.json()["can_confirm"] is True
    confirmed = client.post(f"/api/v1/content/imports/{response.json()['id']}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["imported_count"] == 1


def test_valid_and_invalid_csv(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    app = create_app(tmp_path / "accounts.json", settings=settings)
    client = TestClient(app)
    login(client)
    template = client.get("/api/v1/content/question-template")
    assert template.status_code == 200
    assert template.text.startswith("external_id")
    request_id = str(uuid4())
    ok = client.post(
        "/api/v1/content/imports",
        data={"request_id": request_id},
        files={"questions": ("ok.csv", csv_bytes([valid_row()]), "text/csv")},
    )
    assert ok.status_code == 202, ok.text
    assert ok.json()["can_confirm"] is True
    replay = client.post(
        "/api/v1/content/imports",
        data={"request_id": request_id},
        files={"questions": ("ok.csv", csv_bytes([valid_row()]), "text/csv")},
    )
    assert replay.json()["id"] == ok.json()["id"]
    confirmed = client.post(f"/api/v1/content/imports/{ok.json()['id']}/confirm")
    assert confirmed.status_code == 200
    assert confirmed.json()["published"] is False
    again = client.post(f"/api/v1/content/imports/{ok.json()['id']}/confirm")
    assert again.json()["imported_count"] == 1

    bad_rows = [
        valid_row(external_id="bad-answer", answer_json="9", explanation=""),
        valid_row(
            external_id="listen",
            skill="listening",
            question_type="listening_choice",
            audio_path="missing.mp3",
        ),
    ]
    bad = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={"questions": ("bad.csv", csv_bytes(bad_rows), "text/csv")},
    )
    assert bad.status_code == 202
    assert bad.json()["can_confirm"] is False
    errors = client.get(f"/api/v1/content/imports/{bad.json()['id']}/errors").json()["issues"]
    assert any("正确答案不在选项中" in item["message"] for item in errors)
    assert any("音频" in item["message"] for item in errors)
    blocked = client.post(f"/api/v1/content/imports/{bad.json()['id']}/confirm")
    assert blocked.status_code == 422
    assert template_csv().splitlines()[0] == ",".join(TEMPLATE_FIELDS)


def test_zip_and_duplicate_file(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    login(client)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("audio/q1.mp3", b"fake")
    row = valid_row(
        external_id="listen-1",
        skill="listening",
        question_type="listening_choice",
        audio_path="audio/q1.mp3",
    )
    first = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={
            "questions": ("ok.csv", csv_bytes([row]), "text/csv"),
            "materials": ("m.zip", buffer.getvalue(), "application/zip"),
        },
    )
    assert first.status_code == 202
    assert first.json()["can_confirm"] is True
    duplicate = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={
            "questions": ("ok.csv", csv_bytes([row]), "text/csv"),
            "materials": ("m.zip", buffer.getvalue(), "application/zip"),
        },
    )
    assert duplicate.json().get("duplicate_of") == first.json()["id"]


def test_hsk_candidate_fields_are_optional(tmp_path):
    settings = Settings(_env_file=None, deepseek_api_key="")
    client = TestClient(create_app(tmp_path / "accounts.json", settings=settings))
    login(client)
    fields = TEMPLATE_FIELDS + [
        "hsk_min_candidate",
        "hsk_max_candidate",
        "hsk_mapping_status",
        "bloom_level",
        "language_dimension",
        "curriculum_band",
    ]
    row = valid_row(
        standard_id="hsk-3.0-candidate",
        level="3",
        hsk_min_candidate="3",
        hsk_max_candidate="4",
        hsk_mapping_status="ai_estimated",
        bloom_level="understand",
        language_dimension="functional_reading",
        curriculum_band="基础",
    )
    response = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={"questions": ("bank.csv", csv_bytes([row], fields), "text/csv")},
    )
    assert response.status_code == 202, response.text
    assert response.json()["can_confirm"] is True
    confirmed = client.post(f"/api/v1/content/imports/{response.json()['id']}/confirm")
    assert confirmed.json()["published"] is False
