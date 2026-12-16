"""Versioned HSK-referenced reading and writing diagnostic."""

import json
import unicodedata
from copy import deepcopy
from pathlib import Path
from random import SystemRandom

from app.domain.learner.hsk_placement import public_diagnosis

BLUEPRINT = json.loads(
    (Path(__file__).resolve().parents[1] / "content/pretest_items.json").read_text("utf-8")
)
PRIVATE_FIELDS = {"answer", "accepted", "sample", "explanation", "reference", "criteria"}


def new_blueprint():
    blueprint = deepcopy(BLUEPRINT)
    shuffle = SystemRandom().shuffle
    for question in blueprint["questions"]:
        if question["kind"] == "choice":
            answer = question["options"][question["answer"]]
            shuffle(question["options"])
            question["answer"] = question["options"].index(answer)
    return blueprint


def with_english_prompt(question):
    if question.get("prompt_en"):
        return question
    # Older attempts are frozen. Only add display text if the original prompt matches.
    for current in BLUEPRINT["questions"]:
        if current["id"] == question["id"] and current["prompt"] == question["prompt"]:
            translation = current.get("prompt_en")
            if translation:
                return {**question, "prompt_en": translation}
            break
    return question


def public_report(report):
    if report is None:
        return None
    result = {**report, "items": [with_english_prompt(item) for item in report["items"]]}
    if report.get("diagnosis"):
        result["diagnosis"] = public_diagnosis(report)
    return result


def public_attempt(attempt):
    return {
        **{key: attempt[key] for key in ("id", "revision", "current", "answers")},
        **{key: attempt["blueprint"][key] for key in ("version", "standard", "scope")},
        "result": public_report(attempt["result"]),
        "questions": [
            {
                key: value
                for key, value in with_english_prompt(question).items()
                if key not in PRIVATE_FIELDS
            }
            for question in attempt["blueprint"]["questions"]
        ]
        if attempt["result"] is None
        else [],
    }


def validate_draft(questions, current, answers):
    if not 0 <= current < len(questions):
        raise ValueError("题号超出本次试卷范围。")
    by_id = {question["id"]: question for question in questions}
    for question_id, value in answers.items():
        question = by_id.get(question_id)
        if question is None:
            raise ValueError("本次试卷不包含该题。")
        if value is None:
            continue
        if question["kind"] == "choice":
            if type(value) is not int or not 0 <= value < len(question["options"]):
                raise ValueError("请选择本题提供的选项。")
        elif not isinstance(value, str) or not value.strip() or len(value) > question["max_length"]:
            raise ValueError("请填写有效答案，或明确标记跳过。")


def normalize(text):
    return "".join(
        char
        for char in unicodedata.normalize("NFKC", text)
        if not char.isspace() and not unicodedata.category(char).startswith("P")
    )


def grade(blueprint, answers):
    items = []
    for question in blueprint["questions"]:
        value = answers[question["id"]]
        outcome = "skipped"
        if value is not None:
            if question["kind"] == "open":
                outcome = "review"
            else:
                correct = (
                    value == question["answer"]
                    if question["kind"] == "choice"
                    else normalize(value) in question["accepted"]
                )
                outcome = "correct" if correct else "incorrect"
        items.append({**deepcopy(question), "response": value, "outcome": outcome})

    bands = []
    reached = 0
    numerator, denominator = blueprint["scoring"]["reading_min_fraction"]
    for level in sorted({item["level"] for item in items if item["skill"] == "reading"}):
        group = [item for item in items if item["skill"] == "reading" and item["level"] == level]
        correct = sum(item["outcome"] == "correct" for item in group)
        bands.append({"level": level, "correct": correct, "total": len(group)})
        if reached == level - 1 and correct * denominator >= numerator * len(group):
            reached = level

    basics = [item for item in items if item["kind"] == "fill"]
    basic_correct = sum(item["outcome"] == "correct" for item in basics)
    return {
        "version": blueprint["version"],
        "standard": blueprint["standard"],
        "scope": blueprint["scope"],
        "scoring_version": blueprint["scoring"]["version"],
        "reading_min_fraction": [numerator, denominator],
        "reading": {"level": reached, "bands": bands},
        "writing": {
            "basic_correct": basic_correct,
            "basic_total": len(basics),
            "open_submitted": sum(item["outcome"] == "review" for item in items),
        },
        "advice": [
            {
                0: "先练从课表和标识中找时间、地点等明示信息。",
                1: "接下来练读包含变化、比较和原因的简单句。",
                2: "接下来练读短通知和邮件，找出主要意图与关键细节。",
                3: "接下来练把办事通知中的条件、目的和步骤联系起来。",
                4: "可以尝试多段短文，练习归纳各段的共同主线。",
            }[reached],
            "先练用短语填写日期、地点等信息。"
            if basic_correct < len(basics)
            else "核对句子是否交代完整信息，再练把安排、原因和解决办法连成一段。",
        ],
        "items": items,
        "feedback": None,
    }
