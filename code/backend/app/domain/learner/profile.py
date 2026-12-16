"""Replayable evidence summaries; repeated questions do not create new coverage."""

from datetime import UTC, datetime

from app.domain.intervention.guardrails import blocked_chat
from app.domain.learner.points import point_for

DIMENSIONS = {
    "phonetics": "拼音与声调",
    "vocabulary": "词汇与句式",
    "reading": "功能性阅读",
    "information": "非连续性文本信息处理",
    "poetry": "古诗理解",
    "classical": "文言文理解",
    "writing": "书面表达与修改",
}
BLOOM = {
    "remember": "记忆",
    "understand": "理解",
    "apply": "应用",
    "analyze": "分析",
    "evaluate": "评价",
    "create": "创造",
}
PROFILE_VERSION = "first-evidence-v1"


def statistics(items: list[dict]) -> dict:
    unique = {}
    latest = {}
    for item in items:
        source = item["source_question_id"]
        unique.setdefault(source, item)
        latest[source] = item
    count = len(unique)
    correct = sum(item["is_correct"] for item in unique.values())
    latest_correct = sum(item["is_correct"] for item in latest.values())
    return {
        "score": round(correct / count * 100, 1) if count else None,
        "latest_score": round(latest_correct / count * 100, 1) if count else None,
        "evidence_count": count,
        "correct": correct,
        "latest_correct": latest_correct,
        "attempt_count": len(items),
        "repeat_count": len(items) - count,
        "evidence_status": "unmeasured"
        if not count
        else "insufficient"
        if count < 2
        else "emerging"
        if count < 5
        else "stable",
        "confidence": min(1, count / 5),
        "source_question_ids": list(unique),
    }


def formal_records(submissions: dict) -> list[dict]:
    return sorted(
        (r for r in submissions.values()
         if r.get("provenance") != "legacy_answers"
         and r.get("kind") in {"assessment", "unit", "posttest"}),
        key=lambda r: r.get("created_at") or "",
    )


def latest_by_source(records: list[dict]) -> dict:
    return {
        item["source_question_id"]: (record, item)
        for record in records
        for item in record["items"]
    }


def latest_wrong(submissions: dict, quizzes: dict, *, targeted: bool = False,
                 variants=None) -> dict:
    units = {
        (quiz["topic"], question["source_question_id"]): quiz_id.removeprefix("unit-")
        for quiz_id, quiz in quizzes.items() if quiz["kind"] == "unit"
        for question in quiz["questions"]
    }
    latest = latest_by_source(formal_records(submissions))
    practices = {(v["submission_id"], v["source_question_id"]): v
                 for v in (variants or {}).values()}
    wrong = sorted(source for source, (_, item) in latest.items() if not item["is_correct"])
    wrong.sort(key=lambda source: latest[source][0].get("created_at") or "", reverse=True)
    cells = {}
    if targeted:
        for _, item in latest.values():
            key = (item.get("dimension"), item.get("bloom"))
            cells.setdefault(key, []).append(item)
        cells = {key: statistics(items) for key, items in cells.items() if len(items) >= 2}

        def priority(source):
            item = latest[source][1]
            cell = cells.get((item.get("dimension"), item.get("bloom")))
            return cell["latest_score"] if cell else 101

        wrong.sort(key=priority)
        wrong.sort(key=lambda source: bool(practices.get(
            (latest[source][0]["submission_id"], source), {}
        ).get("result", {}).get("is_correct")))
    items = []
    for source in wrong[:10]:
        result, item = latest[source]
        cell = cells.get((item.get("dimension"), item.get("bloom")))
        reason = "最近一次正式作答仍答错。"
        if cell:
            dimension = DIMENSIONS.get(item.get("dimension"), "综合能力")
            bloom = BLOOM.get(item.get("bloom"), "综合应用")
            reason = (
                f"优先巩固「{dimension} × {bloom}」："
                f"该格最近答对 {cell['latest_correct']} / {cell['evidence_count']} 道不同题。"
            )
        elif targeted:
            reason = "该能力格的独立题目较少，按最近一次答错推荐。"
        variant = practices.get((result["submission_id"], source))
        items.append({
            **item,
            "submission_id": result["submission_id"],
            "quiz_id": result["quiz_id"],
            "topic_id": result["topic"],
            "unit_id": (result["quiz_id"].removeprefix("unit-") if result["kind"] == "unit"
                        else units.get((result["topic"], source))),
            "reason": reason,
            "last_submitted_at": result.get("created_at"),
            "point": point_for(result, item),
            "practice_available": True,
            "variant_status": ("answered" if variant.get("result") else "ready")
            if variant else "missing",
        })
    return {
        "policy_version": "profile-review-v1" if targeted else "latest-wrong-v1",
        "generated_at": datetime.now(UTC).isoformat(),
        "items": items,
    }


def point_statistics(records, variants=None):
    groups = {}
    for record in records:
        for item in record["items"]:
            point = point_for(record, item)
            group = groups.setdefault(point["point_id"], {
                **point, "items": [], "practice_count": 0, "practice_correct": 0,
            })
            group["items"].append(item)
            group["last_answered"] = record.get("created_at")
    for variant in (variants or {}).values():
        group = groups.get(variant["point_id"])
        if group and variant.get("result"):
            group["practice_count"] += 1
            group["practice_correct"] += int(variant["result"]["is_correct"])
    for group in groups.values():
        group.update(statistics(group.pop("items")))
    return sorted(groups.values(), key=lambda g: (g["latest_score"], -g["evidence_count"]))


def weak_points(record, topic):
    points = point_statistics(formal_records(record["submissions"]), record.get("variants"))
    return [
        {k: p[k] for k in ("name", "evidence_count", "latest_correct",
                           "practice_count", "practice_correct")}
        for p in points if p["topic_id"] == topic and p["latest_score"] < 70
        and len(p["name"]) <= 160 and not blocked_chat(p["name"])
    ][:3]


def build_profile(submissions: dict, variants=None) -> dict:
    records = formal_records(submissions)
    items = [item for record in records for item in record["items"]]
    matrix = [
        {
            "dimension": dimension,
            "name": name,
            "cells": [
                {
                    "bloom": bloom,
                    "name": bloom_name,
                    **statistics(
                        [
                            item
                            for item in items
                            if item.get("dimension") == dimension and item.get("bloom") == bloom
                        ]
                    ),
                }
                for bloom, bloom_name in BLOOM.items()
            ],
            **statistics([item for item in items if item.get("dimension") == dimension]),
        }
        for dimension, name in DIMENSIONS.items()
    ]
    categories = [
        {"name": category, **statistics([item for item in items if item["category"] == category])}
        for category in dict.fromkeys(item["category"] for item in items)
    ]
    knowledge = point_statistics(records, variants)
    weak = list(dict.fromkeys(item["name"] for item in knowledge if item["latest_score"] < 70))
    return {
        "policy_version": PROFILE_VERSION,
        "matrix": matrix,
        "knowledge_points": knowledge,
        "category_scores": categories,
        "submission_count": len(records),
        "has_review_items": any(
            not item["is_correct"] for _, item in latest_by_source(records).values()
        ),
        **statistics(items),
        "focus_areas": weak,
        "next_steps": [f"复习“{name}”的错题，再用不同例句练习。" for name in weak[:3]]
        or ["继续学习新的单元，补充不同题目的作答证据。"],
        "scope": (
            "分数为不同题目首次记录的正确率；最近练习表现另列。"
            "重复题和后测中的同题变序不增加证据覆盖。"
            "当前为文字选择题，证据数量充分不等于已掌握，不评定实际听说、书写或汉语等级。"
        ),
    }
