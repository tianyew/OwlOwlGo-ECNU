"""study_plans collection. Cross-document links are filtered in Python, not FKs."""

from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from pymongo.database import Database


def _public(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    payload = deepcopy(doc)
    payload["plan_id"] = payload.get("plan_id") or payload.get("_id")
    payload.pop("_id", None)
    return payload


class PlanRepository:
    def __init__(self, database: Database, session=None):
        self._session = session
        self._col = database.study_plans

    def get(self, user_id: str, plan_id: str) -> dict | None:
        return _public(
            self._col.find_one({"_id": plan_id, "user_id": user_id}, session=self._session)
        )

    def current(self, user_id: str) -> dict | None:
        accepted = list(
            self._col.find({"user_id": user_id, "status": "accepted"}, session=self._session)
        )
        if not accepted:
            return None
        return _public(max(accepted, key=lambda plan: plan.get("version") or 0))

    def latest_candidate(self, user_id: str) -> dict | None:
        candidates = list(
            self._col.find({"user_id": user_id, "status": "candidate"}, session=self._session)
        )
        if not candidates:
            return None
        return _public(max(candidates, key=lambda plan: plan.get("created_at") or ""))

    def find_proposal(self, user_id: str, request_id: str, fingerprint: str) -> dict | None:
        return _public(
            self._col.find_one(
                {"user_id": user_id, "request_id": request_id, "fingerprint": fingerprint},
                session=self._session,
            )
        )

    def request_conflict(self, user_id: str, request_id: str, fingerprint: str) -> bool:
        for doc in self._col.find(
            {"user_id": user_id, "request_id": request_id}, session=self._session
        ):
            if doc.get("fingerprint") != fingerprint:
                return True
        return False

    def save_candidate(self, user_id: str, request_id: str, fingerprint: str, plan: dict) -> dict:
        existing = self.find_proposal(user_id, request_id, fingerprint)
        if existing:
            return existing
        self._col.update_many(
            {"user_id": user_id, "status": "candidate"},
            {"$set": {"status": "history"}},
            session=self._session,
        )
        plan_id = str(uuid4())
        record = {
            **plan,
            "_id": plan_id,
            "plan_id": plan_id,
            "user_id": user_id,
            "status": "candidate",
            "version": None,
            "request_id": request_id,
            "fingerprint": fingerprint,
            "schema_version": 1,
        }
        self._col.insert_one(record, session=self._session)
        return _public(record)

    def save_explanation(self, plan_id: str, explanation: dict, request_id: str, fingerprint: str):
        self._col.update_one(
            {"_id": plan_id},
            {
                "$set": {
                    "explanation": explanation,
                    "explanation_request_id": request_id,
                    "explanation_fingerprint": fingerprint,
                }
            },
            session=self._session,
        )

    def accepted_request(self, user_id: str, request_id: str) -> dict | None:
        return _public(
            self._col.find_one(
                {"user_id": user_id, "accept_request_id": request_id}, session=self._session
            )
        )

    def accept(self, user_id: str, plan_id: str, request_id: str, version: int) -> dict:
        replay = self.accepted_request(user_id, request_id)
        if replay:
            return replay
        self._col.update_many(
            {"user_id": user_id, "status": "accepted"},
            {"$set": {"status": "history"}},
            session=self._session,
        )
        accepted_at = datetime.now(UTC).isoformat()
        self._col.update_one(
            {"_id": plan_id, "user_id": user_id},
            {
                "$set": {
                    "status": "accepted",
                    "version": version,
                    "accepted_at": accepted_at,
                    "accept_request_id": request_id,
                }
            },
            session=self._session,
        )
        return self.get(user_id, plan_id)
