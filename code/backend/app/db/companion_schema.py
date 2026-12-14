"""Versioned migration for assistant collections only; account migrations stay separate."""

import hashlib
import json
from datetime import UTC, datetime

from app.db.mongo import check_replica_set, document_schema

VALIDATORS = {
    "companion_sessions": document_schema(
        {
            "_id": {"bsonType": "string"},
            "user_id": {"bsonType": "string"},
            "unit_id": {"bsonType": "string"},
            "content_version": {"bsonType": "int"},
            "revision": {"bsonType": "int", "minimum": 0},
            "status": {"enum": ["active", "paused"]},
            "questions": {"bsonType": "array"},
            "question_states": {"bsonType": "object"},
            "updated_at": {"bsonType": "date"},
        }
    ),
    "companion_events": document_schema(
        {
            "_id": {"bsonType": "string"},
            "event_id": {"bsonType": "string"},
            "user_id": {"bsonType": "string"},
            "session_id": {"bsonType": "string"},
            "fingerprint": {"bsonType": "string"},
            "status": {"enum": ["pending", "succeeded", "failed"]},
            "created_at": {"bsonType": "date"},
        }
    ),
    "companion_preferences": document_schema(
        {
            "_id": {"bsonType": "string"},
            "user_id": {"bsonType": "string"},
            "version": {"bsonType": "int", "minimum": 1},
            "proactive_hints": {"bsonType": "bool"},
            "updated_at": {"bsonType": "date"},
        }
    ),
    "companion_requests": document_schema(
        {
            "_id": {"bsonType": "string"},
            "user_id": {"bsonType": "string"},
            "session_id": {"bsonType": "string"},
            "fingerprint": {"bsonType": "string"},
            "created_at": {"bsonType": "date"},
        }
    ),
}
INDEXES = {
    "companion_sessions": {
        "owner_unit_version": ([("user_id", 1), ("unit_id", 1), ("content_version", 1)], True),
    },
    "companion_events": {
        "owner_event": ([("user_id", 1), ("event_id", 1)], True),
        "session_history": ([("user_id", 1), ("session_id", 1), ("created_at", -1)], False),
    },
    "companion_preferences": {"owner": ([("user_id", 1)], True)},
    "companion_requests": {},
}
LEGACY_DIGEST = hashlib.sha256(
    json.dumps(
        {"validators": VALIDATORS, "indexes": INDEXES},
        sort_keys=True,
    ).encode()
).hexdigest()

VALIDATORS.update({
    "companion_memory_settings": document_schema({
        "_id": {"bsonType": "string"}, "user_id": {"bsonType": "string"},
        "version": {"bsonType": "int", "minimum": 0},
        "generation": {"bsonType": "int", "minimum": 0},
        "enabled": {"bsonType": "bool"}, "explanation_language": {"enum": ["zh", "en"]},
        "show_pinyin": {"bsonType": "bool"}, "more_examples": {"bsonType": "bool"},
        "updated_at": {"bsonType": "date"},
    }),
    "companion_summaries": document_schema({
        "_id": {"bsonType": "string"}, "user_id": {"bsonType": "string"},
        "scope": {"bsonType": "object"}, "entries": {"bsonType": "array"},
        "status": {"enum": ["active", "deleted"]},
        "forgotten_through": {"bsonType": "int"}, "covered_through": {"bsonType": "int"},
        "created_at": {"bsonType": "date"}, "updated_at": {"bsonType": "date"},
        "valid_until": {"bsonType": "date"}, "policy_version": {"bsonType": "string"},
    }),
    "companion_memory_jobs": document_schema({
        "_id": {"bsonType": "string"}, "user_id": {"bsonType": "string"},
        "scope": {"bsonType": "object"}, "target_revision": {"bsonType": "int"},
        "status": {"enum": ["pending", "running", "done", "cancelled"]},
        "attempts": {"bsonType": "int"}, "created_at": {"bsonType": "date"},
    }),
})
INDEXES["companion_events"]["memory_history"] = (
    [("user_id", 1), ("session_id", 1), ("memory_scope", 1), ("status", 1), ("revision", -1)],
    False,
)
INDEXES.update({
    "companion_memory_settings": {"owner": ([("user_id", 1)], True)},
    "companion_summaries": {
        "owner_status": ([("user_id", 1), ("status", 1), ("created_at", -1)], False),
    },
    "companion_memory_jobs": {
        "ready": ([("status", 1), ("created_at", -1)], False),
        "owner": ([("user_id", 1)], False),
    },
})
DIGEST = hashlib.sha256(json.dumps(
    {"validators": VALIDATORS, "indexes": INDEXES}, sort_keys=True,
).encode()).hexdigest()


def check_schema(db):
    row = db.schema_migrations.find_one({"_id": "companion"})
    if not row or row.get("version") != 2 or row.get("checksum") != DIGEST:
        raise RuntimeError("Run python -m app.services.companion_manage init")
    for name, indexes in INDEXES.items():
        options = db[name].options()
        if options.get("validator") != VALIDATORS[name] or (
            options.get("validationLevel") != "strict" or options.get("validationAction") != "error"
        ):
            raise RuntimeError("Assistant validator mismatch")
        actual = db[name].index_information()
        for index, (keys, unique) in indexes.items():
            if actual.get(index, {}).get("key") != keys or (
                unique and not actual[index].get("unique")
            ):
                raise RuntimeError("Assistant index mismatch")


def initialize_schema(db):
    check_replica_set(db)
    previous = db.schema_migrations.find_one({"_id": "companion"})
    if previous and (previous.get("version"), previous.get("checksum")) not in {
        (1, LEGACY_DIGEST), (2, DIGEST),
    }:
        raise RuntimeError("Unsupported assistant schema; use the matching upgrade")
    names = db.list_collection_names()
    for name, validator in VALIDATORS.items():
        options = {"validator": validator, "validationLevel": "strict", "validationAction": "error"}
        if name not in names:
            db.create_collection(name, **options)
        else:
            db.command("collMod", name, **options)
        for index, (keys, unique) in INDEXES[name].items():
            db[name].create_index(keys, name=index, unique=unique)
    db.schema_migrations.update_one(
        {"_id": "companion"},
        {
            "$set": {
                "version": 2,
                "checksum": DIGEST,
                "applied_at": datetime.now(UTC),
            }
        },
        upsert=True,
    )
    check_schema(db)
