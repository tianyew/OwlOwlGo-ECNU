"""Read-only integration with current assessment state; no score/progress mutations."""

from app.db.repositories.learning import current_pretest
from app.services.companion_errors import fail


def guard_learning(repository, user_id):
    record = repository.get(user_id)
    state = record["state"]
    pretest = current_pretest(record)
    if (
        (pretest and pretest.get("result") is None)
        or state.get("drafts")
        or (state.get("quiz", {}).get("stage") == "quiz" and not state["quiz"].get("submitted"))
        or any(a.get("status") == "active" for a in record.get("attempts", {}).values())
    ):
        fail(409, "formal_assessment_active", "正式测验进行中，暂不提供解题帮助。请先完成测验。")
    return (record["assessment_epoch"], state.get("topic"))
