"""Create candidate schedules, optional model copy, and idempotent accept."""

import hashlib
import json
import logging
from datetime import UTC, datetime
from uuid import uuid4

from app.core.errors import ApiError
from app.db.repositories.learning import (
    ProgressConflict,
    current_pretest,
    latest_results,
    pretest_result,
)
from app.domain.content.catalog import CATALOG
from app.domain.learner.study_focus import focus_for
from app.domain.planning.explanation import (
    PROMPT_VERSION,
    InvalidExplanation,
    explanation_prompt,
    parse_model_explanation,
    rule_explanation,
)
from app.domain.planning.scheduler import ScheduleError, build_schedule
from app.domain.planning.unit_policy import POLICY_VERSION, approved_units
from app.integrations.llm.deepseek import AnalysisUnavailable, DeepSeekClient
from app.schemas.plans import AcceptRequest, ExplanationRequest, ProposalRequest
from app.services.course_library import compatible, library, reusable_lessons

TOPICS = {topic["id"]: topic["title"] for topic in CATALOG["topics"]}
logger = logging.getLogger(__name__)


def current_diagnosis(record: dict) -> dict | None:
    attempt = current_pretest(record)
    result = attempt.get("result") if attempt else None
    if result:
        reading = result.get("reading") or {}
        writing = result.get("writing") or {}
        return {
            "diagnosis_id": attempt["id"],
            "submission_id": attempt["id"],
            "score": None,
            "reading_level": reading.get("level"),
            "basic_correct": writing.get("basic_correct"),
            "basic_total": writing.get("basic_total"),
            "epoch": record.get("assessment_epoch", 0),
            "scope": result.get("scope")
            or "中文读写前测；年级到 HSK 的对应只是候选估计，不代表正式等级",
            "source": "reading_writing",
        }
    assessment = latest_results(record).get("assessment")
    if not assessment:
        return None
    return {
        "diagnosis_id": assessment["submission_id"],
        "submission_id": assessment["submission_id"],
        "score": assessment["score"],
        "epoch": record.get("assessment_epoch", 0),
        "scope": "固定8题拼音与声调文字辨识，不代表正式汉语等级或口语水平",
        "source": "phonetics",
    }


def completed_unit_ids(record: dict, topic_id: str) -> set[str]:
    indices = set(record["state"].get("completed", {}).get(topic_id, []))
    return {f"{topic_id}-{index}" for index in indices}


def public_plan(plan: dict) -> dict:
    payload = {
        key: plan[key]
        for key in (
            "plan_id",
            "version",
            "status",
            "topic_id",
            "goal",
            "daily_minutes",
            "source_versions",
            "days",
            "units",
            "diff",
            "created_at",
            "accepted_at",
            "edition",
            "last_unit_id",
            "self_reported_level",
            "inherited_lessons",
            "study_focus",
            "policy_label",
        )
        if key in plan
    }
    payload["explanation"] = plan.get("explanation")
    return payload


