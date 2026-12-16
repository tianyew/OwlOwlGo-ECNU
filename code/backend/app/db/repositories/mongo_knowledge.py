"""MongoDB Vector Search with staged publication and authoritative visibility checks."""

from datetime import UTC, datetime
from functools import wraps
from time import monotonic, sleep
from uuid import NAMESPACE_URL, uuid4, uuid5

from pymongo.errors import DuplicateKeyError, PyMongoError

from app.db.mongo import transaction
from app.db.repositories.knowledge import DocumentConflict
from app.db.vector_index import KnowledgeStorageUnavailable, check_vector_index
from app.integrations.embedding.client import validate_vectors
from app.schemas.retrieval import KnowledgeDocument, RetrievalHit


def storage_errors(method):
    @wraps(method)
    def wrapped(*args, **kwargs):
        try:
            return method(*args, **kwargs)
        except PyMongoError:
            raise KnowledgeStorageUnavailable("Knowledge storage unavailable") from None

    return wrapped


def visible(spec, filters):
    if any(
        spec.get(key) != value
        for key, value in {
            "review_status": "approved",
            "visibility": "public",
            "answer_visibility": "teaching",
        }.items()
    ):
        return False
    for name in ("language", "difficulty"):
        value = getattr(filters, name)
        if value is not None and spec.get(name) != value:
            return False
    for name, field in (
        ("direction_id", "direction_ids"),
        ("knowledge_point_id", "knowledge_point_ids"),
    ):
        value = getattr(filters, name)
        if value is not None and value not in spec.get(field, []):
            return False
    return True


def check_version(old, version, fingerprint):
    if old and old.get("content_version", 0) > version:
        raise DocumentConflict("Cannot replace a newer document version")
    if old and old.get("content_version") == version and old.get("fingerprint") != fingerprint:
        raise DocumentConflict("Changed content/metadata requires a new version")


