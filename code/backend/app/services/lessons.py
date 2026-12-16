"""Generate, validate and persist one private lesson per plan/unit/evidence snapshot."""

import hashlib
import json
import logging

from app.core.errors import ApiError
from app.db.repositories.learning import current_pretest
from app.domain.content.catalog import CATALOG, CONTENT_VERSION
from app.domain.content.lessons import (
    PROMPT_VERSION,
    VALIDATION_VERSION,
    lesson_prompt,
    validate_lesson,
)
from app.domain.learner.profile import weak_points
from app.domain.learner.study_focus import focus_for
from app.integrations.llm.deepseek import AnalysisUnavailable, DeepSeekClient
from app.services.hsk_materials import citation, lesson_materials
from app.services.planning import current_diagnosis

logger = logging.getLogger(__name__)


def context(app, user_id, unit_id, plan_id):
    plan = app.state.plans.get(user_id, plan_id)
    current = app.state.plans.current(user_id)
    if plan is None:
        raise ApiError(404, "未找到这份学习计划。", "plan_not_found")
    if not current or current["plan_id"] != plan_id or plan["status"] != "accepted":
        raise ApiError(409, "学习计划已变化，请重新打开当前课程。", "lesson_plan_stale")
    planned = next((unit for unit in plan["units"] if unit["unit_id"] == unit_id), None)
    topic = next((topic for topic in CATALOG["topics"] if topic["id"] == plan["topic_id"]), None)
    unit = next((unit for unit in topic["units"] if unit["id"] == unit_id), None) if topic else None
    if unit is None or planned is None:
        raise ApiError(404, "该单元不在你的学习计划中。", "lesson_not_found")
    if planned["content_version"] != CONTENT_VERSION:
        raise ApiError(409, "课程版本已更新，请重新生成学习安排。", "lesson_version_stale")
    record = app.state.learning.get(user_id)
    diagnosis = current_diagnosis(record)
    if diagnosis is None:
        raise ApiError(409, "请先完成前测，再生成课程正文。", "lesson_diagnosis_required")
    if plan["source_versions"]["diagnosis_id"] != diagnosis["diagnosis_id"]:
        raise ApiError(
            409, "前测已更新，请重新规划，原正文可在我的课程回看。", "lesson_source_stale"
        )
    pretest = current_pretest(record)
    if pretest and pretest.get("result"):
        report = pretest["result"]
        evidence = {
            "reading": report["reading"],
            "writing": report["writing"],
            "advice": report["advice"],
            "items": [
                {
                    key: item[key]
                    for key in (
                        "id",
                        "skill",
                        "level",
                        "prompt",
                        "material",
                        "options",
                        "response",
                        "outcome",
                        "explanation",
                        "criteria",
                    )
                    if key in item
                }
                for item in report["items"]
            ],
        }
    else:
        result = record["submissions"].get(diagnosis["submission_id"], {})
        evidence = {
            "score": diagnosis["score"],
            "items": [
                {
                    key: item[key]
                    for key in (
                        "prompt",
                        "options",
                        "selected_index",
                        "is_correct",
                        "explanation",
                    )
                    if key in item
                }
                for item in result.get("items", [])
            ],
        }
    payload = {
        "weak_points": weak_points(record, plan["topic_id"]),
        "study_focus": focus_for(
            record["submissions"], pretest.get("result") if pretest else None, plan["topic_id"]
        ),
        "topic": topic["title"],
        "goal": plan["goal"],
        "self_reported_level": plan.get("self_reported_level", "unknown"),
        "daily_minutes": plan["daily_minutes"],
        "diagnosis": {"scope": diagnosis["scope"], "evidence": evidence},
        "base_unit": {
            key: unit[key]
            for key in (
                "id",
                "title",
                "goal",
                "words",
                "grammar",
                "example",
                "dialogue",
                "practices",
            )
        },
    }
    source = {
        "plan_id": plan_id,
        "unit_id": unit_id,
        "content_version": CONTENT_VERSION,
        "diagnosis_id": diagnosis["diagnosis_id"],
        "prompt_version": PROMPT_VERSION,
        "validation_version": VALIDATION_VERSION,
        "input": payload,
    }
    fingerprint = hashlib.sha256(
        json.dumps(source, ensure_ascii=False, sort_keys=True).encode()
    ).hexdigest()
    key = hashlib.sha256(f"{user_id}:{fingerprint}".encode()).hexdigest()
    return key, source, unit


def public(row, unit, source):
    return {
        "status": row["status"] if row else "missing",
        "unit_id": unit["id"],
        "title": unit["title"],
        "goal": unit["goal"],
        "plan_id": source["plan_id"],
        "lesson_id": row["_id"] if row else None,
        "content": row.get("content") if row and row["status"] == "ready" else None,
        "model": row.get("model") if row else None,
        "generated_at": row.get("updated_at").isoformat() if row else None,
        "prompt_version": row["source"]["prompt_version"] if row else source["prompt_version"],
        "failure_code": row.get("failure_code") if row else None,
        "retrieval": row.get("retrieval") if row else None,
    }


