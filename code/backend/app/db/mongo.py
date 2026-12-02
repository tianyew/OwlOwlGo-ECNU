"""MongoDB handle for C-group collections. No foreign keys; queries filter in code."""

from pymongo import ASCENDING, MongoClient
from pymongo.database import Database

DEFAULT_DB = "owlowlgo"


def open_content_db(uri: str | None) -> tuple[object, Database]:
    if uri:
        client: object = MongoClient(uri)
        database = client.get_default_database()  # type: ignore[union-attr]
        if getattr(database, "name", None) in {None, "test"}:
            database = client[DEFAULT_DB]  # type: ignore[index]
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
