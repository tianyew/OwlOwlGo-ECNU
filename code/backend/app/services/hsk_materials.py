"""Shared selection of reviewed, level-appropriate HSK teaching material."""

import logging
import re

from sqlalchemy.exc import SQLAlchemyError

from app.db.vector_index import KnowledgeStorageUnavailable
from app.domain.intervention.guardrails import blocked_chat
from app.integrations.embedding.client import EmbeddingUnavailable
from app.schemas.retrieval import RetrievalQuery

logger = logging.getLogger(__name__)


def target_level(reading, reported):
    level = (
        reading["level"]
        if reading
        else {
            "beginner": 1,
            "basic": 2,
            "intermediate": 3,
        }.get(reported, 1)
    )
    return max(1, min(6, level))


def materials(service, evidence):
    level = evidence["difficulty"]
    query = f"HSK {level}级 {evidence['title']} {evidence['objective']} " + " ".join(
        evidence["vocabulary"]
    )
    hits = []
    for tag, suffix in (("hsk_task", "交际任务"), ("hsk_grammar", evidence["grammar"][:120])):
        response = service.search(
            RetrievalQuery(
                query=f"{query} {suffix}"[:2000],
                filters={"knowledge_point_id": tag, "difficulty": level, "language": "zh"},
                top_k=2,
                min_score=0.32,
                max_context_chars=1700,
            )
        )
        for hit in response.hits:
            if (
                hit.score >= 0.32
                and hit.text.strip()
                and not blocked_chat(hit.text)
                and hit.chunk_id not in {h.chunk_id for h in hits}
            ):
                hits.append(hit)
    return hits


def lesson_materials(service, payload):
    base = payload["base_unit"]
    reading = payload["diagnosis"]["evidence"].get("reading")
    level = target_level(reading, payload["self_reported_level"])
    if not service:
        return [], "disabled", level
    evidence = {
        "title": base["title"],
        "objective": base["goal"],
        "difficulty": level,
        "vocabulary": [
            word.split()[0] for word in re.split("[；;]", base["words"]) if word.strip()
        ],
        "grammar": base["grammar"],
    }
    try:
        hits = materials(service, evidence)
    except (EmbeddingUnavailable, KnowledgeStorageUnavailable, SQLAlchemyError, ValueError):
        logger.warning("Lesson retrieval unavailable unit=%s", base["id"])
        return [], "unavailable", level
    return hits, "matched" if hits else "empty", level


def citation(hit):
    return {
        "chunk_id": hit.chunk_id,
        "document_id": hit.document_id,
        "title": hit.title,
        "version": hit.content_version,
        "page": hit.text.splitlines()[0][:80],
    }
