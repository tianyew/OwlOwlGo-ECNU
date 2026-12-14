"""Versioned Vector Search index management; creation and readiness are explicit."""

from time import monotonic, sleep

from pymongo.operations import SearchIndexModel

from app.db.schema import digest

FILTERS = (
    "document_id",
    "generation",
    "embedding_key",
    "spec.review_status",
    "spec.visibility",
    "spec.answer_visibility",
    "spec.language",
    "spec.difficulty",
    "spec.direction_ids",
    "spec.knowledge_point_ids",
)


class KnowledgeStorageUnavailable(RuntimeError):
    pass


def definition(dimensions):
    return {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": dimensions,
                "similarity": "cosine",
            },
            *[{"type": "filter", "path": key} for key in FILTERS],
        ]
    }


def index_state(db, name, dimensions):
    rows = list(db.rag_chunks.list_search_indexes(name=name))
    if not rows:
        return False
    row = rows[0]
    if row.get("latestDefinition") != definition(dimensions):
        raise KnowledgeStorageUnavailable("Vector index definition mismatch; use a new index name")
    if row.get("status") == "FAILED":
        raise KnowledgeStorageUnavailable("Vector index build failed")
    return row.get("queryable") is True and row.get("status") == "READY"


def check_vector_index(db, name, dimensions):
    if not index_state(db, name, dimensions):
        raise KnowledgeStorageUnavailable("Vector index not ready; run knowledge_cli init")


def initialize_vector_index(db, name, dimensions, wait_seconds=60):
    expected = definition(dimensions)
    rows = list(db.rag_chunks.list_search_indexes(name=name))
    if not rows:
        db.rag_chunks.create_search_index(
            SearchIndexModel(
                definition=expected,
                name=name,
                type="vectorSearch",
            )
        )
    deadline = monotonic() + wait_seconds
    while not index_state(db, name, dimensions):
        if monotonic() >= deadline:
            raise KnowledgeStorageUnavailable(
                "Vector index creation pending; rerun init/check later"
            )
        sleep(0.5)
    db.schema_migrations.update_one(
        {"_id": f"vector:{name}"},
        {"$set": {"version": 1, "checksum": digest(expected), "dimensions": dimensions}},
        upsert=True,
    )
