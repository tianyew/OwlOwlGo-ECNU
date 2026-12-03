"""content_import_batches: confirm writes pending-review drafts, never published items."""

from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from pymongo.database import Database


def _public(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    payload = deepcopy(doc)
    payload["id"] = payload.get("id") or payload.get("_id")
    payload.pop("_id", None)
    return payload


class ImportRepository:
    def __init__(self, database: Database):
        self._db = database
        self._batches = database.content_import_batches
        self._drafts = database.content_review_drafts
        self._questions = database.content_questions

    def by_request(self, user_id: str, request_id: str) -> dict | None:
        return _public(self._batches.find_one({"user_id": user_id, "request_id": request_id}))

    def by_fingerprint(self, user_id: str, fingerprint: str) -> dict | None:
        return _public(self._batches.find_one({"user_id": user_id, "fingerprint": fingerprint}))

    def list_for_user(self, user_id: str) -> list[dict]:
        items = [_public(doc) for doc in self._batches.find({"user_id": user_id})]
        items.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        for item in items:
            item["pending_review"] = self._questions.count_documents(
                {"batch_id": item["id"], "review_status": "pending"}
            )
            item.pop("rows", None)
            item.pop("issues", None)
        return items

    def get(self, batch_id: str, user_id: str | None = None) -> dict | None:
        query = {"_id": batch_id}
        if user_id:
            query["user_id"] = user_id
        doc = _public(self._batches.find_one(query))
        if doc is None:
            return None
        doc["pending_review"] = self._questions.count_documents(
            {"batch_id": doc["id"], "review_status": "pending"}
        )
        return doc

    def save(self, user_id: str, request_id: str, report: dict) -> dict:
        existing = self.by_request(user_id, request_id)
        if existing:
            return existing
        batch_id = str(uuid4())
        record = {
            "_id": batch_id,
            "id": batch_id,
            "user_id": user_id,
            "request_id": request_id,
            "status": "checked",
            "created_at": datetime.now(UTC).isoformat(),
            "schema_version": 1,
            **report,
        }
        self._batches.insert_one(record)
        return _public(record)

    def confirm(self, batch_id: str, user_id: str) -> dict:
        batch = self._batches.find_one({"_id": batch_id, "user_id": user_id})
        if batch is None:
            raise KeyError
        if batch["status"] == "imported":
            return _public(batch)
        if batch["error_count"] or not batch.get("rows"):
            raise ValueError("unresolved errors")
        from app.db.repositories.questions import QuestionRepository

        QuestionRepository(self._db).insert_import_rows(batch["rows"], user_id, batch_id)
        if self._drafts.count_documents({"batch_id": batch_id}) == 0:
            for row in batch["rows"]:
                self._drafts.insert_one(
                    {
                        **row,
                        "batch_id": batch_id,
                        "user_id": user_id,
                        "review_status": "pending",
                        "published": False,
                        "source_kind": "csv_import",
                        "schema_version": 1,
                    }
                )
        self._batches.update_one(
            {"_id": batch_id},
            {"$set": {"status": "imported", "imported_count": len(batch["rows"])}},
        )
        return _public(self._batches.find_one({"_id": batch_id}))

    def pending_review(self) -> list[dict]:
        return [
            deepcopy(item)
            for item in self._drafts.find({"review_status": "pending", "published": False})
        ]
