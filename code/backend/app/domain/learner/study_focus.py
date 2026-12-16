"""Derive short learning tasks from submitted evidence without changing grades."""

from app.domain.content.catalog import CATALOG
from app.domain.learner.profile import build_profile, formal_records, latest_by_source

TOPICS = {topic["id"]: topic for topic in CATALOG["topics"]}
UNITS = {unit["id"]: unit for topic in TOPICS.values() for unit in topic["units"]}
SOURCES = {q["source_question_id"]: unit for unit in UNITS.values() for q in unit["quiz"]}

# Alternate examples for the comprehension items. Never copy a scored prompt or answer.
PRACTICE = {
    "travel-0-position": (
        "方位词",
        "面向地图，书店在邮局左边。邮局在书店哪边？",
        "邮局在书店右边。",
    ),
    "travel-1-1": (
        "换乘顺序",
        "从家骑车到车站，换乘火车。用“先……再……”复述路线。",
        "先骑车到车站，再坐火车。",
    ),
    "travel-2-1": ("饮食偏好", "店员问你要不要加糖。请礼貌地表示不加。", "请不要加糖，谢谢。"),
    "travel-3-1": (
        "住宿求助",
        "住店时发现门卡失效了，请说明情况并提出请求。",
        "我的门卡打不开门，能帮我换一张吗？",
    ),
    "travel-4-1": (
        "集合安排",
        "和朋友约好明早去公园，用一句话说清集合时间和地点。",
        "明天早上八点在公园东门见。",
    ),
    "daily-0-1": (
        "回应介绍",
        "新邻居说“你好，我姓李”。请回应并介绍自己。",
        "李老师好，我叫小林，很高兴认识您。",
    ),
    "daily-1-1": (
        "数量与总价",
        "一本笔记本六元，买三本。用完整的句子确认总价。",
        "三本笔记本一共十八元。",
    ),
    "daily-2-1": (
        "时间表达",
        "活动在下午三点过三十分钟开始。换一种说法告诉朋友。",
        "活动下午三点半开始。",
    ),
    "daily-3-1": (
        "礼貌改约",
        "朋友约你周六爬山，你只有周日有空。请回复。",
        "谢谢邀请！周六我有事，周日可以吗？",
    ),
    "daily-4-1": (
        "约定细节",
        "你想约同事午休时喝咖啡，请给出具体时间和地点。",
        "中午十二点半在一楼咖啡厅见，好吗？",
    ),
    "campus-0-1": (
        "楼层位置",
        "读通知“写作课改到图书馆二楼东侧”。请告诉同学去哪一层。",
        "去图书馆二楼。",
    ),
    "campus-1-1": (
        "询问词义",
        "你听清了“选课”两个字，但不明白意思。请向同学求助。",
        "你能解释一下“选课”是什么意思吗？",
    ),
    "campus-2-1": ("学习习惯", "用“每次……都……”说一个课后习惯。", "我每次下课都整理笔记。"),
    "campus-3-1": (
        "截止时间",
        "通知说“周三中午前发来提纲”。周三下午发还来得及吗？",
        "来不及，要在周三中午之前发。",
    ),
    "campus-4-1": (
        "确认改期",
        "小组讨论改到周四。请发一句话确认时间和地点。",
        "我们周四下午两点在图书馆门口见，对吗？",
    ),
    "poetry-0-1": (
        "判断与想象",
        "“遥知不是雪”中，诗人肯定远处是雪吗？",
        "没有，诗人说远处的白色不是雪。",
    ),
    "poetry-1-1": (
        "动作顺序",
        "“开轩面场圃，把酒话桑麻”中，先打开什么，再聊什么？",
        "先打开窗户，再聊农事。",
    ),
    "poetry-2-1": (
        "借景抒情",
        "用一句现代汉语把月亮和思念家人联系起来。",
        "看着窗外的月亮，我想起了家人。",
    ),
    "poetry-3-1": (
        "感官线索",
        "“夜来风雨声”写的是耳朵还是眼睛获得的信息？",
        "耳朵听到的风声和雨声。",
    ),
    "poetry-4-1": (
        "引用与感受",
        "引用“白日依山尽”，再用一句话写自己的感受。",
        "诗里写“白日依山尽”，我觉得傍晚很安静。",
    ),
}