class MongoKnowledgeRepository:
    def __init__(self, database, index_name, dimensions, publication_timeout=20):
        self.db, self.index_name, self.dimensions = database, index_name, dimensions
        self.publication_timeout = publication_timeout

    def _query(self, vector, filters, limit):
        return list(
            self.db.rag_chunks.aggregate(
                [
                    {
                        "$vectorSearch": {
                            "index": self.index_name,
                            "path": "embedding",
                            "queryVector": vector,
                            "exact": True,
                            "filter": filters,
                            "limit": limit,
                        }
                    },
                    {"$set": {"score": {"$meta": "vectorSearchScore"}}},
                    {"$project": {"embedding": 0}},
                ]
            )
        )

    def _wait_generation(self, generation, vector, count):
        deadline = monotonic() + self.publication_timeout
        while True:
            rows = self._query(vector, {"generation": generation}, count)
            if len(rows) == count:
                return
            if monotonic() >= deadline:
                raise KnowledgeStorageUnavailable("New knowledge generation is not indexed yet")
            sleep(0.25)

    def _public_sources(self, target_key):
        # Reuse the approved chunk boundaries, including the custom HSK segmentation.
        docs = self.db.rag_documents.find({
            "deleted": False,
            "spec.review_status": "approved",
            "spec.visibility": "public",
            "spec.answer_visibility": "teaching",
            "embedding_key": {"$ne": target_key},
        }).sort("_id", 1)
        for doc in docs:
            rows = list(self.db.rag_chunks.find(
                {"document_id": doc["_id"], "generation": doc["generation"]},
                {"embedding": 0},
            ).sort("ordinal", 1))
            if not rows or any(
                row["ordinal"] != i or not row["text"].strip()
                or row["embedding_key"] != doc["embedding_key"]
                or row["spec"] != doc["spec"]
                for i, row in enumerate(rows)
            ):
                raise ValueError("Inconsistent knowledge source")
            yield doc, rows

    @storage_errors
    def reembed_public(self, embedder, *, apply=False):
        sources = list(self._public_sources(embedder.key))
        totals = {"documents": len(sources), "chunks": sum(len(r) for _, r in sources),
                  "apply": apply}
        if not apply or not sources:
            return totals
        check_vector_index(self.db, self.index_name, self.dimensions)
        staged = []
        for doc, rows in sources:
            if self.db.rag_documents.find_one({"_id": doc["_id"]}) != doc:
                raise DocumentConflict("Source changed during migration")
            # A retry can reuse complete but unpublished generations without another API call.
            generation = uuid5(NAMESPACE_URL, f"{doc['generation']}:{embedder.key}").hex
            target = [
                {**row, "_id": f"{generation}:{i}", "generation": generation,
                 "embedding_key": embedder.key}
                for i, row in enumerate(rows)
            ]
            saved = list(self.db.rag_chunks.find({"generation": generation}).sort("ordinal", 1))
            vectors = [row.pop("embedding") for row in saved]
            if saved != target[:len(saved)]:
                raise DocumentConflict("Staged chunks do not match source")
            pending = target[len(saved):]
            if pending:
                vectors.extend(embedder.embed([row["text"] for row in pending]))
            validate_vectors(vectors, len(rows), self.dimensions)
            if pending:
                self.db.rag_chunks.insert_many([
                    {**row, "embedding": vector}
                    for row, vector in zip(pending, vectors[len(saved):], strict=True)
                ])
            self._wait_generation(generation, vectors[0], len(rows))
            staged.append((doc, generation))

        # Publish together only after *every* generation is searchable. No API calls
        # inside the transaction. A concurrent edit or deletion aborts the entire switch.
        def publish(session):
            for doc, generation in staged:
                result = self.db.rag_documents.update_one(
                    {"_id": doc["_id"], "revision": doc["revision"], "deleted": False,
                     "generation": doc["generation"], "embedding_key": doc["embedding_key"]},
                    {"$set": {"generation": generation, "embedding_key": embedder.key,
                              "updated_at": datetime.now(UTC)}, "$inc": {"revision": 1}},
                    session=session,
                )
                if result.matched_count != 1:
                    raise DocumentConflict("Source changed during migration")

        transaction(self.db, publish)
        return totals

    @storage_errors
    def replace(self, document: KnowledgeDocument, fingerprint, embedding_key, chunks, vectors):
        vectors = validate_vectors(vectors, len(chunks), self.dimensions)
        if not chunks:
            raise ValueError("A document must have at least one chunk")
        check_vector_index(self.db, self.index_name, self.dimensions)
        ids = [
            f"{document.document_id}:v{document.content_version}:{i}" for i in range(len(chunks))
        ]
        old = self.db.rag_documents.find_one({"_id": document.document_id})
        check_version(old, document.content_version, fingerprint)
        if (
            old
            and not old["deleted"]
            and old.get("fingerprint") == fingerprint
            and old.get("embedding_key") == embedding_key
        ):
            return ids
        generation = uuid4().hex
        spec = document.model_dump(exclude={"text"})
        rows = [
            {
                "_id": f"{generation}:{i}",
                "chunk_id": ids[i],
                "document_id": document.document_id,
                "generation": generation,
                "ordinal": i,
                "embedding_key": embedding_key,
                "embedding": vector,
                "text": chunk,
                "spec": spec,
            }
            for i, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
        ]
        self.db.rag_chunks.insert_many(rows)
        # No transaction/lock is held while mongot catches up. Old generations are
        # retained for backup/recovery and filtered using the authoritative pointer.
        self._wait_generation(generation, vectors[0], len(rows))

        def publish(session):
            current = self.db.rag_documents.find_one({"_id": document.document_id}, session=session)
            check_version(current, document.content_version, fingerprint)
            if current != old:
                if (
                    current
                    and not current["deleted"]
                    and current.get("fingerprint") == fingerprint
                    and current.get("embedding_key") == embedding_key
                ):
                    return ids
                raise DocumentConflict(
                    "Document changed while indexing; retry with current version"
                )
            self.db.rag_documents.replace_one(
                {"_id": document.document_id},
                {
                    "_id": document.document_id,
                    "revision": (old or {}).get("revision", 0) + 1,
                    "deleted": False,
                    "generation": generation,
                    "spec": spec,
                    "content_version": document.content_version,
                    "fingerprint": fingerprint,
                    "embedding_key": embedding_key,
                    "updated_at": datetime.now(UTC),
                },
                upsert=True,
                session=session,
            )
            return ids

        try:
            return transaction(self.db, publish)
        except DuplicateKeyError:
            # Concurrent first publication must be rechecked, never overwrite it.
            return transaction(self.db, publish)

    @storage_errors
    def delete(self, document_id):
        # A tombstone prevents an in-flight publisher from resurrecting a deleted document.
        def remove(session):
            old = self.db.rag_documents.find_one({"_id": document_id}, session=session)
            self.db.rag_documents.replace_one(
                {"_id": document_id},
                {
                    **(old or {}),
                    "_id": document_id,
                    "deleted": True,
                    "revision": (old or {}).get("revision", 0) + 1,
                    "updated_at": datetime.now(UTC),
                },
                upsert=True,
                session=session,
            )
            return bool(old and not old["deleted"])

        return transaction(self.db, remove)

    @storage_errors
    def search(self, vector, embedding_key, filters, limit):
        validate_vectors([vector], 1, self.dimensions)
        check_vector_index(self.db, self.index_name, self.dimensions)
        query = {
            "embedding_key": embedding_key,
            "spec.review_status": "approved",
            "spec.visibility": "public",
            "spec.answer_visibility": "teaching",
        }
        for name, path in (
            ("document_id", "document_id"),
            ("language", "spec.language"),
            ("difficulty", "spec.difficulty"),
            ("direction_id", "spec.direction_ids"),
            ("knowledge_point_id", "spec.knowledge_point_ids"),
        ):
            value = getattr(filters, name)
            if value is not None:
                query[path] = value
        rows = self._query(vector, query, min(limit * 10, 100))
        docs = {
            doc["_id"]: doc
            for doc in self.db.rag_documents.find(
                {"_id": {"$in": list({row["document_id"] for row in rows})}},
            )
        }
        hits = []
        for row in rows:
            doc = docs.get(row["document_id"])
            if (
                not doc
                or doc["deleted"]
                or doc.get("generation") != row["generation"]
                or doc.get("embedding_key") != embedding_key
                or not visible(doc["spec"], filters)
            ):
                continue
            hits.append(
                RetrievalHit(
                    chunk_id=row["chunk_id"],
                    document_id=row["document_id"],
                    text=row["text"],
                    score=max(-1.0, min(1.0, 2 * row["score"] - 1)),
                    **{
                        key: doc["spec"][key]
                        for key in ("title", "source", "license", "content_version")
                    },
                )
            )
        hits.sort(key=lambda hit: (-hit.score, hit.chunk_id))
        return hits[:limit]
