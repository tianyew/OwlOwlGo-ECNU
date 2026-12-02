"""Build local post-test forms from the enriched reading bank."""

import hashlib
import json
import re
from pathlib import Path

OPTION = re.compile(r"(?<![A-Za-z0-9])([A-D])[.．、]\s*")
DIMENSIONS = {
    "multimodal_information_literacy": "information",
    "functional_reading": "reading",
    "poetry_comprehension": "poetry",
    "classical_chinese_comprehension": "classical",
    "written_language_use": "writing",
}
BLOOM = {"remember", "understand", "apply", "analyze", "evaluate", "create"}


def parse_question(passage: dict, question: dict) -> dict | None:
    if question.get("question_type") != "single_choice":
        return None
    raw = question["prompt"].strip()
    matches = list(OPTION.finditer(raw))
    letters = "".join(match[1] for match in matches)
    answer = re.fullmatch(r"([A-D])\s*(?:[（(]([^）)]+)[）)])?", question["answer"].strip())
    if letters not in {"ABC", "ABCD"} or not answer or answer[1] not in letters:
        return None
    options = [
        raw[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(raw)].strip()
        for i, match in enumerate(matches)
    ]
    prompt = raw[:matches[0].start()].strip()
    if not prompt or not all(options) or len(set(options)) != len(options):
        return None
    if re.search(r"图[一二三四1-4]|如下图|见图|如图所示", prompt + passage["content"]):
        return None
    bloom = question.get("bloom_level")
    return {
        "id": question["question_id"],
        "source_question_id": question["question_id"],
        "prompt": prompt,
        "example": f"{passage['title']}\n{passage['content']}",
        "category": passage["category"],
        "options": options,
        "answer": letters.index(answer[1]),
        "explanation": answer[2] or f"题库参考答案为 {answer[1]}。",
        "dimension": DIMENSIONS.get(question.get("language_dimension"), "reading"),
        "bloom": bloom if bloom in BLOOM else "understand",
    }


def load_forms(path: Path, topics: tuple[str, ...]) -> dict[str, list[dict]]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    forms = {topic: [] for topic in topics}
    for passage in data["items"]:
        if not passage.get("content", "").strip():
            continue
        for topic in passage.get("topic_ids", []):
            if topic not in forms or len(forms[topic]) >= 10:
                continue
            for question in passage["questions"]:
                parsed = parse_question(passage, question)
                if parsed:
                    forms[topic].append(parsed)
                    break
    return forms


def form_id(topic: str, questions: list[dict]) -> str:
    content = json.dumps(questions, sort_keys=True, ensure_ascii=False).encode()
    return f"post-{topic}-bank-{hashlib.sha256(content).hexdigest()[:16]}"
