"""Map formal question sources to skills without changing evidence identities."""

import unicodedata

from app.domain.content.catalog import CATALOG

# Unit expression, unit comprehension, and the distinct post-test transfer item.
SKILLS = {
    "travel-0": ("礼貌问路", "方位关系", "礼貌问路"),
    "travel-1": ("确认交通路线", "换乘顺序", "换乘顺序"),
    "travel-2": ("点餐与饮食需求", "口味偏好", "点餐与饮食需求"),
    "travel-3": ("入住与预订", "住宿求助", "住宿求助"),
    "travel-4": ("安排行程", "确认集合信息", "确认集合信息"),
    "daily-0": ("自我介绍", "回应介绍", "自我介绍"),
    "daily-1": ("询价与数量", "数量与总价", "数量与总价"),
    "daily-2": ("作息与先后顺序", "钟点表达", "作息与先后顺序"),
    "daily-3": ("邀请与协商", "礼貌改约", "礼貌改约"),
    "daily-4": ("安排日常活动", "约定时间地点", "约定时间地点"),
    "campus-0": ("询问楼层", "楼层位置", "楼层位置"),
    "campus-1": ("请求重复", "询问词义", "请求重复"),
    "campus-2": ("说明选课原因", "学习习惯", "说明选课原因"),
    "campus-3": ("小组分工", "截止时间", "小组分工"),
    "campus-4": ("协商课程冲突", "确认改期", "确认改期"),
    "poetry-0": ("景物与现代说法", "判断与想象", "景物与现代说法"),
    "poetry-1": ("改述动作", "动作对象", "动作与情感"),
    "poetry-2": ("表达思念", "思乡情感", "表达思念"),
    "poetry-3": ("景物与诗意", "感官线索", "感官线索"),
    "poetry-4": ("介绍诗歌", "诗意与个人感受", "介绍诗歌"),
}
POINTS = {
    "initial": "辨认声母",
    "final": "辨认韵母",
    "first": "第一声",
    "second": "第二声",
    "third-fourth": "第三声与第四声",
    "third-sandhi": "第三声变调",
    "yi-sandhi": "一的变调",
    "bu-sandhi": "不的变调",
}
TOPIC_NAMES = {topic["id"]: topic["title"] for topic in CATALOG["topics"]}
for topic in CATALOG["topics"]:
    for unit in topic["units"]:
        skills = SKILLS[unit["id"]]
        for question, name in zip(unit["quiz"], skills[:2], strict=True):
            POINTS[question["source_question_id"]] = name
        prefix, index = unit["id"].rsplit("-", 1)
        POINTS[f"{prefix}-transfer-{index}"] = skills[2]


def point_for(record, item):
    topic = record.get("topic") or "phonetics"
    source = item["source_question_id"]
    word = item.get("knowledge_point")
    if word and word.strip():
        name = unicodedata.normalize("NFKC", word).strip()
        kind = "word" if source.startswith("rag-") else "tag"
    elif source in POINTS:
        name, kind = POINTS[source], "skill"
    else:
        name, kind = item.get("category") or "其他题目", "category"
    return {
        "point_id": f"{topic}:{kind}:{name}",
        "name": name,
        "point_kind": kind,
        "topic_id": topic,
        "topic_title": TOPIC_NAMES.get(topic, "拼音前测"),
    }
