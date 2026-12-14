"""Behavioral safety net for the five complexity refactors."""

import csv
import io
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.domain.content.import_validation import TEMPLATE_FIELDS, template_csv, validate_csv
from app.main import create_app
from app.schemas.learning import LearningState


def import_report(changes):
    row = next(csv.DictReader(io.StringIO(template_csv())))
    row.update(changes)
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=TEMPLATE_FIELDS)
    writer.writeheader()
    writer.writerow(row)
    return validate_csv(output.getvalue().encode())


@pytest.mark.parametrize(
    ("changes", "fields"),
    [
        ({}, []),
        ({"standard_id": "unknown", "version": "0"}, ["version", "standard_id"]),
        ({"options_json": "null"}, ["options_json"]),
        ({"answer_json": "true"}, ["answer_json"]),
        ({"question_type": "listening_choice"}, ["audio_path"]),
        ({"question_type": "picture_choice", "image_paths_json": "["},
         ["image_paths_json", "image_paths_json"]),
    ],
)
def test_import_issue_order_and_invalid_boundaries(changes, fields):
    report = import_report(changes)
    assert [issue.field for issue in report.issues] == fields
    assert report.importable == (0 if fields else 1)


@pytest.mark.parametrize(
    ("state", "message"),
    [
        ({"onboarding_complete": True}, "Choose a plan first"),
        ({"stage": "plan"}, "Select a topic first"),
        ({"completed": {"travel": [0, 0]}}, "Invalid completed units"),
        ({"checks": {"travel:5": {}}}, "Invalid unit practice"),
        ({"checks": {"travel:0": {"answers": [0]}}}, "Invalid unit practice"),
        ({"posttests": {"travel": {"answers": [0]}}}, "Invalid post-test"),
        ({"drafts": {"missing-quiz": {}}}, "Invalid quiz"),
    ],
)
def test_learning_state_rejects_invalid_boundaries(state, message):
    with pytest.raises(ValidationError, match=message):
        LearningState.model_validate(state)


def test_learning_state_keeps_complete_practice_and_partial_draft():
    value = {
        "topic": "travel", "stage": "plan", "onboarding_complete": True,
        "completed": {"travel": [0, 1]},
        "checks": {"travel:0": {"answers": [0, 1], "submitted": True}},
        "posttests": {"travel": {"answers": [0] * 10, "submitted": True}},
        "drafts": {"unit-travel-0": {"answers": [], "current": 0}},
    }
    state = LearningState.model_validate(value)
    assert state.checks["travel:0"].submitted
    assert state.drafts["unit-travel-0"].answers == []


def test_rag_requires_url_before_constructing_resources(tmp_path):
    settings = Settings(
        _env_file=None, rag_enabled=True, rag_backend="postgres", database_url="", mongodb_uri="",
        owl_log_file=tmp_path / "app.log",
    )
    with patch("app.main.database_engine") as engine:
        with pytest.raises(ValueError, match="RAG_ENABLED"):
            create_app(settings=settings)
        engine.assert_not_called()


def test_lifespan_disposes_rag_engine_and_retains_http_contract(tmp_path):
    settings = Settings(
        _env_file=None, rag_enabled=True, rag_backend="postgres", database_url="postgresql://unused",
        mongodb_uri="", owl_account_backend="json", owl_seed_demo_account=False,
        owl_account_file=tmp_path / "accounts.json", owl_log_file=tmp_path / "app.log",
    )
    with patch("app.main.database_engine") as engine:
        with TestClient(create_app(settings=settings)) as client:
            assert client.app.state.retrieval is not None
            response = client.get("/api/v1/auth/me")
            assert response.status_code == 401
            assert response.headers["Cache-Control"] == "no-store"
            engine.return_value.dispose.assert_not_called()
        engine.return_value.dispose.assert_called_once()
