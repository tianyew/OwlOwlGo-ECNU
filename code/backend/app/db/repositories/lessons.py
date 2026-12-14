"""Atomic generation claims; external model calls never hold a database transaction."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


class LessonRepository:
    def __init__(self, database):
        self.collection = database.generated_lessons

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
