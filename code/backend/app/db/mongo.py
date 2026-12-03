"""MongoDB account schema migration and C-group content indexes."""

import hashlib
import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from pymongo import ASCENDING, MongoClient, timeout
from pymongo.database import Database
from pymongo.errors import ConfigurationError, DuplicateKeyError
from pymongo.read_concern import ReadConcern
from pymongo.read_preferences import ReadPreference
from pymongo.write_concern import WriteConcern

from app.core.config import Settings

DEFAULT_DB = "owlowlgo"
UUID_PATTERN = r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"
DIGEST_PATTERN = r"^[0-9a-f]{64}$"
HASH_PATTERN = r"^scrypt\$16384\$8\$1\$[0-9a-f]{32}\$[0-9a-f]{128}$"


def document_schema(properties):
    return {"$jsonSchema": {
        "bsonType": "object", "required": list(properties), "properties": properties,
    }}


VALIDATORS = {
    "users": document_schema({
        "_id": {"bsonType": "string", "pattern": UUID_PATTERN},
        "username": {"bsonType": "string", "pattern": r"^[a-z0-9_]{3,32}$"},
        "display_name": {"bsonType": "string", "minLength": 1, "maxLength": 40,
                         "pattern": r"\S"},
        "password_hash": {"bsonType": "string", "pattern": HASH_PATTERN},
        "created_at": {"bsonType": "date"},
        "schema_version": {"enum": [1]},
    }),
    "sessions": {"$and": [document_schema({
        "_id": {"bsonType": "string", "pattern": DIGEST_PATTERN},
        "user_id": {"bsonType": "string", "pattern": UUID_PATTERN},
        "created_at": {"bsonType": "date"},
        "expires_at": {"bsonType": "date"},
    }), {"$expr": {"$gt": ["$expires_at", "$created_at"]}}]},
    "auth_attempts": document_schema({
        "_id": {"bsonType": "string", "pattern": DIGEST_PATTERN},
        "count": {"bsonType": ["int", "long"], "minimum": 0},
        "expires_at": {"bsonType": "date"},
    }),
}
INDEXES = {
    "users": {"username_unique": {"key": [("username", 1)], "unique": True}},
    "sessions": {
        "session_user": {"key": [("user_id", 1)]},
        "session_expiry": {"key": [("expires_at", 1)], "expireAfterSeconds": 0},
    },
    "auth_attempts": {
        "attempt_expiry": {"key": [("expires_at", 1)], "expireAfterSeconds": 0},
    },
}
SCHEMA_VERSION = 1
SCHEMA_DIGEST = hashlib.sha256(json.dumps(
    {"validators": VALIDATORS, "indexes": INDEXES}, sort_keys=True,
).encode()).hexdigest()


def mongo_client(settings: Settings) -> MongoClient:
    uri = settings.mongodb_uri.get_secret_value()
    if not uri:
        raise ValueError("MongoDB accounts require MONGODB_URI")
    return MongoClient(
        uri, tz_aware=True, tzinfo=UTC, connect=False,
        serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
        connectTimeoutMS=settings.mongodb_timeout_ms,
        timeoutMS=settings.mongodb_timeout_ms,
        appname="owlowlgo", read_preference=ReadPreference.PRIMARY,
        w="majority",
    )


def transaction(db, callback):
    with db.client.start_session() as session:
        return session.with_transaction(
            callback, read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"), read_preference=ReadPreference.PRIMARY,
        )


def check_replica_set(db):
    hello = db.command("hello")
    if not hello.get("setName") or not hello.get("isWritablePrimary"):
        raise RuntimeError("MongoDB accounts require a writable replica set primary")


def check_schema(db):
    check_replica_set(db)
    current = db.schema_migrations.find_one({"_id": "accounts"})
    if not current or current.get("version") != SCHEMA_VERSION or (
        current.get("checksum") != SCHEMA_DIGEST
    ):
        raise RuntimeError("MongoDB schema missing/mismatched; run app.db.mongo_manage init")
    for name, validator in VALIDATORS.items():
        options = db[name].options()
        if options.get("validator") != validator or (
            options.get("validationLevel") != "strict"
            or options.get("validationAction") != "error"
        ):
            raise RuntimeError("MongoDB account validator mismatch; run matching migration")
        indexes = db[name].index_information()
        for index_name, expected in INDEXES[name].items():
            actual = indexes.get(index_name, {})
            if any(actual.get(key) != value for key, value in expected.items()):
                raise RuntimeError("MongoDB account index missing/mismatched; run migration")


