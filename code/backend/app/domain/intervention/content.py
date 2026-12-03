"""Explicit assistant-only teaching samples, independent of the formal question bank."""

from copy import deepcopy

from app.domain.content.catalog import CATALOG, CONTENT_VERSION

SAMPLE_VERSION = "assistant-sample-v1"
QUESTIONS = [
    {
        "id": "assistant-travel-polite",
        "version": 1,
        "prompt": "你想礼貌地询问图书馆的位置，哪一句更合适？",
        "options": ["图书馆有几本书？", "请问，图书馆在哪儿？", "图书馆几点关门？"],
        "answer": 1,
        "explanation": "先用‘请问’礼貌开头，再用‘在哪儿’询问地点。",
        "knowledge_points": ["礼貌问路", "地点疑问句"],
        "hints": {
            "2": "先判断你要问的是数量、地点还是时间，再看哪种问法符合目标。",
            "3": "分两步检查：开头是否礼貌；疑问部分是否在问地点。请自己比较三个选项。",
        },
    },
    {
        "id": "assistant-travel-direction",
        "version": 1,
        "prompt": "路人说‘书店在邮局右边’，这里的‘右边’主要告诉你什么？",
        "options": ["两处地点的相对方位", "书店的开门时间", "书的价格"],
        "answer": 0,
        "explanation": "‘右边’描述方位，句子以邮局为参照说明书店的位置。",
        "knowledge_points": ["方位词", "参照地点"],
        "hints": {
            "2": "留意引号里的词是在描述什么，再排除与它无关的选项。",
            "3": "先找句子中提到的两个地点，再想一想关键词把它们怎样联系起来。最后自己判断。",
        },
    },
]


class SamplePracticeContent:
    def lesson(self, unit_id, content_version):
        if unit_id != "travel-0" or content_version != CONTENT_VERSION:
            return None
        unit = CATALOG["topics"][0]["units"][0]
        return {
            "unit_id": unit_id,
            "content_version": content_version,
            "sample": True,
            "source": SAMPLE_VERSION,
            "lesson": {
                k: deepcopy(unit[k])
                for k in (
                    "title",
                    "goal",
                    "words",
                    "grammar",
                    "example",
                    "dialogue",
                )
            },
            "questions": deepcopy(QUESTIONS),
        }

    def fallback(self, question, action, level):
        text = question.get("hints", {}).get(str(level)) if action == "hint" else None
        value = {
            "question_id": question["id"],
            "level": level,
            "knowledge_points": question["knowledge_points"][:1],
        }
        if action == "explain":
            text = question["explanation"] + "参考表达：" + question["options"][question["answer"]]
        elif action == "example":
            value.update(
                example="请问，洗手间在哪儿？在大厅旁边。",
                explanation="先礼貌地提出地点问题，再说明与熟悉地点的关系。",
            )
            text = "把本课词语换到一个新的生活地点，读一读下面的例句。"
        elif action == "scenario":
            value.update(
                roles=["游客", "服务台工作人员"],
                scene="你来到一座陌生的展览馆。",
                task="向服务台询问饮水处在哪里，再用自己的话确认一次。",
            )
            text = "试着用本课学过的礼貌表达完成一小段交流。"
        if not text:
            return None
        return {**value, "text": text, "template_version": SAMPLE_VERSION}
