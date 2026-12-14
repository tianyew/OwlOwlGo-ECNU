"""Real replica-set migration, history parity, concurrent writes and rollback."""

import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.db.data_migration import import_learning, verify_learning
from app.db.repositories.learning import JsonLearningRepository, ProgressConflict
from app.db.repositories.mongo_learning import MongoLearningRepository
from app.db.schema import check_schema, initialize_schema
from app.domain.content.catalog import get_quiz
from app.main import create_app
from tests.helpers import choose_topic, login, submit_quiz
from tests.integration.test_learning_flow import (
    test_entire_curriculum_uses_server_grading_and_produces_a_real_matrix as full_curriculum,
)


def test_full_curriculum_restart_and_user_isolation(mongo_database):
    db, settings = mongo_database
    with TestClient(create_app(settings=settings)) as client:
        login(client)
        full_curriculum((client, client.app, None, settings))
        saved = client.get("/api/v1/learning/progress").json()
        assert db.learning_submissions.count_documents({}) == 25
        assert not settings.owl_learning_file.exists()
    with TestClient(create_app(settings=settings)) as restarted:
        login(restarted)
        assert restarted.get("/api/v1/learning/progress").json() == saved
        assert (
            restarted.post(
                "/api/v1/auth/register",
                json={
                    "username": "another",
                    "password": "test-password-42",
                    "display_name": "另一位",
                },
            ).status_code
            == 201
        )
        assert restarted.get("/api/v1/learning/progress").json()["results"] == {}


def test_import_preview_repeatability_conflict_and_history(mongo_database, tmp_path):
    db, _ = mongo_database
    path = tmp_path / "legacy-learning.json"
    legacy = JsonLearningRepository(path)
    user_id = str(uuid4())
    quiz = get_quiz("assessment")
    legacy.submit_quiz(
        user_id,
        "assessment",
        "original-submission",
        1,
        {q["id"]: q["answer"] for q in quiz["questions"]},
        0,
    )
    before = path.read_bytes()
    assert import_learning(db, path, dry_run=True)["added"] == 1
    assert db.learning_progress.count_documents({}) == 0
    assert db.learning_submissions.count_documents({}) == 0
    assert import_learning(db, path)["added"] == 1
    assert import_learning(db, path)["unchanged"] == 1
    assert verify_learning(db, path)["verified_users"] == 1
    assert MongoLearningRepository(db).get(user_id) == legacy.get(user_id)
    assert path.read_bytes() == before
    payload = json.loads(before)
    payload["progress"][user_id]["revision"] += 1
    path.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="conflict"):
        import_learning(db, path)
    assert MongoLearningRepository(db).get(user_id)["revision"] == 1


def test_concurrent_revision_and_idempotent_replay(mongo_database):
    db, _ = mongo_database
    repo = MongoLearningRepository(db)
    user_id = str(uuid4())
    quiz = get_quiz("assessment")
    answers = {q["id"]: q["answer"] for q in quiz["questions"]}
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(
            pool.map(
                lambda _: repo.submit_quiz(
                    user_id,
                    "assessment",
                    "same-id",
                    1,
                    answers,
                    0,
                ),
                range(4),
            )
        )
    assert all(result == results[0] for result in results)
    assert db.learning_submissions.count_documents({"user_id": user_id}) == 1
    state = repo.get(user_id)["state"]

    def save(_):
        try:
            repo.save(user_id, deepcopy(state), 1)
            return "saved"
        except ProgressConflict:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(save, range(2))) == ["conflict", "saved"]


def test_pretest_draft_submission_reset_and_history(mongo_database):
    from tests.integration.test_pretest import correct_answers

    db, _ = mongo_database
    repo = MongoLearningRepository(db)
    user = str(uuid4())
    attempt = repo.start_pretest(user)
    saved = repo.save_pretest(user, attempt["id"], 0, 0, correct_answers(attempt))
    assert MongoLearningRepository(db).start_pretest(user) == saved
    response = repo.submit_pretest(user, attempt["id"], saved["revision"])
    assert repo.submit_pretest(user, attempt["id"], saved["revision"]) == response
    report = repo.get_pretest_report(user, attempt["id"])
    repo.reset_assessment(user, response["progress"]["revision"])
    assert repo.get_pretest_report(user, attempt["id"]) == report
    assert repo.pretest_history(user)[0]["id"] == attempt["id"]
    assert db.learning_pretests.count_documents({"user_id": user}) == 1


