"""Planning copy accepts scope disclaimers, while keeping references and claims strict."""

import json

import pytest

from app.domain.planning.explanation import explanation_prompt, parse_model_explanation

PLAN = {
    "goal": "学会日常用语", "daily_minutes": 60,
    "units": [{"unit_id": "daily-0"}, {"unit_id": "daily-1"}],
    "diff": [{"change_id": "change-one", "text": "调整时间"}],
}
DIAGNOSIS = {"diagnosis_id": "00000000-0000-4000-8000-000000000001", "score": 100}
RW_DIAGNOSIS = {
    "diagnosis_id": "00000000-0000-4000-8000-000000000002",
    "reading_level": 4,
    "source": "reading_writing",
    "scope": "阅读参考 HSK 一级至四级，写作覆盖基础书写、句子和段落。",
}


def explanation(summary="按照先修顺序学习，每天不超过60分钟。", diagnosis=DIAGNOSIS):
    return {
        "summary": summary,
        "unit_reasons": [{"unit_id": unit["unit_id"], "text": "结合本课目标练习。",
                          "evidence_ids": [diagnosis["diagnosis_id"]]} for unit in PLAN["units"]],
        "change_reasons": [{"change_id": "change-one", "text": "根据时间预算调整。"}],
    }


@pytest.mark.parametrize("summary", [
    "前测100分仅反映拼音声调文字辨识，不代表口语水平。",
    "不能据此判断听力和口语能力。",
    "本次未测量的听说能力不能下结论。",
    "口语水平尚未评估。",
    "后续可练习日常口语表达。",
])
def test_scope_disclaimers_and_future_exercises_are_accepted(summary):
    assert parse_model_explanation(json.dumps(explanation(summary)), PLAN, DIAGNOSIS)[
        "source"] == "ai"


@pytest.mark.parametrize("summary", [
    "你的口语水平优秀。", "你练习口语已经非常熟练。", "你已经提升了口语。",
    "前测不代表口语水平，但你的听力很好。",
    "建议根据你的口语优秀表现提高难度。",
])
def test_unsupported_skill_claims_still_fail(summary):
    with pytest.raises(ValueError):
        parse_model_explanation(json.dumps(explanation(summary)), PLAN, DIAGNOSIS)


@pytest.mark.parametrize("invalid", ["score", "前测100分", "pretest", "unknown-id"])
def test_fabricated_evidence_is_never_silently_repaired(invalid):
    value = explanation()
    value["unit_reasons"][0]["evidence_ids"] = [invalid]
    with pytest.raises(ValueError):
        parse_model_explanation(json.dumps(value), PLAN, DIAGNOSIS)


def test_missing_duplicate_and_malformed_items_fail():
    for mutate in (
        lambda value: value["unit_reasons"].pop(),
        lambda value: value["unit_reasons"].append(value["unit_reasons"][0]),
        lambda value: value.update(change_reasons=[]),
        lambda value: value.update(unit_reasons="bad-shape"),
        lambda value: value["change_reasons"][0].update(text="你的写作水平优秀。"),
    ):
        value = explanation()
        mutate(value)
        with pytest.raises(ValueError):
            parse_model_explanation(json.dumps(value), PLAN, DIAGNOSIS)


def test_prompt_lists_exact_allowed_ids_and_uses_actual_output_schema():
    prompt = explanation_prompt(PLAN, DIAGNOSIS)
    assert DIAGNOSIS["diagnosis_id"] in prompt
    assert "allowed_evidence_ids" in prompt and "分数" in prompt
    assert all(unit["unit_id"] in prompt for unit in PLAN["units"])
    assert "change-one" in prompt
    assert "additionalProperties" in prompt


@pytest.mark.parametrize("summary", [
    "前测阅读水平为4，写作覆盖基础书写、句子和段落，不能代表口语水平。",
    "阅读参考 HSK 一级至四级，写作覆盖基础书写；听力与口语尚未评估。",
])
def test_reading_writing_scope_mentions_writing(summary):
    body = explanation(summary, RW_DIAGNOSIS)
    assert parse_model_explanation(json.dumps(body), PLAN, RW_DIAGNOSIS)["source"] == "ai"


def test_reading_writing_still_blocks_unmeasured_oral_claims():
    with pytest.raises(ValueError):
        parse_model_explanation(
            json.dumps(explanation("前测不代表口语水平，但你的听力很好。", RW_DIAGNOSIS)),
            PLAN,
            RW_DIAGNOSIS,
        )