def propose(app, user_id: str, body: ProposalRequest) -> dict:
    preferences = app.state.preferences.get(user_id)
    if preferences.version != body.preferences_version or preferences.daily_minutes is None:
        raise ApiError(409, "学习设置已更新，请重新保存后再生成安排。", "preferences_stale")
    record = app.state.learning.get(user_id)
    diagnosis = current_diagnosis(record)
    if diagnosis is None:
        raise ApiError(422, "请先完成前测后再生成学习安排。", "diagnosis_required")
    if diagnosis["diagnosis_id"] != body.diagnosis_id:
        raise ApiError(409, "诊断已变化，请重新加载后再生成安排。", "diagnosis_stale")
    current = app.state.plans.current(user_id)
    current_version = current["version"] if current else 0
    if body.base_plan_version != current_version:
        raise ApiError(409, "当前计划版本已变化，请重新生成安排。", "plan_base_stale")

    fingerprint = _proposal_fingerprint(body, preferences, diagnosis, record)
    if app.state.plans.request_conflict(user_id, body.request_id, fingerprint):
        raise ApiError(409, "同一请求不能更换生成条件。", "request_conflict")
    existing = app.state.plans.find_proposal(user_id, body.request_id, fingerprint)
    if existing:
        return public_plan(existing)

    try:
        packed = build_schedule(
            approved_units(body.topic_id, getattr(app.state, "content_db", None)),
            preferences.daily_minutes,
            completed_unit_ids(record, body.topic_id),
        )
    except ScheduleError as exc:
        raise ApiError(422, exc.message, exc.code) from None

    diff = _diff(current, packed, body.topic_id, preferences.daily_minutes)
    created = datetime.now(UTC).isoformat()
    candidate = {
        "study_focus": focus_for(record["submissions"], pretest_result(record), body.topic_id),
        "topic_id": body.topic_id,
        "goal": preferences.goal,
        "self_reported_level": preferences.self_reported_level,
        "daily_minutes": preferences.daily_minutes,
        "source_versions": {
            "diagnosis_id": diagnosis["diagnosis_id"],
            "epoch": diagnosis["epoch"],
            "preferences_version": preferences.version,
            "catalog_version": 1,
            "policy_version": POLICY_VERSION,
            "base_plan_version": current_version,
            "evidence_fingerprint": fingerprint,
        },
        "days": packed["days"],
        "units": packed["units"],
        "diff": diff,
        "created_at": created,
        "accepted_at": None,
        "policy_label": "rule-pack-v1",
        "request_id": body.request_id,
    }
    reuse = reusable_lessons(app, user_id, candidate, diagnosis)
    candidate.update(inherited_lessons=reuse, lesson_ids=reuse)
    saved = app.state.plans.save_candidate(user_id, body.request_id, fingerprint, candidate)
    return public_plan(saved)


def _generate_explanation(plan, diagnosis, settings):
    client = DeepSeekClient(settings)
    prompt = explanation_prompt(plan, diagnosis)
    evidence = {
        "goal": plan["goal"],
        "daily_minutes": plan["daily_minutes"],
        "diagnosis": diagnosis,
        "units": [unit for unit in plan["units"] if not unit.get("already_completed")],
        "diff": plan.get("diff") or [],
    }
    for attempt in (1, 2):
        raw = client.complete(prompt, evidence, max_tokens=1500)
        try:
            parsed = parse_model_explanation(raw, plan, diagnosis)
        except InvalidExplanation as exc:
            logger.warning(
                "plan_explanation_validation_failed attempt=%d code=%s field=%s",
                attempt, exc.code, exc.field,
            )
            if attempt == 2:
                raise
            prompt += exc.correction()
        else:
            return {**parsed, "model": settings.deepseek_model}


def explain(app, user_id: str, plan_id: str, body: ExplanationRequest, settings) -> dict:
    plan = app.state.plans.get(user_id, plan_id)
    if plan is None:
        raise ApiError(404, "未找到该学习安排。", "plan_not_found")
    record = app.state.learning.get(user_id)
    diagnosis = current_diagnosis(record)
    fingerprint = hashlib.sha256(
        json.dumps(
            {"plan": plan["source_versions"], "units": plan["units"],
             "diff": plan.get("diff") or [], "diagnosis": diagnosis,
             "prompt_version": PROMPT_VERSION, "model": settings.deepseek_model},
            sort_keys=True,
        ).encode()
    ).hexdigest()
    stored = plan.get("explanation")
    if (stored and plan.get("explanation_fingerprint") == fingerprint
            and (stored.get("source") == "ai"
                 or plan.get("explanation_request_id") == body.request_id)):
        return {**stored, "plan_id": plan_id, "input_fingerprint": fingerprint}

    try:
        explanation = _generate_explanation(plan, diagnosis, settings)
    except (AnalysisUnavailable, InvalidExplanation) as exc:
        reason = exc.reason if isinstance(exc, AnalysisUnavailable) else "invalid_generation"
        explanation = {**rule_explanation(plan, diagnosis), "failure_reason": reason}
        logger.warning("plan_explanation_fallback reason=%s", reason)
    explanation["generated_at"] = datetime.now(UTC).isoformat()
    app.state.plans.save_explanation(plan_id, explanation, body.request_id, fingerprint)
    return {
        **explanation,
        "plan_id": plan_id,
        "input_fingerprint": fingerprint,
        "prompt_version": PROMPT_VERSION,
    }


