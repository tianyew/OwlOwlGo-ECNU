"""Unit-bound assistant teaching samples, independent of formal questions and scores."""

from copy import deepcopy

from app.domain.content.catalog import CATALOG, CONTENT_VERSION

SAMPLE_VERSION = "assistant-sample-v1"
CURRICULUM_VERSION = "assistant-curriculum-v1"
# Authored self-practice, never copied from the formal quiz or posttest collections.
# Each entry has its own question, answer, distractors and transfer example.
UNIT_SAMPLES = {
    "travel-1": (
        "‘先坐公交车，再换乘地铁’这句话主要在说明什么？",
        ["交通方式的先后安排", "购买纪念品的费用", "介绍同行者的姓名"],
        "‘先’和‘再’把两段交通行程按发生次序连接起来。",
        "先坐公交车到广场，再换乘地铁去动物园。",
    ),
    "travel-2": (
        "点餐时说‘这碗汤少放盐’，主要是在提出什么需求？",
        ["调整食物的口味", "确认餐厅的路线", "询问旅馆的楼层"],
        "‘少放’表示希望减少某种配料，这里说的是盐的用量。",
        "我想要一份饺子，不要香菜，再来一杯温水。",
    ),
    "travel-3": (
        "住店时说‘窗户打不开，可以帮我检查一下吗’，主要是在做什么？",
        ["说明房间问题并请求协助", "邀请朋友一起购物", "询问景点的门票价格"],
        "先交代窗户的情况，再用礼貌问句请求工作人员处理。",
        "我预订了两晚的房间。台灯不亮，可以帮我换一盏吗？",
    ),
    "travel-4": (
        "旅行安排中的‘先参观，再午餐，最后返回’有什么作用？",
        ["把多项活动按顺序连接", "比较三种食物的味道", "介绍三个人的故乡"],
        "几个顺序词帮助听者理解活动之间的衔接。",
        "八点在酒店门口见，先逛老街，然后坐船，最后回酒店。",
    ),
    "daily-0": (
        "初次见面介绍完自己，再问‘你呢’，通常是希望对方做什么？",
        ["接着介绍自己的情况", "立即计算商品总价", "描述教室的楼层"],
        "简短的反问把相同的话题交给对方，让双方继续交流。",
        "你好，我叫马克，我来自巴西，喜欢游泳。你呢？",
    ),
    "daily-1": (
        "买东西时，‘每个五元，我买四个’之后还想确认付款金额，该问什么？",
        ["这些东西总共要付多少钱", "商店附近有哪些学校", "朋友来自哪个国家"],
        "单价和数量已知，接下来需要确认的是这次购买的总金额。",
        "这个本子多少钱？我想买五本，一共多少元？",
    ),
    "daily-2": (
        "‘她每天六点半出门’里的‘六点半’说明了什么？",
        ["出门这个动作发生的时间", "出门时携带物品的数量", "出门后要支付的费用"],
        "句子在动作前交代了每天的出发时刻，‘半’表示三十分钟。",
        "我每天六点半吃早饭，晚上九点半读书。",
    ),
    "daily-3": (
        "朋友邀请你周六见面，你说‘周六有事，周一晚上可以吗’，是在做什么？",
        ["礼貌说明不便并商量改期", "介绍商品的数量和价格", "描述窗外看到的景物"],
        "先说明原时间不方便，再提出一个可以讨论的新时间。",
        "周五要不要一起看电影？我那天有课，周六下午可以吗？",
    ),
    "daily-4": (
        "‘因为客人明天来，所以今晚先准备食材’中，两部分是什么关系？",
        ["前面说明原因，后面安排相应行动", "前面询问姓名，后面介绍楼层", "前面报价，后面描写天气"],
        "客人来访是准备食材的缘由，后半句交代据此作出的安排。",
        "因为周末要招待朋友，所以周五先买水果，再准备晚饭。",
    ),
    "campus-0": (
        "到教学楼后想确认实验室所在楼层，应该询问哪类信息？",
        ["实验室在这栋楼的第几层", "实验室里书本的售价", "实验室管理员的家乡"],
        "已经到达建筑物后，需要进一步确认目的房间所在的楼层。",
        "请问，音乐教室在几楼？从食堂到那栋楼怎么走？",
    ),
    "campus-1": (
        "上课没听清一句话，说‘请再读一遍’主要是希望老师怎样帮助你？",
        ["重复刚才的内容以便听清", "更改小组讨论的日期", "计算文具的总价"],
        "‘再’与次数表达搭配，表示请求把刚才的内容重新读一次。",
        "老师，请再读一遍。‘图画’这个词是什么意思？",
    ),
    "campus-2": (
        "介绍喜爱的课程时，补充‘因为实验很有意思’能起什么作用？",
        ["交代自己喜欢这门课的缘由", "确定实验室的开门时间", "询问老师的姓名"],
        "评价之后加入具体的学习体验，可以把喜欢的理由说清楚。",
        "我觉得历史课很有趣，因为可以了解过去的生活。",
    ),
    "campus-3": (
        "小组约定‘小陈查资料，小王写介绍，周二交’，主要明确了哪些事情？",
        ["各人的职责和任务截止时间", "两个人的年龄与国籍", "图书馆藏书的价格"],
        "句子先分配两项工作，再指出大家需要完成的时间。",
        "我负责拍照，你负责写说明，我们周三之前完成。",
    ),
    "campus-4": (
        "讨论时间冲突时，怎样的消息更方便同学协调？",
        ["说明冲突原因并提出新的安排", "只介绍自己喜欢的水果", "只报出一件文具的价格"],
        "清楚交代不便的原因和可行的替代时间，有助于共同确认安排。",
        "因为上午要做实验，我们能不能改到下午四点在教室讨论？",
    ),
    "poetry-0": (
        "读到一句写月夜的诗，先找出‘月、光、霜’等词，主要能帮助我们做什么？",
        ["辨认诗里描绘的景象", "计算诗人旅行的费用", "确定诗句的商品价格"],
        "景物词让读者先知道诗句写到了哪些可观察的事物，再理解画面。",
        "我看见窗外的月光，地面亮亮的，好像铺了一层白霜。",
    ),
    "poetry-1": (
        "把诗中的动作改说成现代汉语时，最需要保留什么？",
        ["人物做的动作和所对的对象", "读者自己想象的购买价格", "与诗句无关的课程安排"],
        "改述可以换用现代词语，但不能把原来的动作或对象随意换掉。",
        "他先抬起头看远处的灯光，再低下头想起老朋友。",
    ),
    "poetry-2": (
        "读诗后说‘看到老照片，我有点想家’，主要是在表达什么？",
        ["由眼前事物引出的个人思念", "购买照片时的数量要求", "前往商场的交通路线"],
        "老照片是引起情感的事物，后半句把自己的心情说了出来。",
        "听到熟悉的歌，我想起家乡，也想念远方的朋友。",
    ),
    "poetry-3": (
        "理解古诗里的‘闻’时，为什么还要看它前后的内容？",
        ["需要依据语境判断词在诗里的意思", "只要统计诗中出现了几个字",
         "可以忽略诗句直接猜作者年龄"],
        "同一个字可能有不同含义，周围描写的感官和事物能帮助判断。",
        "清晨，我听见小鸟唱歌，看见窗边的花开了。",
    ),
    "poetry-4": (
        "分享读诗感受时，怎样能让同伴分清原诗与个人联想？",
        ["先引用并解释诗句，再说明自己的感受", "把自己想象的事情都说成诗人原话",
         "只说喜欢却不指出读了哪一句"],
        "引用、改述和个人感受分开表达，能让听者知道每部分来自哪里。",
        "读到‘低头思故乡’，我理解为想念家乡，也想起了自己的亲人。",
    ),
}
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


