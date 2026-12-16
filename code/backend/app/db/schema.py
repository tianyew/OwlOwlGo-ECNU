"""Explicit, repeatable migrations for every application collection (no startup DDL)."""

import hashlib
import json
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pymongo import timeout
from pymongo.errors import DuplicateKeyError

from app.db import companion_schema
from app.db.mongo import (
    _seed_units,
    check_replica_set,
    document_schema,
)
from app.db.mongo import (
    check_schema as check_accounts,
)
from app.db.mongo import (
    initialize_schema as initialize_accounts,
)


def index(keys, **options):
    return {"key": keys, **options}


CONTENT_INDEXES = {
    "learning_preferences": [index([("user_id", 1)], unique=True)],
    "study_plans": [
        index([("user_id", 1), ("status", 1)]),
        index([("user_id", 1), ("request_id", 1), ("fingerprint", 1)]),
        index([("user_id", 1), ("accept_request_id", 1)]),
    ],
    "content_import_batches": [
        index([("user_id", 1), ("request_id", 1)], unique=True),
        index([("user_id", 1), ("fingerprint", 1)]),
    ],
    "content_review_drafts": [index([("batch_id", 1)])],
    "content_questions": [
        index([("review_status", 1), ("published", 1)]),
        index([("batch_id", 1)]),
        index([("generation_id", 1)]),
        index([("author_id", 1)]),
    ],
    "content_generations": [index([("user_id", 1), ("request_id", 1)], unique=True)],
    "content_quiz_attempts": [
        index([("user_id", 1), ("quiz_id", 1), ("status", 1)]),
        index([("user_id", 1), ("request_id", 1)]),
    ],
    "content_units": [index([("topic_id", 1)])],
}
CONTENT = {
    name: {
        "validator": document_schema({"_id": {"bsonType": ["string", "objectId"]}}),
        "indexes": indexes,
    }
    for name, indexes in CONTENT_INDEXES.items()
}
LEARNING = {
    "learning_progress": {
        "validator": document_schema(
            {
                "_id": {"bsonType": "string"},
                "schema_version": {"enum": [1]},
                "record": {"bsonType": "object"},
            }
        ),
        "indexes": [],
    },
    **{
        name: {
            "validator": document_schema(
                {
                    "_id": {"bsonType": "string"},
                    "user_id": {"bsonType": "string"},
                    "record_id": {"bsonType": "string"},
                    "ordinal": {"bsonType": "int", "minimum": 0},
                    "schema_version": {"enum": [1]},
                    "record": {"bsonType": "object"},
                }
            ),
            "indexes": [
                index([("user_id", 1), ("record_id", 1)], unique=True),
                index([("user_id", 1), ("ordinal", 1)]),
            ],
        }
        for name in ("learning_submissions", "learning_pretests")
    },
}
RAG = {
    "rag_documents": {
        "validator": document_schema(
            {
                "_id": {"bsonType": "string"},
                "revision": {"bsonType": "int", "minimum": 1},
                "deleted": {"bsonType": "bool"},
            }
        ),
        "indexes": [],
    },
    "rag_chunks": {
        "validator": document_schema(
            {
                "_id": {"bsonType": "string"},
                "document_id": {"bsonType": "string"},
                "generation": {"bsonType": "string"},
                "ordinal": {"bsonType": "int"},
                "embedding_key": {"bsonType": "string"},
                "embedding": {"bsonType": "array"},
                "text": {"bsonType": "string"},
                "spec": {"bsonType": "object"},
            }
        ),
        "indexes": [index([("document_id", 1), ("generation", 1), ("ordinal", 1)], unique=True)],
    },
}
LESSONS = {
    "generated_lessons": {
        "validator": document_schema({
            "_id": {"bsonType": "string", "pattern": r"^[0-9a-f]{64}$"},
            "user_id": {"bsonType": "string"},
            "schema_version": {"enum": [1]},
            "status": {"enum": ["running", "ready", "failed"]},
            "source": {"bsonType": "object"},
            "created_at": {"bsonType": "date"},
            "updated_at": {"bsonType": "date"},
        }),
        "indexes": [index([("user_id", 1), ("source.plan_id", 1), ("source.unit_id", 1)])],
    },
}
# Independent migration: an existing learning module keeps its original checksum.
VARIANTS = {"learning_variants": LEARNING["learning_submissions"]}
MODULES = {
    "learning": LEARNING, "content": CONTENT, "rag": RAG, "lessons": LESSONS,
    "review_variants": VARIANTS,
}


def digest(definition):
    return hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()


def index_name(spec):
    return "_".join(f"{key}_{direction}" for key, direction in spec["key"])


@contextmanager
def migration_lease(db, name="application"):
    with timeout(60):
        owner, now = str(uuid4()), datetime.now(UTC)
        try:
            db.migration_locks.update_one(
                {"_id": name, "expires_at": {"$lte": now}},
                {"$set": {"owner": owner, "expires_at": now + timedelta(minutes=2)}},
                upsert=True,
            )
        except DuplicateKeyError:
            raise RuntimeError("Another migration is running; retry later") from None
        try:
            yield
        finally:
            db.migration_locks.delete_one({"_id": name, "owner": owner})


def check_module(db, name, definition):
    row = db.schema_migrations.find_one({"_id": name})
    if not row or row.get("version") != 1 or row.get("checksum") != digest(definition):
        raise RuntimeError(f"MongoDB {name} schema missing/mismatched; run mongo_manage init")
    for collection, spec in definition.items():
        options = db[collection].options()
        if any(
            options.get(key) != value
            for key, value in {
                "validator": spec["validator"],
                "validationLevel": "strict",
                "validationAction": "error",
            }.items()
        ):
            raise RuntimeError(f"MongoDB {collection} validator mismatch")
        actual = db[collection].index_information()
        for expected in spec["indexes"]:
            if any(actual.get(index_name(expected), {}).get(k) != v for k, v in expected.items()):
                raise RuntimeError(f"MongoDB {collection} index mismatch")


def initialize_module(db, name, definition):
    row = db.schema_migrations.find_one({"_id": name})
    if row and (row.get("version") != 1 or row.get("checksum") != digest(definition)):
        raise RuntimeError(f"Unsupported {name} schema; use a matching migration")
    names = db.list_collection_names()
    for collection, spec in definition.items():
        if collection in names and db[collection].find_one({"$nor": [spec["validator"]]}):
            raise ValueError(f"Invalid existing data in {collection}; migration stopped")
    for collection, spec in definition.items():
        options = {
            "validator": spec["validator"],
            "validationLevel": "strict",
            "validationAction": "error",
        }
        if collection in names:
            db.command("collMod", collection, **options)
        else:
            db.create_collection(collection, **options)
        for expected in spec["indexes"]:
            db[collection].create_index(
                expected["key"],
                name=index_name(expected),
                **{k: v for k, v in expected.items() if k != "key"},
            )
    db.schema_migrations.update_one(
        {"_id": name},
        {
            "$setOnInsert": {
                "version": 1,
                "checksum": digest(definition),
                "applied_at": datetime.now(UTC),
            }
        },
        upsert=True,
    )
    check_module(db, name, definition)


def initialize_schema(db):
    check_replica_set(db)
    with migration_lease(db):
        initialize_accounts(db)
        companion_schema.initialize_schema(db)
        for name, definition in MODULES.items():
            initialize_module(db, name, definition)
        _seed_units(db)
    check_schema(db)


def check_schema(db):
    check_accounts(db)
    companion_schema.check_schema(db)
    for name, definition in MODULES.items():
        check_module(db, name, definition)
