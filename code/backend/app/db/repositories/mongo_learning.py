"""Transactional learner state, with separately stored submissions and pretest history."""

from copy import deepcopy
from hashlib import sha256

from pymongo.errors import DuplicateKeyError

from app.db.mongo import transaction
from app.db.repositories.learning import LearningRepository, UnitSubmissionConflict
from app.integrations.llm.prompts.assessment import PROMPT_VERSION

HISTORY = {
    "submissions": "learning_submissions",
    "pretests": "learning_pretests",
    "variants": "learning_variants",
}


def history_id(user_id, record_id):
    return sha256(f"{user_id}\0{record_id}".encode()).hexdigest()


class MongoLearningRepository(LearningRepository):
    atomic_quiz_submission = True

    def __init__(self, database, session=None):
        self.db = database
        self.session = session

    def _load(self, user_id, session):
        doc = self.db.learning_progress.find_one({"_id": user_id}, session=session)
        record = deepcopy(doc["record"]) if doc else self.empty()
        for key, collection in HISTORY.items():
            rows = (
                self.db[collection].find({"user_id": user_id}, session=session).sort("ordinal", 1)
            )
            history = {row["record_id"]: row["record"] for row in rows}
            if history or key == "submissions" or key in record:
                record[key] = history
        self.migrate(record)
        self.normalize(record)
        if record.get("analysis") and record["analysis"].get("prompt_version") != PROMPT_VERSION:
            record["analysis"] = None
        return record

    def get(self, user_id):
        if self.session is not None:
            return self._load(user_id, self.session)
        return transaction(self.db, lambda session: self._load(user_id, session))

    def _persist(self, user_id, record, previous, session):
        header = {key: value for key, value in record.items() if key not in HISTORY}
        # Preserve an empty pretest map for compatibility with the JSON contract.
        if "pretests" in record:
            header["pretests"] = {}
        self.db.learning_progress.replace_one(
            {"_id": user_id},
            {"_id": user_id, "schema_version": 1, "record": header},
            upsert=True,
            session=session,
        )
        for key, collection in HISTORY.items():
            old = previous.get(key, {})
            current = record.get(key, {})
            for ordinal, (record_id, value) in enumerate(current.items()):
                if old.get(record_id) == value:
                    continue
                self.db[collection].replace_one(
                    {"_id": history_id(user_id, record_id)},
                    {
                        "_id": history_id(user_id, record_id),
                        "user_id": user_id,
                        "record_id": record_id,
                        "ordinal": ordinal,
                        "record": value,
                        "schema_version": 1,
                    },
                    upsert=True,
                    session=session,
                )
            for record_id in old.keys() - current.keys():
                self.db[collection].delete_one(
                    {"_id": history_id(user_id, record_id)},
                    session=session,
                )

    def _update(self, user_id, operation):
        def write(session):
            record = self._load(user_id, session)
            previous = deepcopy(record)
            result = operation(record)
            self._persist(user_id, record, previous, session)
            return result

        if self.session is not None:
            return write(self.session)

        # Concurrent first writes may race on the unique user key. Replay domain
        # checks in a new snapshot; subsequent writes use MongoDB's transaction retry.
        for retry in range(3):
            try:
                return transaction(self.db, write)
            except DuplicateKeyError:
                if retry == 2:
                    raise

    def submit_quiz(
        self,
        user_id,
        quiz_id,
        submission_id,
        version,
        answers,
        revision,
        quiz_snapshot=None,
        lesson_id=None,
    ):
        if not quiz_snapshot:
            return super().submit_quiz(
                user_id,
                quiz_id,
                submission_id,
                version,
                answers,
                revision,
                lesson_id=lesson_id,
            )

        def write(session):
            attempt = self.db.content_quiz_attempts.find_one(
                {"_id": quiz_snapshot["attempt_id"], "user_id": user_id, "quiz_id": quiz_id},
                session=session,
            )
            if not attempt or attempt["status"] == "paused":
                raise UnitSubmissionConflict("测验已更新或停用，请重新加载。")
            if attempt["questions"] != quiz_snapshot["questions"]:
                raise UnitSubmissionConflict("试卷已变化，请重新加载。")
            record = self._load(user_id, session)
            previous = deepcopy(record)
            # Run the same domain operation within this existing transaction.
            unit = _LearningUnit(record)
            result = unit.submit_quiz(
                user_id,
                quiz_id,
                submission_id,
                version,
                answers,
                revision,
                quiz_snapshot,
                lesson_id=lesson_id,
            )
            if submission_id in previous["submissions"]:
                return result
            if (attempt["status"] == "submitted" and not attempt.get("lesson_id")
                    and attempt.get("result") != result["result"]):
                raise UnitSubmissionConflict("这份试卷已经提交。")
            self._persist(user_id, record, previous, session)
            self.db.content_quiz_attempts.update_one(
                {"_id": attempt["_id"]},
                {
                    "$set": {
                        "status": "submitted",
                        "draft": None,
                        "result": result["result"],
                        "updated_at": result["result"]["created_at"],
                    }
                },
                session=session,
            )
            return result

        return transaction(self.db, write)


class _LearningUnit(LearningRepository):
    """Domain operations over a record already owned by an outer transaction."""

    def __init__(self, record):
        self.record = record

    def _update(self, user_id, operation):
        return operation(self.record)
