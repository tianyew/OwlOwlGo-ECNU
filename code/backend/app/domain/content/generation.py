"""AI candidate questions. Drafts only; review still required. No memory/RAG."""

import json

from app.domain.content.bank_rules import MAX_GENERATION_COUNT
from app.domain.content.import_validation import REGISTERED

PROMPT_VERSION = "question-gen-v1"


def generation_prompt() -> str:
    return (
        "你是汉语教学内容助手。只根据给定大纲等级、技能和考点生成候选选择题。"
        "返回 JSON 对象 {candidates:[{prompt,options,answer,explanation,"
        "syllabus_reference,knowledge_points}]}。"
        "options 至少两项字符串，answer 为正确项下标整数。"
        "不要声称这是正式 HSK 真题，不要使用用户记忆或外部检索。"
    )


def validate_request(body: dict) -> None:
    standard = REGISTERED.get(body["standard_id"])
    if standard is None:
        raise ValueError("不是已登记的大纲版本。")
    if body["level"] not in standard["levels"]:
        raise ValueError("等级不在已登记范围内。")
    if body["skill"] not in standard["skills"]:
        raise ValueError("技能不在已登记范围内。")
    if body["question_type"] not in standard["question_types"]:
        raise ValueError("题型不在已登记范围内。")
    if body["count"] < 1 or body["count"] > MAX_GENERATION_COUNT:
        raise ValueError(f"本批数量须为 1 到 {MAX_GENERATION_COUNT}。")


def fallback_candidates(body: dict) -> list[dict]:
    points = "、".join(body.get("knowledge_points") or ["待补考点"])
    reference = (body.get("syllabus_references") or ["待补大纲依据"])[0]
    items = []
    for index in range(body["count"]):
        items.append(
            {
                "prompt": f"【候选草稿 {index + 1}】围绕「{points}」，哪一句更符合当前练习？",
                "options": ["符合场景的表达", "询问价格", "自我介绍"],
                "answer": 0,
                "explanation": "规则模板回退草稿，须人工审核后才能发布。",
                "syllabus_reference": reference,
                "knowledge_points": points,
            }
        )
    return items


def parse_candidates(raw: str, requested: int) -> list[dict]:
    payload = json.loads(raw)
    rows = payload.get("candidates") if isinstance(payload, dict) else payload
    if not isinstance(rows, list):
        raise ValueError("模型未返回候选列表。")
    parsed = []
    for row in rows[:requested]:
        options = row.get("options")
        answer = row.get("answer")
        prompt = str(row.get("prompt") or "").strip()
        explanation = str(row.get("explanation") or "").strip()
        if not prompt or not explanation or not isinstance(options, list) or len(options) < 2:
            continue
        if type(answer) is not int or not 0 <= answer < len(options):
            continue
        parsed.append(
            {
                "prompt": prompt,
                "options": [str(item) for item in options],
                "answer": answer,
                "explanation": explanation,
                "syllabus_reference": str(row.get("syllabus_reference") or "").strip(),
                "knowledge_points": str(row.get("knowledge_points") or "").strip(),
            }
        )
    if not parsed:
        raise ValueError("模型候选均未通过格式校验。")
    return parsed