class CurriculumPracticeContent:
    def lesson(self, unit_id, content_version):
        unit = next((u for topic in CATALOG["topics"] for u in topic["units"]
                     if u["id"] == unit_id), None)
        if (unit is None or content_version != CONTENT_VERSION
                or (unit_id != "travel-0" and unit_id not in UNIT_SAMPLES)):
            return None
        if unit_id == "travel-0":
            questions, version = deepcopy(QUESTIONS), SAMPLE_VERSION
        else:
            prompt, options, explanation, example = UNIT_SAMPLES[unit_id]
            rotation = int(unit_id.rsplit("-", 1)[1]) % len(options)
            version = CURRICULUM_VERSION
            questions = [{
                "id": f"assistant-{unit_id}-transfer", "version": 1,
                "prompt": prompt, "options": options[rotation:] + options[:rotation],
                "answer": (-rotation) % len(options),
                "explanation": explanation, "knowledge_points": [unit["title"]],
                "hints": {
                    "2": "先想这句话要完成什么交流目的，再比较各个选项。",
                    "3": "结合本课学习目标，留意关键词之间的关系，再逐项判断哪种理解更合适。",
                },
                "teaching_example": example, "example_explanation": unit["grammar"],
                "scenario_roles": {
                    "travel": ["旅客", "工作人员"], "daily": ["你", "朋友"],
                    "campus": ["同学甲", "同学乙"], "poetry": ["读诗者", "同伴"],
                }[unit_id.rsplit("-", 1)[0]],
                "scenario_scene": f"围绕《{unit['title']}》和同伴做一次交流。",
                "scenario_task": unit["practices"][1].removeprefix("替换："),
                "template_version": version,
            }]
        return {
            "unit_id": unit_id,
            "content_version": content_version,
            "sample": True,
            "source": version,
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
            "questions": questions,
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
                example=question.get("teaching_example", "请问，洗手间在哪儿？在大厅旁边。"),
                explanation=question.get(
                    "example_explanation", "先礼貌地提出地点问题，再说明与熟悉地点的关系。",
                ),
            )
            text = "把本课词语换到一个新的生活地点，读一读下面的例句。"
        elif action == "scenario":
            value.update(
                roles=question.get("scenario_roles", ["游客", "服务台工作人员"]),
                scene=question.get("scenario_scene", "你来到一座陌生的展览馆。"),
                task=question.get(
                    "scenario_task", "向服务台询问饮水处在哪里，再用自己的话确认一次。",
                ),
            )
            text = "试着用本课学过的礼貌表达完成一小段交流。"
        if not text:
            return None
        return {**value, "text": text,
                "template_version": question.get("template_version", SAMPLE_VERSION)}
