"""Bounded, course-filtered RAG at the assistant's generation boundary."""

from sqlalchemy.exc import SQLAlchemyError

from app.db.vector_index import KnowledgeStorageUnavailable
from app.domain.content.catalog import CATALOG
from app.domain.intervention.guardrails import blocked_chat, contains_credential
from app.integrations.embedding.client import EmbeddingUnavailable
from app.schemas.retrieval import RetrievalQuery

POLICY_VERSION = "assistant-rag-v1"


def retrieve_materials(service, session, question, action, message, safe_text):
    audit = {
        "status": "disabled",
        "policy_version": POLICY_VERSION,
        "hits": [],
        "embedding_key": None,
        "reason": "not_enabled",
    }
    if service is None:
        return audit
    topic = next(
        (
            topic["id"]
            for topic in CATALOG["topics"]
            if any(unit["id"] == session["unit_id"] for unit in topic["units"])
        ),
        None,
    )
    if topic is None:
        return {**audit, "status": "unavailable", "reason": "unknown_course"}
    lesson = session["lesson"]
    query = " ".join(
        [
            lesson["title"],
            lesson["goal"],
            *question["knowledge_points"],
            message if action == "chat" else "句型讲解与情境表达",
        ]
    )[-2000:]
    request = RetrievalQuery(
        query=query,
        filters={"direction_id": topic, "language": "zh"},
        top_k=3,
        max_context_chars=2400,
        min_score=0.35,
    )
    try:
        result = service.search(request)
    except (EmbeddingUnavailable, KnowledgeStorageUnavailable, SQLAlchemyError, ValueError):
        return {**audit, "status": "unavailable", "reason": "retrieval_failed"}
    hits = []
    for hit in result.hits:
        material = hit.model_dump()
        text = "\n".join(material[key] for key in ("title", "text", "source", "license"))
        if contains_credential(text) or blocked_chat(text):
            continue
        try:
            safe_text(text)
        except ValueError:
            continue
        hits.append(material)
    return {
        **audit,
        "status": "matched" if hits else "filtered" if result.hits else "empty",
        "reason": None if hits else "unsafe_for_current_help" if result.hits else "no_hits",
        "embedding_key": result.embedding_key,
        "hits": hits,
        "query": request.model_dump(),
    }


def feedback_retrieval(value, audit, source):
    """Map model citations to actual safe hits; never trust model-authored URLs or metadata."""
    status = audit["status"]
    if source != "ai":
        return {
            "status": "not_used" if status == "matched" else status,
            "reason": "model_fallback",
            "sources": [],
        }
    ids = value.get("source_ids", [])
    if audit["hits"] and "source_ids" not in value:
        raise ValueError("Missing source selection")
    if (
        not isinstance(ids, list)
        or len(ids) > 3
        or any(not isinstance(item, str) for item in ids)
        or len(set(ids)) != len(ids)
    ):
        raise ValueError("Invalid citations")
    allowed = {hit["chunk_id"]: hit for hit in audit["hits"]}
    if any(item not in allowed for item in ids):
        raise ValueError("Unknown citation")
    return {
        "status": "used" if ids else "not_used" if status == "matched" else status,
        "reason": audit["reason"],
        "sources": [
            {
                key: allowed[item][key]
                for key in (
                    "chunk_id",
                    "document_id",
                    "title",
                    "source",
                    "license",
                    "content_version",
                    "score",
                )
            }
            for item in ids
        ],
    }
