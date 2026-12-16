"""Atomic generation claims; external model calls never hold a database transaction."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


class LessonRepository:
    def __init__(self, database):
        self.collection = database.generated_lessons

    def ready(self, user_id, lesson_id):
        return self.collection.find_one({
            "_id": lesson_id, "user_id": user_id, "status": "ready",
        })

    def original(self, user_id, plan_id, unit_id, diagnosis_id, content_version):
        return self.collection.find_one(
            {"user_id": user_id, "status": "ready", "source.plan_id": plan_id,
             "source.unit_id": unit_id, "source.diagnosis_id": diagnosis_id,
             "source.content_version": content_version, "source.replaces": {"$exists": False}},
            sort=[("updated_at", -1)],
        )

    def inventory(self, user_id, plan_ids, inherited):
        # Exclude generated prose and the learner's original responses from the index.
        return self.collection.find(
            {"user_id": user_id, "status": "ready", "$or": [
                {"source.plan_id": {"$in": plan_ids}}, {"_id": {"$in": inherited}},
            ]},
            {"source.plan_id": 1, "source.unit_id": 1, "source.diagnosis_id": 1,
             "source.content_version": 1, "source.replaces": 1, "updated_at": 1},
        ).sort("updated_at", -1)

    def get(self, user_id, key):
        now = datetime.now(UTC)
        self.collection.update_one(
            {"_id": key, "user_id": user_id, "status": "running", "lease_until": {"$lte": now}},
            {
                "$set": {
                    "status": "failed",
                    "failure_code": "generation_interrupted",
                    "updated_at": now,
                }
            },
        )
        return self.collection.find_one({"_id": key, "user_id": user_id})

    def claim(self, user_id, key, request_id, source):
        now, token = datetime.now(UTC), str(uuid4())
        self.get(user_id, key)
        try:
            row = self.collection.find_one_and_update(
                {
                    "_id": key,
                    "user_id": user_id,
                    "status": {"$nin": ["ready", "running"]},
                    "request_id": {"$ne": request_id},
                },
                {
                    "$set": {
                        "user_id": user_id,
                        "status": "running",
                        "request_id": request_id,
                        "claim_token": token,
                        "lease_until": now + timedelta(seconds=150),
                        "source": source,
                        "updated_at": now,
                        "failure_code": None,
                    },
                    "$setOnInsert": {"created_at": now, "schema_version": 1},
                },
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
            return row, token
        except DuplicateKeyError:
            return self.get(user_id, key), None

    def finish(self, user_id, key, token, fields):
        self.collection.update_one(
            {
                "_id": key,
                "user_id": user_id,
                "claim_token": token,
                "status": "running",
                "lease_until": {"$gt": datetime.now(UTC)},
            },
            {"$set": {**fields, "updated_at": datetime.now(UTC)}},
        )
        return self.get(user_id, key)