def archive(app, user_id, lesson_id):
    row = app.state.lessons.ready(user_id, lesson_id)
    if row is None:
        raise ApiError(404, "未找到已保存的正文。", "lesson_not_found")
    source = row["source"]
    return public(row, source["input"]["base_unit"], source)


def _selected(app, user_id, plan, unit_id, key):
    lesson_id = plan.get("lesson_ids", {}).get(unit_id)
    if lesson_id:
        row = app.state.lessons.ready(user_id, lesson_id)
        if not row or row["source"]["unit_id"] != unit_id:
            raise ApiError(409, "原正文暂时无法读取，请刷新课程库。", "lesson_missing")
        return row
    # A prompt update changes the generation key, but must not replace an existing lesson.
    return app.state.lessons.original(
        user_id, plan["plan_id"], unit_id, plan["source_versions"]["diagnosis_id"], CONTENT_VERSION
    ) or app.state.lessons.get(user_id, key)


def read(app, user_id, unit_id, plan_id):
    key, source, unit = context(app, user_id, unit_id, plan_id)
    plan = app.state.plans.get(user_id, plan_id)
    return public(_selected(app, user_id, plan, unit_id, key), unit, source)


def select(app, user_id, unit_id, body):
    key, source, unit = context(app, user_id, unit_id, body.plan_id)
    plan = app.state.plans.get(user_id, body.plan_id)
    current = _selected(app, user_id, plan, unit_id, key)
    row = app.state.lessons.ready(user_id, body.lesson_id)
    if not row or row["source"]["unit_id"] != unit_id or not (
        body.lesson_id == plan.get("inherited_lessons", {}).get(unit_id)
        or (row["source"]["plan_id"] == body.plan_id
            and row["source"]["diagnosis_id"] == source["diagnosis_id"]
            and row["source"]["content_version"] == CONTENT_VERSION)
    ):
        raise ApiError(404, "未找到该单元的正文版本。", "lesson_not_found")
    if (plan["version"] != body.version or not current or current["status"] != "ready"
            or current["_id"] not in {body.lesson_id, body.current_lesson_id}
            or not app.state.plans.select_lesson(plan, unit_id, body.lesson_id)):
        raise ApiError(409, "正文已变化，请刷新后再选择。", "lesson_conflict")
    return public(row, unit, source)


def generate(app, user_id, unit_id, body):
    key, source, unit = context(app, user_id, unit_id, body.plan_id)
    repo = app.state.lessons
    plan = app.state.plans.get(user_id, body.plan_id)
    selected = _selected(app, user_id, plan, unit_id, key)
    generation_key = key
    if body.replace_lesson_id:
        if (not selected or selected["status"] != "ready"
                or selected["_id"] != body.replace_lesson_id):
            raise ApiError(409, "原正文已变化，请刷新后再生成。", "lesson_conflict")
        source["replaces"] = body.replace_lesson_id
        generation_key = hashlib.sha256(
            f"{key}:{body.replace_lesson_id}:{body.request_id}".encode()
        ).hexdigest()
    elif selected and selected["status"] == "ready":
        return public(selected, unit, source)
    row, token = repo.claim(user_id, generation_key, body.request_id, source)
    if token is None:
        return public(row, unit, source)
    try:
        hits, status, level = lesson_materials(app.state.retrieval, source["input"])
        evidence = {**source["input"], "hsk_materials": [hit.text for hit in hits],
                    "target_difficulty": level}
        raw = DeepSeekClient(app.state.settings).complete(
            lesson_prompt(),
            evidence,
            max_tokens=6500,
        )
        content = validate_lesson(raw, unit)
        # Do not commit late output after a plan/diagnosis/content change.
        latest_key, _, _ = context(app, user_id, unit_id, body.plan_id)
        latest = app.state.plans.current(user_id)
        if latest_key != key or not latest or latest["version"] != plan["version"]:
            raise ApiError(409, "学习记录已更新，请重新打开单元。", "lesson_source_stale")
    except ApiError:
        repo.finish(user_id, generation_key, token,
                    {"status": "failed", "failure_code": "source_stale"})
        raise
    except (AnalysisUnavailable, ValueError, KeyError, TypeError) as exc:
        failure_code = (
            "generation_unavailable"
            if isinstance(exc, AnalysisUnavailable)
            else "content_validation_failed"
        )
        logger.warning("lesson_generation_failed reason=%s", failure_code)
        row = repo.finish(
            user_id,
            generation_key,
            token,
            {
                "status": "failed",
                "failure_code": failure_code,
            },
        )
        return public(row, unit, source)
    row = repo.finish(
        user_id,
        generation_key,
        token,
        {
            "status": "ready",
            "content": content,
            "retrieval": {"status": status, "difficulty": level,
                          "sources": [citation(hit) for hit in hits]},
            "model": app.state.settings.deepseek_model,
            "failure_code": None,
        },
    )
    return public(row, unit, source)