def accept(app, user_id: str, plan_id: str, body: AcceptRequest, *, restore=False) -> dict:
    from types import SimpleNamespace

    from app.db.mongo import transaction
    from app.db.repositories.mongo_learning import MongoLearningRepository
    from app.db.repositories.plans import PlanRepository
    from app.db.repositories.preferences import PreferenceRepository

    learning = app.state.learning
    if not isinstance(learning, MongoLearningRepository):
        return _accept(app, user_id, plan_id, body, restore)

    def commit(session):
        context = SimpleNamespace(
            state=SimpleNamespace(
                learning=MongoLearningRepository(learning.db, session),
                plans=PlanRepository(learning.db, session),
                preferences=PreferenceRepository(learning.db, session),
                content_db=learning.db,
            )
        )
        return _accept(context, user_id, plan_id, body, restore)

    return transaction(learning.db, commit)


def _accept(app, user_id: str, plan_id: str, body: AcceptRequest, restore=False) -> dict:
    plan = app.state.plans.get(user_id, plan_id)
    if plan is None:
        raise ApiError(404, "未找到该学习安排。", "plan_not_found")
    replay = app.state.plans.accepted_request(user_id, body.request_id)
    if replay and (restore or replay["plan_id"] != plan_id):
        raise ApiError(409, "请重新确认要切换的课程。", "request_conflict")
    if restore and plan.get("restore_request_id") == body.request_id:
        replay = plan
    if replay:
        if replay["status"] != "accepted":
            raise ApiError(409, "当前计划已变化，请刷新课程库。", "plan_base_stale")
        progress = app.state.learning.public_progress(user_id)
        return {"plan": public_plan(replay), "progress": progress}

    if restore and (plan["status"] != "history" or not plan.get("version")):
        raise ApiError(409, "只能恢复曾经使用过的计划。", "not_history")
    if not restore and plan["status"] != "candidate":
        raise ApiError(409, "只能接受尚未生效的候选安排。", "not_candidate")
    current = app.state.plans.current(user_id)
    current_version = current["version"] if current else 0
    if current and not body.confirm_switch:
        raise ApiError(409, "切换前请确认保留当前课程并启用新安排。", "confirmation_required")
    if body.base_plan_version != current_version or (
        not restore and plan["source_versions"]["base_plan_version"] != current_version
    ):
        raise ApiError(409, "当前计划已变化，请重新生成安排。", "plan_base_stale")
    preferences = app.state.preferences.get(user_id)
    record = app.state.learning.get(user_id)
    diagnosis = current_diagnosis(record)
    sources = plan["source_versions"]
    available = {u.unit_id: u for u in approved_units(plan["topic_id"], app.state.content_db)}
    if (not compatible(plan, diagnosis, available)
            or diagnosis["epoch"] != sources["epoch"]
            or (not restore and preferences.version != sources["preferences_version"])):
        raise ApiError(409, "生成该安排时的诊断或设置已过时，请重新生成。", "sources_stale")
    try:
        progress = app.state.learning.save(
            user_id,
            {
                **record["state"],
                "topic": plan["topic_id"],
                "stage": "plan",
                "onboarding_complete": True,
            },
            body.revision,
        )
    except ProgressConflict as exc:
        raise ApiError(
            409, "学习进度已更新，请重新加载后再接受安排。", "progress_conflict"
        ) from exc
    accepted = app.state.plans.accept(
        user_id, plan_id, body.request_id, current_version + 1, restore=restore
    )
    return {
        "plan": public_plan(accepted),
        "progress": app.state.learning.without_unit_history(progress),
    }


def course_library(app, user_id):
    record = app.state.learning.get(user_id)
    return library(app, user_id, current_diagnosis(record), record["submissions"].values())


