"""content_questions, generations, quiz attempts. IDs are UUID strings; no DBRefs."""

import hashlib
import json
from copy import deepcopy
from datetime import UTC, datetime
from uuid import uuid4

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.core.errors import ApiError
from app.domain.content.bank_rules import (
    MACHINE_TYPES,
    matches_blueprint,
    public_quiz_questions,
    publishable,
    question_from_row,
    quiz_item,
    registered_gap_keys,
    staff_view,
)
from app.domain.content.catalog import CONTENT_VERSION, get_quiz, validate_quiz_answers
from app.domain.content.generation import (
    PROMPT_VERSION,
    fallback_candidates,
    generation_prompt,
    parse_candidates,
    validate_request,
)
from app.integrations.llm.deepseek import AnalysisUnavailable, DeepSeekClient


def _public(doc: dict | None) -> dict | None:
    if doc is None:
        return None
    payload = deepcopy(doc)
    payload["id"] = payload.get("id") or payload.get("_id")
    payload.pop("_id", None)
    return payload


class QuestionRepository:
    def __init__(self, database: Database):
        self._questions = database.content_questions
        self._generations = database.content_generations
        self._attempts = database.content_quiz_attempts
        self._reviews = database.content_review_events

    def insert_import_rows(self, rows: list[dict], user_id: str, batch_id: str) -> int:
        existing = self._questions.count_documents({"batch_id": batch_id})
        if existing:
            return existing
        now = datetime.now(UTC).isoformat()
        for row in rows:
            question_id = str(uuid4())
            record = {
                "_id": question_id,
                "id": question_id,
                **question_from_row(
                    row, author_id=user_id, source_kind="csv_import", batch_id=batch_id
                ),
                "review_status": "pending",
                "published": False,
                "created_at": now,
                "updated_at": now,
            }
            self._questions.insert_one(record)
        return len(rows)

    def list_questions(self, filters: dict, *, skip: int = 0, limit: int = 50) -> list[dict]:
        query: dict = {}
        for key in ("review_status", "standard_id", "level", "skill", "question_type", "batch_id"):
            if filters.get(key):
                query[key] = filters[key]
        if filters.get("source_kind"):
            query["source_kind"] = filters["source_kind"]
        if filters.get("published") is True:
            query["published"] = True
        elif filters.get("published") is False:
            query["published"] = False
        cursor = self._questions.find(query).skip(skip).limit(limit)
        return [staff_view(_public(item)) for item in cursor]

    def get(self, question_id: str) -> dict | None:
        return _public(self._questions.find_one({"_id": question_id}))

    def review(
        self, question_id: str, reviewer_id: str, action: str, comment: str, expected_version: int
    ) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if doc["author_id"] == reviewer_id:
            raise ApiError(403, "不能审核自己提交的题目。", "self_review")
        if doc.get("version") != expected_version:
            raise ApiError(409, "题目版本已变化，请重新加载。", "version_conflict")
        if doc["review_status"] not in {"pending"}:
            raise ApiError(409, "只有待审核题目可以审核。", "invalid_status")
        if action not in {"approve", "return"}:
            raise ApiError(422, "审核结论无效。", "invalid_action")
        if action == "return" and not comment.strip():
            raise ApiError(422, "退回修改时请填写原因。", "comment_required")
        status = "approved" if action == "approve" else "returned"
        now = datetime.now(UTC).isoformat()
        self._questions.update_one(
            {"_id": question_id},
            {
                "$set": {
                    "review_status": status,
                    "reviewer_id": reviewer_id,
                    "review_comment": comment.strip(),
                    "reviewed_at": now,
                    "updated_at": now,
                }
            },
        )
        self._reviews.insert_one(
            {
                "_id": str(uuid4()),
                "question_id": question_id,
                "version": expected_version,
                "reviewer_id": reviewer_id,
                "action": action,
                "comment": comment.strip(),
                "created_at": now,
            }
        )
        return self.get(question_id)

    def publish(self, question_id: str, publisher_id: str) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if doc["review_status"] != "approved":
            raise ApiError(422, "未审核通过的题目不能发布。", "not_approved")
        if not publishable(doc):
            raise ApiError(422, "题目或素材不完整，不能发布。", "not_publishable")
        if doc.get("published"):
            return doc
        now = datetime.now(UTC).isoformat()
        self._questions.update_one(
            {"_id": question_id},
            {
                "$set": {
                    "published": True,
                    "publisher_id": publisher_id,
                    "published_at": now,
                    "updated_at": now,
                }
            },
        )
        return self.get(question_id)

    def disable(self, question_id: str, actor_id: str, reason: str) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if not reason.strip():
            raise ApiError(422, "停用题目时请填写原因。", "reason_required")
        now = datetime.now(UTC).isoformat()
        self._questions.update_one(
            {"_id": question_id},
            {
                "$set": {
                    "published": False,
                    "review_status": "disabled",
                    "disabled_by": actor_id,
                    "disable_reason": reason.strip(),
                    "disabled_at": now,
                    "updated_at": now,
                }
            },
        )
        self._pause_attempts(question_id, reason.strip())
        return self.get(question_id)

    def patch(self, question_id: str, author_id: str, expected_version: int, fields: dict) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if doc["author_id"] != author_id:
            raise ApiError(403, "只能修改本人的未发布题目。", "forbidden")
        if doc.get("published") or doc["review_status"] not in {"draft", "pending", "returned"}:
            raise ApiError(409, "已发布或已停用的题目不能原地修改。", "not_editable")
        if doc.get("version") != expected_version:
            raise ApiError(409, "题目版本已变化，请重新加载。", "version_conflict")
        allowed = {
            "prompt",
            "options",
            "answer",
            "explanation",
            "syllabus_reference",
            "knowledge_points",
            "audio_path",
            "image_paths",
        }
        updates = {key: fields[key] for key in allowed if key in fields}
        updates["version"] = expected_version + 1
        updates["updated_at"] = datetime.now(UTC).isoformat()
        if doc["review_status"] == "returned":
            updates["review_status"] = "pending"
        self._questions.update_one({"_id": question_id}, {"$set": updates})
        return self.get(question_id)

    def submit_review(self, question_id: str, author_id: str, expected_version: int) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if doc["author_id"] != author_id:
            raise ApiError(403, "只能送审本人的候选题。", "forbidden")
        if doc.get("version") != expected_version:
            raise ApiError(409, "题目版本已变化，请重新加载。", "version_conflict")
        if doc["review_status"] not in {"draft", "returned"}:
            raise ApiError(409, "当前状态不能送审。", "invalid_status")
        if not publishable({**doc, "review_status": "pending"}):
            raise ApiError(422, "格式或素材未通过，不能送审。", "not_ready")
        now = datetime.now(UTC).isoformat()
        self._questions.update_one(
            {"_id": question_id},
            {"$set": {"review_status": "pending", "updated_at": now}},
        )
        return self.get(question_id)

    def discard(self, question_id: str, author_id: str) -> dict:
        doc = self.get(question_id)
        if doc is None:
            raise ApiError(404, "未找到该题目。", "question_not_found")
        if doc["author_id"] != author_id:
            raise ApiError(403, "只能丢弃本人尚未送审的草稿。", "forbidden")
        if doc["review_status"] != "draft":
            raise ApiError(409, "待审或已发布内容请走退回/停用。", "not_draft")
        now = datetime.now(UTC).isoformat()
        self._questions.update_one(
            {"_id": question_id},
            {"$set": {"review_status": "discarded", "updated_at": now, "published": False}},
        )
        return self.get(question_id)

    def coverage(self) -> dict:
        published = list(self._questions.find({"published": True, "review_status": "approved"}))
        pending = self._questions.count_documents({"review_status": "pending"})
        drafts = self._questions.count_documents({"review_status": "draft"})
        disabled = self._questions.count_documents({"review_status": "disabled"})
        by_level: dict[str, int] = {}
        by_skill: dict[str, int] = {}
        by_topic: dict[str, int] = {}
        by_type: dict[str, int] = {}
        seen = set()
        for doc in published:
            key = (doc.get("external_id"), doc.get("prompt"))
            if key in seen:
                continue
            seen.add(key)
            by_level[doc.get("level") or ""] = by_level.get(doc.get("level") or "", 0) + 1
            by_skill[doc.get("skill") or ""] = by_skill.get(doc.get("skill") or "", 0) + 1
            kind = doc.get("question_type") or ""
            by_type[kind] = by_type.get(kind, 0) + 1
            for topic in doc.get("topic_ids") or []:
                by_topic[topic] = by_topic.get(topic, 0) + 1
        cells = {}
        for standard_id, level, skill in registered_gap_keys():
            count = sum(
                1
                for doc in published
                if doc.get("standard_id") == standard_id
                and doc.get("level") == level
                and doc.get("skill") == skill
            )
            cells[f"{standard_id}/{level}/{skill}"] = count
        gaps = [key for key, count in cells.items() if count == 0]
        return {
            "published_count": len(seen),
            "pending_count": pending,
            "draft_count": drafts,
            "disabled_count": disabled,
            "by_level": by_level,
            "by_skill": by_skill,
            "by_topic": by_topic,
            "by_type": by_type,
            "cells": cells,
            "gaps": gaps,
            "note": "团队尚未确定覆盖目标，本统计不能当作题库内容完成签收。",
        }

    def create_generation(self, user_id: str, body: dict, settings) -> dict:
        validate_request(body)
        fingerprint = _generation_fingerprint(body)
        existing = _public(
            self._generations.find_one({"user_id": user_id, "request_id": body["request_id"]})
        )
        if existing:
            if existing.get("fingerprint") != fingerprint:
                raise ApiError(409, "同一请求不能更换生成条件。", "request_conflict")
            return self.get_generation(existing["id"])
        generation_id = str(uuid4())
        now = datetime.now(UTC).isoformat()
        record = {
            "_id": generation_id,
            "id": generation_id,
            "user_id": user_id,
            "request_id": body["request_id"],
            "fingerprint": fingerprint,
            "status": "running",
            "requested_count": body["count"],
            "constraints": {
                key: body[key]
                for key in (
                    "standard_id",
                    "level",
                    "skill",
                    "question_type",
                    "knowledge_points",
                    "syllabus_references",
                    "topic_ids",
                    "unit_ids",
                    "count",
                )
                if key in body
            },
            "prompt_version": PROMPT_VERSION,
            "created_at": now,
            "schema_version": 1,
        }
        self._generations.insert_one(record)
        try:
            raw = DeepSeekClient(settings).complete(
                generation_prompt(),
                {**record["constraints"], "prompt_version": PROMPT_VERSION},
                max_tokens=900,
            )
            candidates = parse_candidates(raw, body["count"])
            model_name = settings.deepseek_model
            status = "completed" if len(candidates) == body["count"] else "partial"
        except (AnalysisUnavailable, ValueError, TypeError, KeyError):
            candidates = fallback_candidates(body)
            model_name = "rule-fallback"
            status = "completed"
        items = []
        for index, candidate in enumerate(candidates):
            question_id = str(uuid4())
            row = {
                "external_id": f"ai-{generation_id[:8]}-{index + 1}",
                "version": 1,
                "standard_id": body["standard_id"],
                "level": body["level"],
                "skill": body["skill"],
                "question_type": body["question_type"],
                "syllabus_reference": candidate.get("syllabus_reference")
                or (body.get("syllabus_references") or [""])[0],
                "knowledge_points": candidate.get("knowledge_points")
                or ",".join(body.get("knowledge_points") or []),
                "prompt": candidate["prompt"],
                "options": candidate["options"],
                "answer": candidate["answer"],
                "explanation": candidate["explanation"],
                "source": "ai_generated",
                "usage_basis": "ai_draft",
                "author": user_id,
                "topic_ids": body.get("topic_ids") or [],
                "unit_ids": body.get("unit_ids") or [],
                "allowed_uses": ["unit"],
            }
            stored = {
                "_id": question_id,
                "id": question_id,
                **question_from_row(
                    row,
                    author_id=user_id,
                    source_kind="ai_generated",
                    generation_id=generation_id,
                ),
                "review_status": "draft",
                "published": False,
                "created_at": now,
                "updated_at": now,
            }
            self._questions.insert_one(stored)
            items.append(_public(stored))
        self._generations.update_one(
            {"_id": generation_id},
            {
                "$set": {
                    "status": status,
                    "generated_count": len(items),
                    "valid_count": len(items),
                    "model": model_name,
                    "candidate_ids": [item["id"] for item in items],
                    "updated_at": datetime.now(UTC).isoformat(),
                }
            },
        )
        return self.get_generation(generation_id)

    def get_generation(self, generation_id: str, user_id: str | None = None) -> dict:
        query = {"_id": generation_id}
        if user_id:
            query["user_id"] = user_id
        doc = _public(self._generations.find_one(query))
        if doc is None:
            raise ApiError(404, "未找到该生成批次。", "generation_not_found")
        candidates = [
            staff_view(item)
            for item in self._questions.find({"generation_id": generation_id})
        ]
        return {
            "generation_id": doc["id"],
            "status": doc["status"],
            "requested_count": doc["requested_count"],
            "generated_count": doc.get("generated_count", 0),
            "valid_count": doc.get("valid_count", 0),
            "model": doc.get("model"),
            "prompt_version": doc.get("prompt_version"),
            "constraints": doc.get("constraints") or {},
            "candidates": [
                {
                    "candidate_id": item["id"],
                    "version": item.get("version", 1),
                    "question": item,
                    "validation_errors": [],
                    "review_status": item["review_status"],
                }
                for item in candidates
            ],
            "failure_reason": doc.get("failure_reason"),
        }

    def start_attempt(self, user_id: str, quiz_id: str, request_id: str, count: int | None) -> dict:
        existing = _public(
            self._attempts.find_one(
                {"user_id": user_id, "request_id": request_id, "lesson_id": None}
            )
        )
        if existing:
            return self.public_attempt(existing)
        active = _public(
            self._attempts.find_one(
                {"user_id": user_id, "quiz_id": quiz_id, "status": "active", "lesson_id": None}
            )
        )
        if active:
            if count and active.get("blueprint", {}).get("count") != count:
                raise ApiError(409, "已有未完成测验，不能更换题量。", "attempt_active")
            return self.public_attempt(active)
        quiz = get_quiz(quiz_id)
        blueprint = _blueprint(quiz, count)
        selected = self._select_published(blueprint)
        if not selected:
            raise ApiError(422, "已发布题库不足，不能组这份测验。", "bank_insufficient")
        attempt_id = str(uuid4())
        now = datetime.now(UTC).isoformat()
        record = {
            "_id": attempt_id,
            "id": attempt_id,
            "user_id": user_id,
            "quiz_id": quiz_id,
            "request_id": request_id,
            "status": "active",
            "kind": quiz["kind"],
            "topic": quiz["topic"],
            "unit_index": quiz["unit_index"],
            "title": quiz["title"],
            "blueprint": blueprint,
            "questions": [quiz_item(item) for item in selected],
            "content_version": CONTENT_VERSION,
            "created_at": now,
            "draft": None,
            "schema_version": 1,
        }
        self._attempts.insert_one(record)
        return self.public_attempt(_public(record))

    def get_attempt(self, attempt_id: str, user_id: str) -> dict:
        doc = _public(self._attempts.find_one({"_id": attempt_id, "user_id": user_id}))
        if doc is None:
            raise ApiError(404, "未找到该测验实例。", "attempt_not_found")
        return self.public_attempt(doc)

    def save_draft(self, attempt_id: str, user_id: str, draft: dict) -> dict:
        doc = _public(self._attempts.find_one({"_id": attempt_id, "user_id": user_id}))
        if doc is None:
            raise ApiError(404, "未找到该测验实例。", "attempt_not_found")
        if doc["status"] != "active" and not (
            doc.get("lesson_id") and doc["status"] == "submitted"
        ):
            raise ApiError(409, "只能给进行中的测验保存草稿。", "not_active")
        try:
            choices = {item["question_id"]: item["selected_index"] for item in draft["answers"]}
            if len(choices) != len(draft["answers"]) or draft["current"] >= len(doc["questions"]):
                raise ValueError
            validate_quiz_answers(doc["questions"], choices, complete=False)
        except (KeyError, ValueError, TypeError):
            raise ApiError(422, "草稿与当前试卷不匹配。", "invalid_draft") from None
        self._attempts.update_one(
            {"_id": attempt_id, "user_id": user_id, "status": doc["status"]},
            {"$set": {"draft": draft, "updated_at": datetime.now(UTC).isoformat()}},
        )
        return self.get_attempt(attempt_id, user_id)

    def save_lesson_paper(self, key, user_id, quiz, lesson_id, questions, audit):
        # Concurrent first loads must return the same persisted paper, including option order.
        doc = {
            "_id": key, "id": key, "user_id": user_id, "quiz_id": quiz["id"],
            "lesson_id": lesson_id, "request_id": key, "status": "active",
            **{k: quiz[k] for k in ("kind", "topic", "unit_index", "title")},
            "generation": audit, "questions": questions, "content_version": CONTENT_VERSION,
            "created_at": datetime.now(UTC).isoformat(), "draft": None, "schema_version": 1,
        }
        try:
            self._attempts.insert_one(doc)
        except DuplicateKeyError:
            existing = self.snapshot_for(user_id, quiz["id"], lesson_id)
            if existing is None:
                raise
            return existing
        return _public(doc)

    def snapshot_for(self, user_id: str, quiz_id: str, lesson_id=None) -> dict | None:
        doc = _public(
            self._attempts.find_one(
                {"user_id": user_id, "quiz_id": quiz_id, "lesson_id": lesson_id},
                sort=[("created_at", -1)],
            )
        )
        return doc

    def learner_unit_quiz(self, user_id: str, quiz: dict) -> dict | None:
        existing = self.snapshot_for(user_id, quiz["id"])
        if existing and existing["status"] in {"active", "submitted", "paused"}:
            return {
                "questions": public_quiz_questions(existing["questions"]),
                "attempt_id": existing["id"],
                "status": existing["status"],
                "pause_reason": existing.get("pause_reason"),
                "draft": existing.get("draft"),
            }
        blueprint = _blueprint(quiz, None)
        matching = self._matching(blueprint)
        if not matching:
            return None
        if len(matching) < blueprint["count"]:
            raise ApiError(422, "已发布题库不足，不能用目录题凑卷。", "bank_insufficient")
        started = self.start_attempt(user_id, quiz["id"], f"auto-{quiz['id']}-{user_id[:8]}", None)
        return {
            "questions": started["questions"],
            "attempt_id": started["id"],
            "status": started["status"],
            "pause_reason": None,
            "draft": started.get("draft"),
        }

    def mark_submitted(self, user_id: str, quiz_id: str, result: dict, lesson_id=None) -> None:
        doc = self.snapshot_for(user_id, quiz_id, lesson_id)
        if doc is None or (doc["status"] == "submitted" and not lesson_id):
            return
        self._attempts.update_one(
            {"_id": doc["id"]},
            {
                "$set": {
                    "status": "submitted",
                    "draft": None,
                    "result": result,
                    "updated_at": datetime.now(UTC).isoformat(),
                }
            },
        )

    def frozen_quiz(self, user_id: str, quiz_id: str, lesson_id=None) -> dict | None:
        doc = self.snapshot_for(user_id, quiz_id, lesson_id)
        if doc is None:
            return None
        return {
            "id": doc["quiz_id"],
            "kind": doc["kind"],
            "topic": doc["topic"],
            "unit_index": doc["unit_index"],
            "questions": doc["questions"],
            "content_version": doc.get("content_version", CONTENT_VERSION),
            "status": doc["status"],
            "pause_reason": doc.get("pause_reason"),
            "attempt_id": doc["id"],
            "lesson_id": doc.get("lesson_id"),
            "question_source": doc.get("generation", {}).get("source", "published_bank"),
        }

    def public_attempt(self, doc: dict) -> dict:
        return {
            "id": doc["id"],
            "lesson_id": doc.get("lesson_id"),
            "quiz_id": doc["quiz_id"],
            "status": doc["status"],
            "kind": doc["kind"],
            "topic": doc["topic"],
            "unit_index": doc["unit_index"],
            "title": doc.get("title"),
            "content_version": doc.get("content_version", CONTENT_VERSION),
            "blueprint": doc.get("blueprint"),
            "questions": public_quiz_questions(doc["questions"]),
            "total": len(doc["questions"]),
            "draft": doc.get("draft"),
            "pause_reason": doc.get("pause_reason"),
            "created_at": doc.get("created_at"),
            "result": doc.get("result"),
        }

    def _select_published(self, blueprint: dict) -> list[dict]:
        matching = self._matching(blueprint)
        if len(matching) < blueprint["count"]:
            return []
        return matching[: blueprint["count"]]

    def _matching(self, blueprint: dict) -> list[dict]:
        published = [
            _public(item)
            for item in self._questions.find({"published": True, "review_status": "approved"})
        ]
        matching = [item for item in published if matches_blueprint(item, blueprint)]
        matching.sort(key=lambda item: item["id"])
        return matching

    def _pause_attempts(self, question_id: str, reason: str) -> None:
        now = datetime.now(UTC).isoformat()
        for attempt in self._attempts.find({"status": "active"}):
            frozen = attempt.get("questions", [])
            ids = {item.get("id") or item.get("source_question_id") for item in frozen}
            if question_id not in ids:
                continue
            self._attempts.update_one(
                {"_id": attempt["_id"]},
                {
                    "$set": {
                        "status": "paused",
                        "pause_reason": f"题目已停用：{reason}",
                        "updated_at": now,
                    }
                },
            )


def _blueprint(quiz: dict, count: int | None) -> dict:
    unit_id = None
    if quiz["kind"] == "unit" and quiz.get("topic") is not None:
        if quiz.get("unit_index") is not None:
            unit_id = f"{quiz['topic']}-{quiz['unit_index']}"
    default = len(quiz.get("questions") or []) or 2
    return {
        "quiz_id": quiz["id"],
        "kind": quiz["kind"],
        "topic": quiz.get("topic"),
        "unit_id": unit_id,
        "unit_index": quiz.get("unit_index"),
        "count": count or default,
        "allowed_uses": ["unit"] if quiz["kind"] == "unit" else [quiz["kind"]],
        "question_types": sorted(MACHINE_TYPES),
    }


def _generation_fingerprint(body: dict) -> str:
    payload = {
        key: body.get(key)
        for key in (
            "standard_id",
            "level",
            "skill",
            "question_type",
            "knowledge_points",
            "syllabus_references",
            "topic_ids",
            "unit_ids",
            "count",
        )
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
