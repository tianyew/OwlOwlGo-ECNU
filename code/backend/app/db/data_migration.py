"""Explicit history imports. Sources are read-only; conflicts never overwrite target data."""

import json
from copy import deepcopy
from pathlib import Path

from sqlalchemy import text

from app.db.mongo import transaction
from app.db.repositories.learning import JsonLearningRepository
from app.db.repositories.mongo_learning import MongoLearningRepository
from app.db.schema import digest
from app.schemas.retrieval import KnowledgeDocument


class ImportPreview(Exception):
    def __init__(self, report):
        self.report = report


def canonical_user(db, user_id, session=None):
    """Honor explicitly approved identity merges when replaying historical imports."""
    visited = set()
    while user_id not in visited:
        visited.add(user_id)
        receipt = db.migration_receipts.find_one(
            {"_id": f"account-merge:{user_id}"},
            session=session,
        )
        if receipt is None:
            return user_id
        user_id = receipt["target_user_id"]
    raise ValueError("Cyclic account merge mapping")


def learning_source(path: Path):
    # Use the same legacy upgrade rules as the running JSON adapter, on copies only.
    raw = json.loads(path.read_text(encoding="utf-8"))
    if raw.get("schema_version") != 1 or not isinstance(raw.get("progress"), dict):
        raise ValueError("Unsupported learning JSON")
    records = deepcopy(raw["progress"])
    for user_id, record in records.items():
        if not user_id or not isinstance(record, dict) or type(record.get("revision")) is not int:
            raise ValueError("Invalid learner identity or revision")
        record["state"].setdefault("onboarding_complete", record["state"].get("stage") == "plan")
        JsonLearningRepository.migrate(record)
        JsonLearningRepository.normalize(record)
    return records


def import_learning(db, path: Path, *, dry_run=False):
    records = learning_source(path)
    repo = MongoLearningRepository(db)

    def write(session):
        added = unchanged = orphaned = 0
        for user_id, record in records.items():
            user_id = canonical_user(db, user_id, session)
            if not db.users.find_one({"_id": user_id}, {"_id": 1}, session=session):
                # Preserve unmapped historical IDs; follow only explicitly approved aliases.
                orphaned += 1
            existing = db.learning_progress.find_one({"_id": user_id}, session=session)
            if existing:
                if repo._load(user_id, session) != record:
                    raise ValueError("Learning data conflict; target was not overwritten")
                unchanged += 1
            else:
                repo._persist(user_id, record, {}, session)
                added += 1
        report = {
            "added": added,
            "unchanged": unchanged,
            "orphaned_users": orphaned,
            "users": len(records),
            "source_checksum": digest(records),
        }
        if dry_run:
            raise ImportPreview(report)
        db.migration_receipts.replace_one(
            {"_id": f"learning:{digest(records)}"},
            {"_id": f"learning:{digest(records)}", **report},
            upsert=True,
            session=session,
        )
        return report

    try:
        return transaction(db, write)
    except ImportPreview as preview:
        return preview.report


def verify_learning(db, path: Path):
    records = learning_source(path)
    repo = MongoLearningRepository(db)
    for user_id, expected in records.items():
        if repo.get(canonical_user(db, user_id)) != expected:
            raise ValueError("Learning verification failed; target differs from source")
    return {"verified_users": len(records), "source_checksum": digest(records)}


def read_postgres_knowledge(engine):
    # A single repeatable-read, read-only snapshot covers metadata AND all chunks.
    with engine.connect().execution_options(isolation_level="REPEATABLE READ") as connection:
        with connection.begin():
            connection.execute(text("SET TRANSACTION READ ONLY"))
            documents = list(
                connection.execute(
                    text(
                        "SELECT document_id, content_version, fingerprint, embedding_key, spec "
                        "FROM rag_documents ORDER BY document_id"
                    )
                ).mappings()
            )
            rows = list(
                connection.execute(
                    text(
                        "SELECT chunk_id, document_id, ordinal, content, embedding::text AS vector "
                        "FROM rag_chunks ORDER BY document_id, ordinal"
                    )
                ).mappings()
            )
    chunks = {}
    for row in rows:
        chunks.setdefault(row["document_id"], []).append(dict(row))
    return [(dict(doc), chunks.get(doc["document_id"], [])) for doc in documents]


def import_knowledge(engine, repository, *, dry_run=False):
    from app.integrations.embedding.client import validate_vectors

    source = read_postgres_knowledge(engine)
    prepared = []
    for doc, rows in source:
        if not rows or [r["ordinal"] for r in rows] != list(range(len(rows))):
            raise ValueError("Invalid source chunk sequence")
        document = KnowledgeDocument(text="Imported chunks retain original text", **doc["spec"])
        if (
            document.document_id != doc["document_id"]
            or document.content_version != doc["content_version"]
        ):
            raise ValueError("Source metadata/version mismatch")
        expected_ids = [
            f"{document.document_id}:v{document.content_version}:{i}" for i in range(len(rows))
        ]
        if [r["chunk_id"] for r in rows] != expected_ids:
            raise ValueError("Source chunk identity mismatch")
        vectors = validate_vectors(
            [json.loads(row["vector"]) for row in rows], len(rows), repository.dimensions
        )
        old = repository.db.rag_documents.find_one({"_id": document.document_id})
        if old and (
            old.get("fingerprint") != doc["fingerprint"]
            or old.get("embedding_key") != doc["embedding_key"]
            or old.get("content_version") != doc["content_version"]
            or old["deleted"]
        ):
            raise ValueError("Knowledge target conflict; not overwritten")
        prepared.append((document, doc, rows, vectors))
    if not dry_run:
        for document, doc, rows, vectors in prepared:
            repository.replace(
                document,
                doc["fingerprint"],
                doc["embedding_key"],
                [row["content"] for row in rows],
                vectors,
            )
            verify_knowledge_document(repository, doc, rows, vectors)
    return {
        "documents": len(source),
        "chunks": sum(len(rows) for _, rows in source),
        "dry_run": dry_run,
    }


def verify_knowledge_document(repository, doc, rows, vectors):
    target = repository.db.rag_documents.find_one({"_id": doc["document_id"]})
    if (
        not target
        or target["deleted"]
        or target["spec"] != doc["spec"]
        or target["fingerprint"] != doc["fingerprint"]
        or target["embedding_key"] != doc["embedding_key"]
    ):
        raise ValueError("Knowledge metadata verification failed")
    actual = list(
        repository.db.rag_chunks.find(
            {"document_id": doc["document_id"], "generation": target["generation"]},
        ).sort("ordinal", 1)
    )
    if len(actual) != len(rows) or any(
        saved["chunk_id"] != old["chunk_id"]
        or saved["text"] != old["content"]
        or saved["embedding"] != vector
        for saved, old, vector in zip(actual, rows, vectors, strict=True)
    ):
        raise ValueError("Knowledge chunk/vector verification failed")