def ensure_legacy(app, user_id: str) -> dict | None:
    current = app.state.plans.current(user_id)
    if current:
        record = app.state.learning.get(user_id)
        diagnosis = current_diagnosis(record)
        requires = bool(diagnosis and diagnosis["epoch"] != current["source_versions"].get("epoch"))
        return {
            "plan": public_plan(current),
            "candidate": _public_optional(app.state.plans.latest_candidate(user_id)),
            "requires_replanning": requires,
        }
    record = app.state.learning.get(user_id)
    state = record["state"]
    if not (state.get("onboarding_complete") and state.get("topic")):
        return {
            "plan": None,
            "candidate": _public_optional(app.state.plans.latest_candidate(user_id)),
            "requires_replanning": False,
        }
    topic_id = state["topic"]
    try:
        packed = build_schedule(
            approved_units(topic_id, getattr(app.state, "content_db", None)),
            25,
            completed_unit_ids(record, topic_id),
        )
    except ScheduleError:
        packed = {"days": [], "units": []}
    preferences = app.state.preferences.get(user_id)
    diagnosis = current_diagnosis(record)
    snapshot = {
        "topic_id": topic_id,
        "goal": preferences.goal or TOPICS[topic_id],
        "daily_minutes": preferences.daily_minutes or 25,
        "source_versions": {
            "diagnosis_id": diagnosis["diagnosis_id"] if diagnosis else "legacy",
            "epoch": diagnosis["epoch"] if diagnosis else 0,
            "preferences_version": preferences.version,
            "catalog_version": 1,
            "policy_version": "legacy-preset-v0",
            "base_plan_version": 0,
            "evidence_fingerprint": "legacy-preset-v0",
        },
        "days": packed["days"],
        "units": packed["units"],
        "diff": [],
        "created_at": datetime.now(UTC).isoformat(),
        "accepted_at": datetime.now(UTC).isoformat(),
        "policy_label": "legacy-preset-v0",
        "request_id": f"legacy-{user_id[:8]}",
    }
    saved = app.state.plans.save_candidate(
        user_id, snapshot["request_id"], "legacy-preset-v0", snapshot
    )
    accepted = app.state.plans.accept(
        user_id, saved["plan_id"], f"accept-{saved['plan_id'][:8]}", 1
    )
    return {
        "plan": public_plan(accepted),
        "candidate": None,
        "requires_replanning": False,
    }


def _public_optional(plan: dict | None) -> dict | None:
    return public_plan(plan) if plan else None


def _proposal_fingerprint(body, preferences, diagnosis, record) -> str:
    payload = {
        "topic_id": body.topic_id,
        "diagnosis_id": diagnosis["diagnosis_id"],
        "epoch": diagnosis["epoch"],
        "preferences_version": preferences.version,
        "daily_minutes": preferences.daily_minutes,
        "goal": preferences.goal,
        "completed": sorted(completed_unit_ids(record, body.topic_id)),
        "study_focus": focus_for(record["submissions"], pretest_result(record), body.topic_id),
        "base_plan_version": body.base_plan_version,
        "policy_version": POLICY_VERSION,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def _diff(current: dict | None, packed: dict, topic_id: str, daily_minutes: int) -> list[dict]:
    if current is None:
        return []
    old_ids = [unit["unit_id"] for unit in current["units"] if not unit.get("already_completed")]
    new_ids = [unit["unit_id"] for unit in packed["units"] if not unit.get("already_completed")]
    changes = []
    if current["topic_id"] != topic_id:
        changes.append(
            {
                "change_id": str(uuid4()),
                "text": f"学习方向由{TOPICS[current['topic_id']]}改为{TOPICS[topic_id]}。",
            }
        )
    if current["daily_minutes"] != daily_minutes:
        changes.append(
            {
                "change_id": str(uuid4()),
                "text": f"每天时间由 {current['daily_minutes']} 分钟调整为 {daily_minutes} 分钟。",
            }
        )
    added = [unit_id for unit_id in new_ids if unit_id not in old_ids]
    removed = [unit_id for unit_id in old_ids if unit_id not in new_ids]
    if added:
        changes.append({"change_id": str(uuid4()), "text": f"新增单元：{'、'.join(added)}。"})
    if removed:
        changes.append({"change_id": str(uuid4()), "text": f"移出单元：{'、'.join(removed)}。"})
    if current["days"] != packed["days"] and not changes:
        changes.append({"change_id": str(uuid4()), "text": "每日单元划分发生变化。"})
    if not changes:
        changes.append({"change_id": str(uuid4()), "text": "安排未变化。"})
    return changes
