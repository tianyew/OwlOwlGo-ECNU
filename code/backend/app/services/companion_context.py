"""Read-only integration with current assessment state; no score/progress mutations."""

from app.db.repositories.learning import current_pretest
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
