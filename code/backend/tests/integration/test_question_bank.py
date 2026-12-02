from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.domain.content.import_validation import validate_csv
from app.main import create_app
from tests.helpers import choose_topic, login, submit_quiz
from tests.integration.test_content_import import csv_bytes, valid_row

SAMPLE = (
    Path(__file__).resolve().parents[2]
    / "app/domain/content/samples/hsk-3.0-draft-sample.csv"
)


def app_client(tmp_path, usernames="admin,reviewer"):
    settings = Settings(_env_file=None, deepseek_api_key="", content_usernames=usernames)
    application = create_app(tmp_path / "accounts.json", settings=settings)
    client = TestClient(application)
    login(client)
    return client, application


def reviewer_client(application):
    other = TestClient(application)
    result = other.post(
        "/api/v1/auth/register",
        json={"username": "reviewer", "display_name": "审核", "password": "test-password-42"},
    )
    assert result.status_code == 201, result.text
    return other


def learner_client(application):
    other = TestClient(application)
    result = other.post(
        "/api/v1/auth/register",
        json={"username": "learner", "display_name": "学生", "password": "test-password-42"},
    )
    assert result.status_code == 201, result.text
    return other


def import_rows(client, rows):
    uploaded = client.post(
        "/api/v1/content/imports",
        data={"request_id": str(uuid4())},
        files={"questions": ("bank.csv", csv_bytes(rows), "text/csv")},
    )
    assert uploaded.status_code == 202, uploaded.text
    confirmed = client.post(f"/api/v1/content/imports/{uploaded.json()['id']}/confirm")
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["published"] is False
    return uploaded.json()["id"]


def pending_questions(client):
    listed = client.get("/api/v1/content/questions", params={"review_status": "pending"})
    return listed.json()["items"]


def approve_and_publish(author, reviewer, items):
    for item in items:
        denied = author.post(
            f"/api/v1/content/questions/{item['id']}/review",
            json={"action": "approve", "expected_version": item["version"]},
        )
        assert denied.status_code == 403
        approved = reviewer.post(
            f"/api/v1/content/questions/{item['id']}/review",
            json={"action": "approve", "expected_version": item["version"]},
        )
        assert approved.status_code == 200, approved.text
        published = author.post(
            f"/api/v1/content/questions/{item['id']}/publish",
            json={"expected_version": item["version"]},
        )
        assert published.status_code == 200, published.text
        assert published.json()["published"] is True


def test_learner_cannot_read_answers_or_manage(tmp_path):
    client, application = app_client(tmp_path)
    learner = learner_client(application)
    assert learner.get("/api/v1/content/question-template").status_code == 403
    assert learner.get("/api/v1/content/questions").status_code == 403
    assert learner.post(
        "/api/v1/content/questions/missing/publish",
        json={"expected_version": 1},
    ).status_code == 403


def test_import_review_publish_and_sample_file(tmp_path):
    client, application = app_client(tmp_path)
    reviewer = reviewer_client(application)
    report = validate_csv(SAMPLE.read_bytes())
    assert report.error_count == 0
    assert report.importable == 4
    batch_id = import_rows(
        client,
        [
            valid_row(external_id="t1", prompt="车站在哪儿？"),
            valid_row(external_id="t2", prompt="地铁站在哪一边？", answer_json="0"),
            valid_row(external_id="t3", prompt="问路后说什么？"),
        ],
    )
    listed = client.get("/api/v1/content/imports").json()["items"]
    assert listed[0]["id"] == batch_id
    assert listed[0]["pending_review"] == 3
    items = pending_questions(client)
    assert len(items) == 3
    assert all(not item["published"] for item in items)
    approve_and_publish(client, reviewer, items)
    coverage = client.get("/api/v1/content/coverage").json()
    assert coverage["published_count"] == 3
    assert "不能当作题库内容完成签收" in coverage["note"]


def test_returned_edit_then_non_author_publish(tmp_path):
    client, application = app_client(tmp_path)
    reviewer = reviewer_client(application)
    import_rows(client, [valid_row(external_id="edit-1", prompt="原题干")])
    item = pending_questions(client)[0]
    returned = reviewer.post(
        f"/api/v1/content/questions/{item['id']}/review",
        json={"action": "return", "comment": "补充依据", "expected_version": item["version"]},
    )
    assert returned.status_code == 200
    patched = client.patch(
        f"/api/v1/content/questions/{item['id']}",
        json={
            "expected_version": item["version"],
            "question": {"prompt": "修订后的题干", "explanation": "方位问句。"},
        },
    )
    assert patched.status_code == 200
    assert patched.json()["review_status"] == "pending"
    assert patched.json()["prompt"] == "修订后的题干"
    approve_and_publish(client, reviewer, [patched.json()])


