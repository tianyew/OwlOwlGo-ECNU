"""Read-only integration with current assessment state; no score/progress mutations."""

from app.db.repositories.learning import current_pretest
from app.domain.learner.profile import build_profile
from app.services.companion_errors import fail


def guard_learning(repository, user_id):
    record = repository.get(user_id)
    state = record["state"]
    pretest = current_pretest(record)
    # Merely browsing/restarting a quiz can leave a draft with no answer attempt.
    started_draft = any(draft.get("answers") for draft in state.get("drafts", {}).values())
    if (
        (pretest and pretest.get("result") is None)
        or started_draft
        or (state.get("quiz", {}).get("stage") == "quiz" and not state["quiz"].get("submitted"))
        or any(a.get("status") == "active" for a in record.get("attempts", {}).values())
    ):
        fail(409, "formal_assessment_active", "正式测验进行中，暂不提供解题帮助。请先完成测验。")
    return (record["assessment_epoch"], state.get("topic"))


def learner_context(learning, preferences, user_id, question):
    """Reuse business facts, excluding answer keys and unrelated assessment material."""
    record = learning.get(user_id)
    preference = preferences.get(user_id)
    profile = build_profile(record["submissions"])
    points = question["knowledge_points"]
    related = [
        {key: item[key] for key in ("name", "evidence_count", "latest_score", "evidence_status")}
        for item in profile["knowledge_points"]
        if any(point in item["name"] or item["name"] in point for point in points)
    ][:3]
    return {
        "preferences_version": preference.version,
        "goal": preference.goal, "daily_minutes": preference.daily_minutes,
        "self_reported_level": preference.self_reported_level,
        "related_knowledge": related, "profile_policy_version": profile["policy_version"],
        "scope": profile["scope"],
    }
