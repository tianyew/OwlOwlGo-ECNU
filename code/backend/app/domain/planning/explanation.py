"""Program-owned plan copy; model text may only decorate verified IDs."""

import json
import re

from app.domain.planning.unit_policy import POLICY_VERSION

PROMPT_VERSION = "plan-explain-v1"
_UNMEASURED_CLAIMS = ("听力", "口语", "听说", "写作", "汉字笔顺", "发音")


def rule_explanation(plan: dict, diagnosis: dict | None) -> dict:
    evidence_ids = [diagnosis["diagnosis_id"]] if diagnosis else []
    score = diagnosis.get("score") if diagnosis else None
    score_text = (
        f"前测 {score} 分仅说明拼音声调文字辨识。" if score is not None else "尚未引用正式诊断。"
    )
    summary = (
        f"根据每天 {plan['daily_minutes']} 分钟和目标「{plan['goal']}」，"
        f"按已审核课程的先修顺序排课。{score_text}模型不能改课程或时长。"
    )
    unit_reasons = [
        {
            "unit_id": unit["unit_id"],
            "text": unit["reason"],
            "evidence_ids": evidence_ids,
        }
        for unit in plan["units"]
        if not unit.get("already_completed")
    ]
    change_reasons = [
        {"change_id": item["change_id"], "text": item["text"]}
        for item in plan.get("diff") or []
    ]
    return {
        "status": "fallback",
        "source": "rule",
        "summary": summary,
        "unit_reasons": unit_reasons,
        "change_reasons": change_reasons,
        "model": None,
        "prompt_version": PROMPT_VERSION,
        "policy_version": POLICY_VERSION,
    }


def explanation_prompt() -> str:
    return (
        "你是汉语学习规划说明助手。只根据给定 JSON 写说明，禁止编造课程、"
        "禁止修改顺序和分钟数，禁止对未出现在 evidence 中的技能下判断。"
        "输出 JSON：summary, unit_reasons[{unit_id,text,evidence_ids}], "
        "change_reasons[{change_id,text}]。"
    )


def parse_model_explanation(raw: str, plan: dict, diagnosis: dict | None) -> dict:
    data = json.loads(raw)
    legal_units = {unit["unit_id"] for unit in plan["units"]}
    legal_evidence = {diagnosis["diagnosis_id"]} if diagnosis else set()
    legal_changes = {item["change_id"] for item in plan.get("diff") or []}
    summary = data.get("summary")
    if not isinstance(summary, str) or not summary.strip():
        raise ValueError("missing summary")
    unit_reasons = []
    for item in data.get("unit_reasons") or []:
        unit_id = item.get("unit_id")
        text = item.get("text")
        evidence_ids = item.get("evidence_ids") or []
        if unit_id not in legal_units or not isinstance(text, str):
            raise ValueError("invalid unit reason")
        if any(eid not in legal_evidence for eid in evidence_ids):
            raise ValueError("invalid evidence")
        if _claims_unmeasured(text):
            raise ValueError("unmeasured skill claim")
        unit_reasons.append(
            {"unit_id": unit_id, "text": text.strip(), "evidence_ids": list(evidence_ids)}
        )
    change_reasons = []
    for item in data.get("change_reasons") or []:
        change_id = item.get("change_id")
        text = item.get("text")
        if change_id not in legal_changes or not isinstance(text, str):
            raise ValueError("invalid change reason")
        change_reasons.append({"change_id": change_id, "text": text.strip()})
    if _claims_unmeasured(summary):
        raise ValueError("unmeasured skill claim")
    return {
        "status": "ready",
        "source": "ai",
        "summary": summary.strip(),
        "unit_reasons": unit_reasons,
        "change_reasons": change_reasons,
        "prompt_version": PROMPT_VERSION,
        "policy_version": POLICY_VERSION,
    }


def _claims_unmeasured(text: str) -> bool:
    return any(re.search(term, text) for term in _UNMEASURED_CLAIMS)
