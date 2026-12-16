"""Trusted operator CLI for MongoDB Vector Search and read-only pgvector imports."""

import argparse
import json
import os
from pathlib import Path

from pydantic import ValidationError
from pymongo.errors import PyMongoError
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.data_migration import import_knowledge
from app.db.mongo import mongo_client
from app.db.repositories.knowledge import DocumentConflict
from app.db.repositories.mongo_knowledge import MongoKnowledgeRepository
from app.db.schema import check_schema, initialize_schema
from app.db.session import database_engine
from app.db.vector_index import check_vector_index, initialize_vector_index
from app.integrations.embedding.client import (
    CompatibleEmbedder,
    EmbeddingUnavailable,
    local_endpoint,
)
from app.schemas.retrieval import KnowledgeDocument, RetrievalQuery
from app.services.retrieval import IngestionService, RetrievalService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser(
        "init", help="Initialize collections and wait for the versioned vector index"
    )
    commands.add_parser("check", help="Read-only schema and vector index readiness check")
    reembed = commands.add_parser(
        "reembed", help="Preview the approved public teaching chunks needing new embeddings"
    )
    reembed.add_argument(
        "--apply", action="store_true", help="Send pending text to the configured model and publish"
    )
    commands.add_parser(
        "embedding-check",
        help="Test configured embedding without a database or changing documents",
    )
    legacy = commands.add_parser(
        "import-postgres", help="Copy and verify existing vectors unchanged"
    )
    legacy.add_argument("--dry-run", action="store_true")
    ingest = commands.add_parser("ingest", help="Import a KnowledgeDocument JSON object")
    ingest.add_argument("path", type=Path)
    ingest.add_argument("--text-file", type=Path)
    search = commands.add_parser("search", help="Search public approved teaching material")
    search.add_argument("query")
    delete = commands.add_parser("delete", help="Immediately revoke document visibility")
    delete.add_argument("document_id")
    args = parser.parse_args()
    client = engine = None
    try:
        settings = Settings()
        if args.command == "embedding-check":
            vectors = CompatibleEmbedder(settings).embed(["两个第三声连在一起怎么读？"])
            print(
                json.dumps(
                    {
                        "status": "ready",
                        "model": settings.rag_embedding_model,
                        "dimensions": len(vectors[0]),
                        "loopback_proxy_bypassed": local_endpoint(
                            settings.rag_embedding_request_url
                        ),
                        "environment_overrides": [
                            name
                            for name in (
                                "RAG_EMBEDDING_BASE_URL",
                                "RAG_EMBEDDING_MODEL",
                                "RAG_EMBEDDING_DIMENSIONS",
                                "RAG_EMBEDDING_API_KEY",
                                "RAG_EMBEDDING_REVISION",
                            )
                            if name in os.environ
                        ],
                    },
                    ensure_ascii=False,
                )
            )
            return
        client = mongo_client(settings)
        db = client[settings.mongodb_database]
        repo = MongoKnowledgeRepository(
            db,
            settings.rag_vector_index,
            settings.rag_embedding_dimensions,
            settings.rag_publication_timeout,
        )
        if args.command == "init":
            initialize_schema(db)
            initialize_vector_index(
                db, settings.rag_vector_index, settings.rag_embedding_dimensions
            )
            print("MongoDB RAG collections and Vector Search index ready.")
            return
        check_schema(db)
        if args.command == "reembed":
            if settings.rag_backend != "mongodb":
                parser.exit(1, "Re-embedding requires RAG_BACKEND=mongodb.\n")
            embedder = CompatibleEmbedder(settings)
            if args.apply:
                embedder.embed(["HSK 三级词汇"])
                initialize_vector_index(db, settings.rag_vector_index, embedder.dimensions)
            print(json.dumps(repo.reembed_public(embedder, apply=args.apply)))
            return
        check_vector_index(db, settings.rag_vector_index, settings.rag_embedding_dimensions)
        if args.command == "check":
            print("MongoDB RAG schema and vector index verified.")
        elif args.command == "import-postgres":
            url = settings.database_url.get_secret_value()
            if not url:
                raise ValueError("Set DATABASE_URL to the read-only migration source")
            engine = database_engine(url)
            print(json.dumps(import_knowledge(engine, repo, dry_run=args.dry_run)))
        elif args.command == "delete":
            print(json.dumps({"deleted": repo.delete(args.document_id)}))
        elif args.command == "ingest":
            payload = json.loads(args.path.read_text(encoding="utf-8"))
            if args.text_file:
                payload["text"] = args.text_file.read_text(encoding="utf-8")
            document = KnowledgeDocument.model_validate(payload)
            ids = IngestionService(repo, CompatibleEmbedder(settings)).ingest(document)
            print(json.dumps({"document_id": document.document_id, "chunk_ids": ids}))
        else:
            result = RetrievalService(repo, CompatibleEmbedder(settings)).search(
                RetrievalQuery(query=args.query),
            )
            print(result.model_dump_json(indent=2))
    except ValidationError:
        parser.exit(1, "Invalid document/query fields; see the RAG contract.\n")
    except (PyMongoError, SQLAlchemyError, RuntimeError):
        parser.exit(
            1, "Knowledge storage/index unavailable; check configuration and run init/check.\n"
        )
    except EmbeddingUnavailable as exc:
        parser.exit(1, f"Embedding unavailable [{exc.reason}]: {exc}\n")
    except DocumentConflict:
        parser.exit(
            1, "Document version conflict; changed content requires a newer content_version.\n"
        )
    except OSError:
        parser.exit(1, "Cannot read the input file; check the path and file permissions.\n")
    except ValueError:
        parser.exit(1, "Invalid input or configuration; source unchanged.\n")
    finally:
        if client is not None:
            client.close()
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    main()