def baseline(report):
    if not report:
        return None
    reading = report["reading"]
    writing = report["writing"]
    items = report["items"]
    answered = sum(i["skill"] == "reading" and i["outcome"] != "skipped" for i in items)
    guidance = (
        "先用短句和关键词定位信息，再读完整情境。"
        if reading["level"] < 2
        else "先独立阅读情境，再用自己的话概括关键信息。"
    )
    if not answered:
        guidance = "前测阅读题未作答，先用一条例句试读，再决定是否需要提示。"
    if writing["basic_correct"] < writing["basic_total"]:
        guidance += "写作先补全短语，再连成句子。"
    else:
        guidance += "试着独立写一句话，补充原因或细节。"
    return {
        "reading_level": reading["level"],
        "reading_answered": answered,
        "basic_correct": writing["basic_correct"],
        "basic_total": writing["basic_total"],
        "open_submitted": writing["open_submitted"],
        "skipped": sum(i["outcome"] == "skipped" for i in items),
        "guidance": guidance,
    }


def _exercise(topic, record, item):
    source = item["source_question_id"]
    unit = SOURCES.get(source)
    if not unit and record["kind"] == "unit":
        unit = UNITS.get(f"{topic}-{record['unit_index']}")
    if source in PRACTICE:
        skill, task, hint = PRACTICE[source]
    elif unit:
        skill, task, hint = unit["goal"], unit["task"], unit["example"]
    else:
        skill = item["category"]
        task = "重新读一遍材料，找出支持你判断的关键词，再换一种说法复述。"
        hint = "先确定人物、时间或景物，再核对句子之间的关系。"
    return {
        "skill": skill,
        "task": task,
        "hint": hint,
        "origin": unit["title"] if record["kind"] == "unit" and unit else "方向后测",
    }


def direction(records, topic):
    scoped = [r for r in records if r["topic"] == topic and r["kind"] in {"unit", "posttest"}]
    if not scoped:
        return None
    latest = latest_by_source(scoped)
    wrong = [(r, i) for r, i in latest.values() if not i["is_correct"]]
    missed = {i["source_question_id"] for r in scoped for i in r["items"] if not i["is_correct"]}
    review = None
    if wrong:
        record, item = max(reversed(wrong), key=lambda pair: pair[0].get("created_at") or "")
        review = _exercise(topic, record, item)
    return {
        "title": TOPICS[topic]["title"],
        "distinct": len(latest),
        "remaining": len(wrong),
        "corrected": len(missed) - len(wrong),
        "review": review,
    }


def _focus(start, progress):
    guidance = start["guidance"] if start else "先读本课例句，再换一个情境练习。"
    if progress and not progress["remaining"]:
        guidance = "本方向最近作答的题目都已答对。试着不看例句，在新情境中独立表达。"
    return {"guidance": guidance, "review": progress and progress["review"]}


def focus_for(submissions, report, topic):
    return _focus(baseline(report), direction(formal_records(submissions), topic))


def learning_profile(submissions, report, variants=None):
    profile = build_profile(submissions, variants)
    start = baseline(report)
    records = formal_records(submissions)
    directions = {}
    for topic in TOPICS:
        progress = direction(records, topic)
        if progress:
            directions[topic] = {**progress, **_focus(start, progress)}
    return {**profile, "baseline": start, "directions": directions}


def posttest_summary(submissions, result):
    # Bound the comparison to attempts before the selected report, even after a retake.
    prior = {}
    for record in formal_records(submissions):
        if record["submission_id"] == result["submission_id"]:
            break
        if record["topic"] == result["topic"] and record["kind"] == "unit":
            for item in record["items"]:
                prior[item["source_question_id"]] = item["is_correct"]
    items = result["items"]
    fresh = [i for i in items if i["source_question_id"] not in prior]
    missed = [i for i in items if prior.get(i["source_question_id"]) is False]
    wrong = next((i for i in items if not i["is_correct"]), None)
    return {
        "new_total": len(fresh),
        "new_correct": sum(i["is_correct"] for i in fresh),
        "missed_total": len(missed),
        "recovered": sum(i["is_correct"] for i in missed),
        "review": _exercise(result["topic"], result, wrong) if wrong else None,
    }
