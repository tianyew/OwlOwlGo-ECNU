"""Bounded assistant context and durable, extractive summaries; no semantic inference."""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from app.domain.intervention.guardrails import blocked_chat
from app.services.companion_errors import fail

logger = logging.getLogger(__name__)
POLICY_VERSION = "assistant-memory-v1"
DEFAULTS = {
    "version": 0, "generation": 0, "enabled": False,
    "explanation_language": "zh", "show_pinyin": False, "more_examples": False,
}
PREFERENCE_KEYS = ("explanation_language", "show_pinyin", "more_examples")


def clock():
    value = datetime.now(UTC)
    return value.replace(microsecond=value.microsecond // 1000 * 1000)


def fingerprint(value):
    raw = json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    return hashlib.sha256(raw).hexdigest()


def size(value):
    # UTF-8 bytes are a deliberately conservative proxy for text tokens, not a tokenizer.
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def excerpt(text, budget):
    return text.encode("utf-8")[:budget].decode("utf-8", errors="ignore")


@dataclass(frozen=True)
class MemoryPolicy:
    recent_rounds: int = 6
    max_input_tokens: int = 6000
    summary_tokens: int = 800
    retention_days: int = 30
    worker_seconds: float = 2


class CompanionMemory:
    def __init__(self, repository, structured=None, policy=None):
        self.repo = repository
        self.structured = structured
        self.policy = policy or MemoryPolicy()

    @staticmethod
    def settings_in(tx, user_id):
        return tx.get("companion_memory_settings", {"_id": user_id}) or {
            "_id": user_id, "user_id": user_id, **DEFAULTS,
        }

    def settings(self, user_id, body=None):
        def write(tx):
            current = self.settings_in(tx, user_id)
            if body is not None:
                if body["version"] != current["version"]:
                    fail(409, "memory_settings_conflict", "记忆设置已更新，请重新读取。")
                current.update({k: body[k] for k in ("enabled", *PREFERENCE_KEYS)})
                current.update(version=current["version"] + 1, updated_at=clock())
                tx.put("companion_memory_settings", current)
            return {k: current[k] for k in DEFAULTS}
        return self.repo.run(write)

    def scope(self, session, question, learning_context, settings):
        return {
            "user_id": session["user_id"], "session_id": session["_id"],
            "unit_id": session["unit_id"], "content_version": session["content_version"],
            "question_id": question["id"], "question_version": question["version"],
            "segment": session.get("context_segment", 0),
            "generation": settings["generation"],
            "learning_context": fingerprint(learning_context),
        }

    def events_in(self, tx, scope):
        events = tx.find("companion_events", {
            "user_id": scope["user_id"], "session_id": scope["session_id"],
            "status": "succeeded", "memory_scope": fingerprint(scope),
        }, limit=128)
        cutoff = clock() - timedelta(days=self.policy.retention_days)
        return sorted((e for e in events if e.get("feedback") and e["created_at"] > cutoff),
                      key=lambda e: e["revision"])

    @staticmethod
    def safe(text, safe_text):
        if blocked_chat(text):
            return False
        try:
            safe_text(text)
            return True
        except ValueError:
            return False

    def build(self, session, question, learning_context, safe_text):
        """Read a scoped snapshot; only successful, safe exchanges enter model input."""
        def read(tx):
            settings = self.settings_in(tx, session["user_id"])
            scope = self.scope(session, question, learning_context, settings)
            summary = tx.get("companion_summaries", {"_id": fingerprint(scope)})
            floor = summary.get("forgotten_through", -1) if summary else -1
            rows = [e for e in self.events_in(tx, scope) if e["revision"] > floor]
            active_summary = (summary and summary["status"] == "active"
                              and summary["valid_until"] > clock())
            if active_summary:
                rows = [e for e in rows if e["revision"] > summary["covered_through"]]
            recent = []
            for event in rows[-self.policy.recent_rounds:]:
                text = event.get("message", "") + "\n" + event["feedback"]["text"]
                if self.safe(text, safe_text):
                    recent.append({
                        "event_id": event["event_id"], "action": event["action"],
                        "user_message": event.get("message", ""),
                        "assistant_reply": event["feedback"]["text"],
                    })
            entries = []
            if active_summary:
                recent_ids = {e["event_id"] for e in recent}
                for item in summary["entries"]:
                    # Recheck sources; a summary never upgrades an AI claim to a fact.
                    source = tx.get("companion_events", {
                        "user_id": scope["user_id"], "event_id": item["event_id"],
                        "status": "succeeded", "memory_scope": fingerprint(scope),
                    })
                    if (source and source["revision"] > floor
                            and source["created_at"] > clock() - timedelta(
                                days=self.policy.retention_days)
                            and item["event_id"] not in recent_ids
                            and self.safe(json.dumps(item, ensure_ascii=False), safe_text)):
                        entries.append(item)
            return settings, scope, recent, entries

        settings, scope, recent, entries = self.repo.run(read)
        structured = self.structured_snapshot(session["user_id"], question, safe_text)
        preferences = {k: settings[k] for k in PREFERENCE_KEYS} if settings["enabled"] else {}
        context = {
            "recent_dialogue": recent, "summary": entries,
            "learner": structured, "teaching_preferences": preferences,
        }
        audit = {
            "policy_version": POLICY_VERSION, "scope": scope,
            "settings_version": settings["version"],
            "structured_fingerprint": fingerprint(structured),
        }
        return context, audit

    def structured_snapshot(self, user_id, question, safe_text):
        structured = self.structured(user_id, question) if self.structured else {}
        # Explicit business snapshots are data, including free-text goals.
        text = json.dumps(structured, ensure_ascii=False)
        return structured if self.safe(text, safe_text) else {}

    def bound(self, evidence, prompt):
        """Trim optional inputs first; never truncate the current question or help policy."""
        context = evidence["context"]
        limit = self.policy.max_input_tokens
        while size(evidence) + size(prompt) + 64 > limit:
            if context["summary"]:
                context["summary"].pop(0)
            elif len(context["recent_dialogue"]) > 1:
                context["recent_dialogue"].pop(0)
            elif evidence["retrieved_materials"]:
                evidence["retrieved_materials"].pop()
            elif context["learner"]:
                context["learner"] = {}
            elif context["recent_dialogue"]:
                context["recent_dialogue"].pop()
            else:
                fail(503, "assistant_context_budget", "当前课程内容超过助手上下文预算。")
        return size(evidence) + size(prompt) + 64

    def current_in(self, tx, audit):
        settings = self.settings_in(tx, audit["scope"]["user_id"])
        valid = (settings["version"] == audit["settings_version"]
                 and settings["generation"] == audit["scope"]["generation"])
        if valid:
            # A write fence makes concurrent clear/update conflict with a stale transaction.
            settings.update(updated_at=clock(), write_fence=str(uuid4()))
            tx.put("companion_memory_settings", settings)
        return valid

    def enqueue_in(self, tx, scope, *, keep_rounds=None):
        keep_rounds = self.policy.recent_rounds if keep_rounds is None else keep_rounds
        rows = self.events_in(tx, scope)
        if len(rows) <= keep_rounds:
            return
        key = fingerprint(scope)
        old = tx.get("companion_memory_jobs", {"_id": key})
        target = rows[-keep_rounds - 1]["revision"]
        if old and old["target_revision"] >= target:
            return
        job = old or {
            "_id": key, "user_id": scope["user_id"], "scope": scope,
            "created_at": clock(), "attempts": 0, "status": "pending",
        }
        job.update(target_revision=target)
        if job["status"] != "running":
            job["status"] = "pending"
        tx.put("companion_memory_jobs", job)

    def process_one(self):
        """Lease a durable job. Extraction is deterministic and happens outside transactions."""
        def claim(tx):
            jobs = tx.find("companion_memory_jobs", {"status": "pending"}, oldest=True)
            jobs += [j for j in tx.find("companion_memory_jobs", {"status": "running"},
                                      oldest=True)
                     if j["lease_until"] <= clock()]
            for job in jobs:
                settings = self.settings_in(tx, job["user_id"])
                if settings["generation"] != job["scope"]["generation"]:
                    job.update(status="cancelled")
                    tx.put("companion_memory_jobs", job)
                    continue
                job.update(status="running", token=str(uuid4()),
                           lease_until=clock() + timedelta(seconds=30),
                           attempts=job["attempts"] + 1)
                tx.put("companion_memory_jobs", job)
                old = tx.get("companion_summaries", {"_id": job["_id"]})
                return job, old, self.events_in(tx, job["scope"])
            return None

        claimed = self.repo.run(claim)
        if not claimed:
            return False
        job, old, events = claimed
        floor = old.get("forgotten_through", -1) if old else -1
        previous_entries = (old or {}).get("entries", [])
        if old and old["valid_until"] <= clock():
            previous_entries = []
        entries = {e["event_id"]: e for e in previous_entries}
        for event in events:
            if floor < event["revision"] <= job["target_revision"]:
                entries[event["event_id"]] = {
                    "event_id": event["event_id"], "revision": event["revision"],
                    "action": event["action"], "help_level": event["feedback"]["level"],
                    "user_excerpt": excerpt(event.get("message", ""), 180),
                    "assistant_excerpt": excerpt(event["feedback"]["text"], 240),
                    "kind": "dialogue_excerpt_not_verified_fact",
                }
        entries = sorted(entries.values(), key=lambda e: e["revision"])
        while entries and size(entries) > self.policy.summary_tokens:
            entries.pop(0)

        def finish(tx):
            current = tx.get("companion_memory_jobs", {"_id": job["_id"]})
            settings = self.settings_in(tx, job["user_id"])
            latest = tx.get("companion_summaries", {"_id": job["_id"]})
            if (not current or current["status"] != "running"
                    or current.get("token") != job["token"]):
                return
            if (settings["generation"] != job["scope"]["generation"]
                    or (latest or {}).get("forgotten_through", -1) != floor):
                current.update(status="cancelled")
            else:
                settings.update(updated_at=clock(), write_fence=str(uuid4()))
                tx.put("companion_memory_settings", settings)
                tx.put("companion_summaries", {
                    "_id": job["_id"], "user_id": job["user_id"], "scope": job["scope"],
                    "entries": entries, "status": "active", "forgotten_through": floor,
                    "covered_through": job["target_revision"], "policy_version": POLICY_VERSION,
                    "created_at": (old or {}).get("created_at", clock()), "updated_at": clock(),
                    "valid_until": clock() + timedelta(days=self.policy.retention_days),
                })
                current["status"] = (
                    "pending" if current["target_revision"] > job["target_revision"] else "done"
                )
            tx.put("companion_memory_jobs", current)
        self.repo.run(finish)
        return True

    def run_worker(self, stop):
        while not stop.is_set():
            try:
                self.process_one()
            except Exception:
                # Keep the persistent lease recoverable; never log learner text or DB parameters.
                logger.warning("assistant_summary_worker_unavailable")
                stop.wait(max(30, self.policy.worker_seconds))
                continue
            stop.wait(self.policy.worker_seconds)

    def list(self, user_id, *, include_content=False):
        def read(tx):
            settings = self.settings_in(tx, user_id)
            summaries = tx.find("companion_summaries", {"user_id": user_id, "status": "active"})
            items = [{"id": key, "kind": "preference", "value": settings[key]}
                     for key in PREFERENCE_KEYS if settings[key] != DEFAULTS[key]]
            for row in summaries:
                if (row["scope"]["generation"] == settings["generation"]
                        and row["valid_until"] > clock()):
                    item = {"id": row["_id"], "kind": "summary",
                            "unit_id": row["scope"]["unit_id"],
                            "question_id": row["scope"]["question_id"],
                            "entry_count": len(row["entries"]),
                            "updated_at": row["updated_at"],
                            "valid_until": row["valid_until"]}
                    if include_content:
                        item["entries"] = row["entries"]
                    items.append(item)
            return {"settings": {k: settings[k] for k in DEFAULTS}, "items": items}
        return self.repo.run(read)

    def forget(self, user_id, item_id=None):
        def write(tx):
            settings = self.settings_in(tx, user_id)
            if item_id in PREFERENCE_KEYS:
                settings[item_id] = DEFAULTS[item_id]
            elif item_id is not None:
                row = tx.get("companion_summaries", {"_id": item_id, "user_id": user_id})
                if not row:
                    fail(404, "memory_not_found", "记忆不存在。")
                session = tx.get("companion_sessions", {
                    "_id": row["scope"]["session_id"], "user_id": user_id,
                })
                row.update(entries=[], status="deleted", forgotten_through=session["revision"])
                tx.put("companion_summaries", row)
                job = tx.get("companion_memory_jobs", {"_id": item_id})
                if job:
                    job.update(status="cancelled")
                    tx.put("companion_memory_jobs", job)
            else:
                settings.update({k: DEFAULTS[k] for k in ("enabled", *PREFERENCE_KEYS)})
                settings["generation"] += 1
                # The generation fence prevents rebuilding from retained raw events.
                for name in ("companion_summaries", "companion_memory_jobs"):
                    tx.remove(name, {"user_id": user_id})
            settings.update(version=settings["version"] + 1, updated_at=clock())
            tx.put("companion_memory_settings", settings)
        self.repo.run(write)
        return self.list(user_id)