def initialize_schema(db):
    # Bound the DDL operation below the lease duration. No application data is dropped.
    with timeout(30):
        check_replica_set(db)
        owner = str(uuid4())
        now = datetime.now(UTC)
        try:
            db.migration_locks.update_one(
                {"_id": "accounts", "expires_at": {"$lte": now}},
                {"$set": {"owner": owner, "expires_at": now + timedelta(minutes=2)}},
                upsert=True,
            )
        except DuplicateKeyError:
            raise RuntimeError("Another account migration is running; retry later") from None
        try:
            current = db.schema_migrations.find_one({"_id": "accounts"})
            if current and (current.get("version") != SCHEMA_VERSION or
                            current.get("checksum") != SCHEMA_DIGEST):
                raise RuntimeError("Unsupported MongoDB account schema; use matching migration")
            names = db.list_collection_names()
            for name, validator in VALIDATORS.items():
                options = {"validator": validator, "validationLevel": "strict",
                           "validationAction": "error"}
                if name not in names:
                    db.create_collection(name, **options)
                else:
                    db.command("collMod", name, **options)
                for index_name, spec in INDEXES[name].items():
                    db[name].create_index(
                        spec["key"], name=index_name,
                        **{k: v for k, v in spec.items() if k != "key"},
                    )
            db.schema_migrations.update_one({"_id": "accounts"}, {"$setOnInsert": {
                "version": SCHEMA_VERSION, "checksum": SCHEMA_DIGEST,
                "applied_at": datetime.now(UTC),
            }}, upsert=True)
            check_schema(db)
        finally:
            db.migration_locks.delete_one({"_id": "accounts", "owner": owner})


def open_content_db(uri: str | None, database_name: str = DEFAULT_DB) -> tuple[object, Database]:
    if uri:
        client: object = MongoClient(uri)
        try:
            database = client.get_default_database()  # type: ignore[union-attr]
            if getattr(database, "name", None) in {None, "test"}:
                database = client[database_name]  # type: ignore[index]
        except ConfigurationError:
            database = client[database_name]  # type: ignore[index]
        return client, database
    import mongomock

    client = mongomock.MongoClient()
    return client, client[DEFAULT_DB]


def ensure_content_indexes(database: Database) -> None:
    database.learning_preferences.create_index("user_id", unique=True)
    database.study_plans.create_index([("user_id", ASCENDING), ("status", ASCENDING)])
    database.study_plans.create_index(
        [("user_id", ASCENDING), ("request_id", ASCENDING), ("fingerprint", ASCENDING)]
    )
    database.study_plans.create_index(
        [("user_id", ASCENDING), ("accept_request_id", ASCENDING)]
    )
    database.content_import_batches.create_index(
        [("user_id", ASCENDING), ("request_id", ASCENDING)], unique=True
    )
    database.content_import_batches.create_index(
        [("user_id", ASCENDING), ("fingerprint", ASCENDING)]
    )
    database.content_review_drafts.create_index("batch_id")
    database.content_questions.create_index(
        [("review_status", ASCENDING), ("published", ASCENDING)]
    )
    database.content_questions.create_index("batch_id")
    database.content_questions.create_index("generation_id")
    database.content_questions.create_index("author_id")
    database.content_generations.create_index(
        [("user_id", ASCENDING), ("request_id", ASCENDING)], unique=True
    )
    database.content_quiz_attempts.create_index(
        [("user_id", ASCENDING), ("quiz_id", ASCENDING), ("status", ASCENDING)]
    )
    database.content_quiz_attempts.create_index(
        [("user_id", ASCENDING), ("request_id", ASCENDING)]
    )
    database.content_units.create_index("topic_id")
    _seed_units(database)


def _seed_units(database: Database) -> None:
    from app.domain.planning.unit_policy import UNITS

    for unit in UNITS.values():
        database.content_units.update_one(
            {"_id": unit.unit_id},
            {
                "$setOnInsert": {
                    "_id": unit.unit_id,
                    "unit_id": unit.unit_id,
                    "topic_id": unit.topic_id,
                    "title": unit.title,
                    "goal": unit.goal,
                    "duration_minutes": unit.duration_minutes,
                    "prerequisite_ids": list(unit.prerequisite_ids),
                    "review_status": "approved",
                    "content_version": unit.content_version,
                    "catalog_order": unit.catalog_order,
                    "schema_version": 1,
                }
            },
            upsert=True,
        )