def test_frozen_quiz_and_grades_rollback_together(mongo_database):
    db, settings = mongo_database
    with TestClient(create_app(settings=settings)) as client:
        login(client)
        submit_quiz(client)
        choose_topic(client)
        user = client.get("/api/v1/auth/me").json()["id"]
        repo = client.app.state.learning
        record = repo.get(user)
        quiz = get_quiz("unit-travel-0")
        attempt_id = str(uuid4())
        snapshot = {**quiz, "attempt_id": attempt_id, "content_version": 1, "status": "active"}
        db.content_quiz_attempts.insert_one(
            {
                "_id": attempt_id,
                "user_id": user,
                "quiz_id": quiz["id"],
                "questions": quiz["questions"],
                "status": "active",
            }
        )
        answers = {q["id"]: q["answer"] for q in quiz["questions"]}
        original = repo._persist

        def fail_after_write(*args):
            original(*args)
            raise RuntimeError("injected failure")

        with patch.object(repo, "_persist", side_effect=fail_after_write):
            with pytest.raises(RuntimeError, match="injected"):
                repo.submit_quiz(
                    user, quiz["id"], "unit-id", 1, answers, record["revision"], snapshot
                )
        assert repo.get(user) == record
        assert db.content_quiz_attempts.find_one({"_id": attempt_id})["status"] == "active"
        repo.submit_quiz(user, quiz["id"], "unit-id", 1, answers, record["revision"], snapshot)
        assert db.content_quiz_attempts.find_one({"_id": attempt_id})["status"] == "submitted"
        assert repo.get(user)["state"]["completed"]["travel"] == [0]


def test_unified_schema_repeated_init_and_missing_index(mongo_database):
    db, _ = mongo_database
    initialize_schema(db)
    check_schema(db)
    assert {row["_id"] for row in db.schema_migrations.find()} >= {
        "accounts",
        "learning",
        "content",
        "companion",
        "rag",
    }
    db.learning_submissions.drop_index("user_id_1_record_id_1")
    with pytest.raises(RuntimeError, match="index mismatch"):
        check_schema(db)
    initialize_schema(db)
    check_schema(db)


@pytest.mark.parametrize(
    ("module_name", "test_name"),
    [
        ("test_planning", "test_preferences_boundaries_and_conflict"),
        ("test_planning", "test_plan_proposal_accept_and_replay"),
        ("test_planning", "test_stale_candidate_is_rejected"),
        ("test_planning", "test_reading_pretest_unlocks_planning"),
        ("test_question_bank", "test_import_review_publish_and_sample_file"),
        ("test_question_bank", "test_bank_assembly_counts_and_no_catalog_fallback"),
        ("test_question_bank", "test_attempt_draft_refresh_and_disable_pauses"),
        ("test_question_bank", "test_ai_generation_is_draft_until_review"),
    ],
)
def test_content_contract_on_real_mongo(
    mongo_database, tmp_path, monkeypatch, module_name, test_name
):
    import importlib

    _, base = mongo_database
    module = importlib.import_module("tests.integration." + module_name)
    apps = []

    def real_app(data_path=None, settings=None):
        config = base.model_copy(update={"content_usernames": settings.content_usernames})
        app = create_app(settings=config)
        apps.append(app)
        return app

    monkeypatch.setattr(module, "create_app", real_app)
    try:
        getattr(module, test_name)(tmp_path)
    finally:
        for app in apps:
            app.state.mongo_client.close()


def test_import_after_authorized_identity_merge_does_not_recreate_orphan(mongo_database, tmp_path):
    db, _ = mongo_database
    old_user, current_user = str(uuid4()), str(uuid4())
    path = tmp_path / "historical-learning.json"
    legacy = JsonLearningRepository(path)
    quiz = get_quiz("assessment")
    legacy.submit_quiz(
        old_user,
        "assessment",
        "retained-id",
        1,
        {q["id"]: q["answer"] for q in quiz["questions"]},
        0,
    )
    expected = legacy.get(old_user)
    repo = MongoLearningRepository(db)
    repo._update(current_user, lambda record: record.update(deepcopy(expected)))
    db.migration_receipts.insert_one(
        {
            "_id": "account-merge:" + old_user,
            "source_user_id": old_user,
            "target_user_id": current_user,
        }
    )
    assert import_learning(db, path)["unchanged"] == 1
    assert verify_learning(db, path)["verified_users"] == 1
    assert db.learning_progress.count_documents({}) == 1
    assert db.learning_submissions.count_documents({"user_id": current_user}) == 1
    assert not db.learning_progress.find_one({"_id": old_user})
    assert not db.learning_submissions.find_one({"user_id": old_user})
    assert repo.get(current_user) == expected
