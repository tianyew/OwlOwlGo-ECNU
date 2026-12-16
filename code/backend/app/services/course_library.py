"""Read historical snapshots without applying today's plan or generating any content."""

from collections import defaultdict

from app.domain.content.catalog import CONTENT_VERSION
from app.domain.planning.unit_policy import approved_units


def compatible(plan, diagnosis, available):
    if (
        not diagnosis
        or plan["source_versions"]["diagnosis_id"] != diagnosis["diagnosis_id"]
        or plan["source_versions"]["epoch"] != diagnosis["epoch"]
    ):
        return False
    return bool(plan["units"]) and all(
        u["unit_id"] in available
        and u["content_version"] == CONTENT_VERSION
        and u["goal"] == available[u["unit_id"]].goal
        and u["duration_minutes"] == available[u["unit_id"]].duration_minutes
        for u in plan["units"]
    )


def library(app, user_id, diagnosis, submissions=()):
    plans = app.state.plans.editions(user_id)
    if not plans:
        return []
    owned = defaultdict(list)
    scores = {}
    unlinked = set()
    for item in submissions:
        if item.get("kind") != "unit":
            continue
        lesson_id = item.get("lesson_id")
        if not lesson_id:
            unlinked.add(item["quiz_id"])
        elif lesson_id not in scores or item["created_at"] > scores[lesson_id]["created_at"]:
            scores[lesson_id] = item
    inherited = [lid for p in plans for lid in p.get("inherited_lessons", {}).values()]
    rows = {}
    for row in app.state.lessons.inventory(user_id, [p["plan_id"] for p in plans], inherited):
        src = row["source"]
        owned[src["plan_id"], src["unit_id"]].append(row)
        rows[row["_id"]] = row

    available = {}
    result = []
    for plan in plans:
        topic = plan["topic_id"]
        if topic not in available:
            available[topic] = {u.unit_id: u for u in approved_units(topic, app.state.content_db)}
        units = []
        for unit in plan["units"]:
            uid = unit["unit_id"]
            versions = owned[plan["plan_id"], uid].copy()
            original = plan.get("inherited_lessons", {}).get(uid)
            if original in rows:
                versions.append(rows[original])
            selected = plan.get("lesson_ids", {}).get(uid)
            # Older saved lessons predate explicit selections. Never pick an unaccepted preview.
            if not selected:
                selected = next(
                    (
                        v["_id"]
                        for v in versions
                        if not v["source"].get("replaces")
                        and v["source"]["diagnosis_id"] == plan["source_versions"]["diagnosis_id"]
                        and v["source"]["content_version"] == unit["content_version"]
                    ),
                    None,
                )
            units.append(
                {
                    "unit_id": uid,
                    "title": unit["title"],
                    "lesson_id": selected,
                    "unlinked_results": "unit-" + uid in unlinked,
                    "versions": [
                        {
                            "lesson_id": v["_id"],
                            "generated_at": v["updated_at"].isoformat(),
                            "last_score": scores.get(v["_id"], {}).get("score"),
                        }
                        for v in versions
                    ],
                }
            )
        result.append(
            {
                "plan_id": plan["plan_id"],
                "topic_id": topic,
                "goal": plan["goal"],
                "daily_minutes": plan["daily_minutes"],
                "edition": plan.get("edition", plan["version"]),
                "version": plan["version"],
                "active": plan["status"] == "accepted",
                "accepted_at": plan["accepted_at"],
                "last_unit_id": plan.get("last_unit_id"),
                "self_reported_level": plan.get("self_reported_level", "unknown"),
                "compatible": compatible(plan, diagnosis, available[topic]),
                "units": units,
            }
        )
    return result


def reusable_lessons(app, user_id, candidate, diagnosis):
    # Moving an unchanged lesson to another day does not invalidate its teaching material.
    selected = {}
    for plan in library(app, user_id, diagnosis):
        if (
            not plan["compatible"]
            or plan["topic_id"] != candidate["topic_id"]
            or plan["goal"] != candidate["goal"]
            or plan["self_reported_level"] != candidate["self_reported_level"]
        ):
            continue
        for unit in plan["units"]:
            if unit["lesson_id"]:
                selected.setdefault(unit["unit_id"], unit["lesson_id"])
    return {
        u["unit_id"]: selected[u["unit_id"]] for u in candidate["units"] if u["unit_id"] in selected
    }
