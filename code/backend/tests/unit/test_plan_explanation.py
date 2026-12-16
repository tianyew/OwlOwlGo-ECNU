"""Planning copy accepts scope disclaimers, while keeping references and claims strict."""

import json

import pytest

from app.domain.planning.explanation import (
    InvalidExplanation,
    explanation_prompt,
    parse_model_explanation,
    rule_explanation,
)

PLAN = {
    "goal": "学会日常用语", "daily_minutes": 60,
    "units": [{"unit_id": "daily-0"}, {"unit_id": "daily-1"}],
    "diff": [{"change_id": "change-one", "text": "调整时间"}],
}
DIAGNOSIS = {"diagnosis_id": "00000000-0000-4000-8000-000000000001", "score": 100}


def explanation(summary="按照先修顺序学习，每天不超过60分钟。"):
    return {
        "summary": summary,
        "unit_reasons": [{"unit_id": unit["unit_id"], "text": "结合本课目标练习。",
                          "evidence_ids": [DIAGNOSIS["diagnosis_id"]]} for unit in PLAN["units"]],
        "change_reasons": [{"change_id": "change-one", "text": "根据时间预算调整。"}],
    }


@pytest.mark.parametrize("summary", [
    "前测100分仅反映拼音声调文字辨识，不代表口语水平。",
    "不能据此判断听力和口语能力。",
    "本次未测量的听说能力不能下结论。",
    "口语水平尚未评估。",
    "后续可练习日常口语表达。",
    "通过日常口语练习，学习与同学打招呼。",
    "本课安排听力和口语训练，再练习写作。",
    "读写前测不能代表你的实际口语或听力水平。",
    "口语交流场景有助于理解本课例句。",
])
def test_scope_disclaimers_and_future_exercises_are_accepted(summary):
    assert parse_model_explanation(json.dumps(explanation(summary)), PLAN, DIAGNOSIS)[
        "source"] == "ai"


@pytest.mark.parametrize("summary", [
    "你的口语水平优秀。", "你练习口语已经非常熟练。", "你已经提升了口语。",
    "前测不代表口语水平，但你的听力很好。",
    "建议根据你的口语优秀表现提高难度。",
    "建议安排口语练习，因为你的发音很差。",
    "前测未评估听力，但你的口语很强。",
    "你的口语练习表现优秀。",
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


def test_reasons_are_returned_in_plan_order():
    value = explanation()
    value["unit_reasons"].reverse()
    parsed = parse_model_explanation(json.dumps(value), PLAN, DIAGNOSIS)
    assert [r["unit_id"] for r in parsed["unit_reasons"]] == ["daily-0", "daily-1"]


def test_schema_failure_does_not_leak_model_keys_into_retry():
    value = {**explanation(), "private-key": "private-text"}
    with pytest.raises(InvalidExplanation) as caught:
        parse_model_explanation(json.dumps(value), PLAN, DIAGNOSIS)
    assert caught.value.code == "extra_forbidden"
    assert caught.value.field == "extra"
    assert "private" not in caught.value.correction()


def test_zero_reading_level_is_not_a_missing_diagnosis():
    plan = {**PLAN, "units": []}
    summary = rule_explanation(plan, {
        "diagnosis_id": "reading", "source": "reading_writing", "score": None,
        "reading_level": 0, "basic_correct": 0, "basic_total": 2,
    })["summary"]
    assert "一级阅读证据暂不足" in summary and "基础书写 2 题答对 0 题" in summary
    assert "拼音" not in summary
    assert "前测 100 分" in rule_explanation(plan, DIAGNOSIS)["summary"]
    assert "暂无可引用" in rule_explanation(plan, None)["summary"]