def test_bank_assembly_counts_and_no_catalog_fallback(tmp_path):
    client, application = app_client(tmp_path)
    reviewer = reviewer_client(application)
    import_rows(
        client,
        [
            valid_row(external_id="a", prompt="题A 车站在哪儿？"),
            valid_row(external_id="b", prompt="题B 在哪一边？"),
            valid_row(external_id="c", prompt="题C 谢谢"),
        ],
    )
    first, *rest = pending_questions(client)
    approve_and_publish(client, reviewer, [first])
    short = client.get("/api/v1/learning/quizzes/unit-travel-0")
    assert short.status_code == 422
    assert short.json()["code"] == "bank_insufficient"
    approve_and_publish(client, reviewer, rest)
    two = client.post(
        "/api/v1/learning/quiz-attempts",
        json={"request_id": str(uuid4()), "quiz_id": "unit-travel-0", "count": 2},
    )
    three = reviewer.post(
        "/api/v1/learning/quiz-attempts",
        json={"request_id": str(uuid4()), "quiz_id": "unit-travel-0", "count": 3},
    )
    assert two.status_code == 200, two.text
    assert three.status_code == 200, three.text
    assert two.json()["total"] == 2
    assert three.json()["total"] == 3
    assert all("answer" not in question for question in three.json()["questions"])
    replay = client.get(f"/api/v1/learning/quiz-attempts/{two.json()['id']}")
    replay_ids = [q["id"] for q in replay.json()["questions"]]
    assert replay_ids == [q["id"] for q in two.json()["questions"]]


def test_attempt_draft_refresh_and_disable_pauses(tmp_path):
    client, application = app_client(tmp_path)
    reviewer = reviewer_client(application)
    import_rows(
        client,
        [
            valid_row(external_id="d1", prompt="停用前A"),
            valid_row(external_id="d2", prompt="停用前B"),
        ],
    )
    approve_and_publish(client, reviewer, pending_questions(client))
    started = client.post(
        "/api/v1/content/quiz-attempts",
        json={"request_id": str(uuid4()), "quiz_id": "unit-travel-0", "count": 2},
    )
    assert started.status_code == 200, started.text
    attempt_id = started.json()["id"]
    question_id = started.json()["questions"][0]["id"]
    saved = client.put(
        f"/api/v1/content/quiz-attempts/{attempt_id}/draft",
        json={"current": 1, "answers": [{"question_id": question_id, "selected_index": 0}]},
    )
    assert saved.status_code == 200
    again = client.get(f"/api/v1/content/quiz-attempts/{attempt_id}")
    assert again.json()["questions"][0]["id"] == question_id
    assert again.json()["draft"]["current"] == 1
    disabled = client.post(
        f"/api/v1/content/questions/{question_id}/disable",
        json={"reason": "内容需修订"},
    )
    assert disabled.status_code == 200
    paused = client.get(f"/api/v1/content/quiz-attempts/{attempt_id}")
    assert paused.json()["status"] == "paused"
    submit_quiz(client)
    choose_topic(client)
    blocked = client.post(
        "/api/v1/learning/units/travel/0/submissions",
        json={
            "submission_id": str(uuid4()),
            "content_version": 1,
            "revision": client.get("/api/v1/learning/progress").json()["revision"],
            "answers": [
                {"question_id": item["id"], "selected_index": 0}
                for item in started.json()["questions"]
            ],
        },
    )
    assert blocked.status_code == 422
    assert blocked.json()["code"] == "attempt_paused"
    fresh = client.post(
        "/api/v1/learning/quiz-attempts",
        json={"request_id": str(uuid4()), "quiz_id": "unit-travel-0", "count": 2},
    )
    assert fresh.status_code == 422
    assert fresh.json()["code"] == "bank_insufficient"


def test_ai_generation_is_draft_until_review(tmp_path):
    client, application = app_client(tmp_path)
    reviewer = reviewer_client(application)
    created = client.post(
        "/api/v1/content/question-generations",
        json={
            "request_id": str(uuid4()),
            "standard_id": "hsk-3.0-draft",
            "level": "1",
            "skill": "reading",
            "question_type": "single_choice",
            "knowledge_points": ["问路"],
            "syllabus_references": ["HSK 3.0 一等 / 问路"],
            "count": 2,
            "topic_ids": ["travel"],
            "unit_ids": ["travel-0"],
        },
    )
    assert created.status_code == 202, created.text
    payload = created.json()
    assert payload["status"] == "completed"
    assert payload["generated_count"] == 2
    candidate = payload["candidates"][0]
    assert candidate["review_status"] == "draft"
    assert candidate["question"]["published"] is False
    sent = client.post(
        f"/api/v1/content/question-candidates/{candidate['candidate_id']}/submit-review",
        json={"request_id": str(uuid4()), "expected_version": candidate["version"]},
    )
    assert sent.status_code == 200
    assert sent.json()["review_status"] == "pending"
    coverage = client.get("/api/v1/content/coverage").json()
    assert coverage["published_count"] == 0
    approve_and_publish(client, reviewer, [sent.json()])
    assert client.get("/api/v1/content/coverage").json()["published_count"] == 1


def test_disabled_unit_is_excluded_from_new_plans(tmp_path):
    client, application = app_client(tmp_path)
    changed = client.patch("/api/v1/content/units/travel-4", json={"review_status": "disabled"})
    assert changed.status_code == 200
    submit_quiz(client)
    prefs = client.put(
        "/api/v1/learning/preferences",
        json={
            "version": 0,
            "goal": "学会旅行问路",
            "self_reported_level": "beginner",
            "daily_minutes": 30,
        },
    )
    diagnosis_id = client.get("/api/v1/learning/progress").json()["results"]["assessment"][
        "submission_id"
    ]
    proposal = client.post(
        "/api/v1/learning/plans/proposals",
        json={
            "request_id": str(uuid4()),
            "topic_id": "travel",
            "diagnosis_id": diagnosis_id,
            "preferences_version": prefs.json()["version"],
            "base_plan_version": 0,
        },
    )
    assert proposal.status_code == 200, proposal.text
    unit_ids = [item["unit_id"] for item in proposal.json()["units"]]
    assert "travel-4" not in unit_ids
    assert "travel-0" in unit_ids
