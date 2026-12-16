"""Single versioned source for lessons, assessments and objective scoring."""

import json
from copy import deepcopy
from pathlib import Path

from app.core.config import Settings
from app.domain.content.posttest_bank import form_id, load_forms

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "curriculum.json").read_text(encoding="utf-8"))
ASSESSMENT = json.loads((ROOT.parent / "learner/assessment_items.json").read_text("utf-8"))
CONTENT_VERSION = CATALOG["content_version"]
SCORING_VERSION = "objective-v2"
DEMO_POSTTEST_PASS_SCORE = 60
TOPIC_IDS = tuple(topic["id"] for topic in CATALOG["topics"])
QUIZZES = {
    "assessment": {
        "id": "assessment",
        "kind": "assessment",
        "title": "拼音与声调前测",
        "topic": None,
        "unit_index": None,
        "questions": [
            {
                **q,
                "source_question_id": q["id"],
                "dimension": "phonetics",
                "bloom": "apply" if i >= 5 else "remember" if i in (2, 3, 4) else "understand",
            }
            for i, q in enumerate(ASSESSMENT)
        ],
    }
}
for topic in CATALOG["topics"]:
    for index, unit in enumerate(topic["units"]):
        quiz_id = f"unit-{topic['id']}-{index}"
        QUIZZES[quiz_id] = {
            "id": quiz_id,
            "kind": "unit",
            "title": unit["title"] + " · 单元小测",
            "topic": topic["id"],
            "unit_index": index,
            "questions": unit["quiz"],
        }
    quiz_id = f"post-{topic['id']}"
    QUIZZES[quiz_id] = {
        "id": quiz_id,
        "kind": "posttest",
        "title": topic["title"] + " · 方向后测",
        "topic": topic["id"],
        "unit_index": None,
        "questions": topic["posttest"],
    }


POSTTEST_IDS = {topic: f"post-{topic}" for topic in TOPIC_IDS}
if bank_path := Settings().owl_local_posttest_bank:
    for topic, questions in load_forms(Path(bank_path), TOPIC_IDS).items():
        if len(questions) < 10:
            questions = []
        quiz_id = form_id(topic, questions)
        QUIZZES[quiz_id] = {**QUIZZES[POSTTEST_IDS[topic]], "id": quiz_id, "questions": questions}
        POSTTEST_IDS[topic] = quiz_id


def get_quiz(quiz_id: str) -> dict:
    if quiz_id not in QUIZZES:
        raise KeyError("测验不存在。")
    return QUIZZES[quiz_id]


def public_catalog() -> dict:
    topics = deepcopy(CATALOG["topics"])
    for topic in topics:
        topic.pop("posttest")
        topic["posttest_id"] = POSTTEST_IDS[topic["id"]]
        topic["schedule"] = (
            "建议分 5 次学习，每次 20–25 分钟：认读词句 → 情境对话 → 迁移练习 → 单元小测。"
            "次日复习错题，完成方向学习后进行后测。"
        )
        for index, unit in enumerate(topic["units"]):
            unit.pop("quiz")
            unit["quiz_id"] = f"unit-{topic['id']}-{index}"
    return {"content_version": CONTENT_VERSION, "topics": topics}


HIDDEN_QUESTION_KEYS = {"answer", "explanation", "source_question_id", "dimension", "bloom"}


def public_questions(quiz_id: str) -> list[dict]:
    return public_from_items(get_quiz(quiz_id)["questions"])


def public_from_items(questions: list[dict]) -> list[dict]:
    return [
        {
            key: deepcopy(value)
            for key, value in q.items()
            if key not in HIDDEN_QUESTION_KEYS
        }
        for q in questions
    ]


def validate_quiz_answers(questions: list[dict], answers: dict[str, int], *, complete: bool = True):
    by_id = {q["id"]: q for q in questions}
    if not set(answers) <= by_id.keys() or (complete and set(answers) != by_id.keys()):
        raise ValueError("请按当前测验的题目完整作答。")
    for question_id, index in answers.items():
        if type(index) is not int or not 0 <= index < len(by_id[question_id]["options"]):
            raise ValueError("答案选项无效，请重新作答。")


def validate_answers(quiz_id: str, answers: dict[str, int], *, complete: bool = True):
    validate_quiz_answers(get_quiz(quiz_id)["questions"], answers, complete=complete)


def grade_quiz(quiz: dict, answers: dict[str, int]) -> dict:
    validate_quiz_answers(quiz["questions"], answers)
    if not quiz["questions"]:
        raise ValueError("当前测验没有可用题目。")
    items = [
        {
            **{key: deepcopy(value) for key, value in q.items() if key not in {"id", "answer"}},
            "question_id": q["id"],
            "selected_index": answers[q["id"]],
            "correct_index": q["answer"],
            "is_correct": answers[q["id"]] == q["answer"],
        }
        for q in quiz["questions"]
    ]
    correct = sum(item["is_correct"] for item in items)
    score = (correct * 200 + len(items)) // (2 * len(items))
    return {
        "quiz_id": quiz["id"],
        "kind": quiz["kind"],
        "topic": quiz["topic"],
        "unit_index": quiz["unit_index"],
        "content_version": quiz.get("content_version", CONTENT_VERSION),
        "scoring_version": SCORING_VERSION,
        "score": score,
        "correct": correct,
        "total": len(items),
        "passed": True
        if quiz["kind"] == "assessment"
        else correct == len(items)
        if quiz["kind"] == "unit"
        else score >= DEMO_POSTTEST_PASS_SCORE,
        "items": items,
    }


def grade(quiz_id: str, answers: dict[str, int]) -> dict:
    return grade_quiz(get_quiz(quiz_id), answers)
