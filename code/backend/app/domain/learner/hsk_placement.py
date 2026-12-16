"""Course placement from observed HSK 3.0 tasks, never an exam score."""

LEVEL = {1: "一级", 2: "二级", 3: "三级", 4: "四级"}


def _writing_checks(report, item):
    """Prefer dedicated, keyed feedback when present, including on older reports."""
    for row in (report.get("feedback") or {}).get("items", []):
        if row["question_id"] == item["id"]:
            by_id = {check.get("criterion_id"): check["met"] for check in row["checks"]}
            keys = [f"criterion-{i + 1}" for i in range(len(item["criteria"]))]
            if set(by_id) == set(keys):
                return [by_id[key] for key in keys]
    return report["diagnosis"].get("writing_checks", {}).get(item["id"])


def placement(report):
    reading = report["reading"]["level"]
    numerator, denominator = report["reading_min_fraction"]
    higher = [
        band["level"] for band in report["reading"]["bands"]
        if band["level"] > reading and band["correct"] * denominator >= band["total"] * numerator
    ]
    basic = report["writing"]
    filled = [item for item in report["items"] if item["kind"] == "fill"]
    completed = [item for item in filled if item["outcome"] != "skipped"]
    writing = 2 if completed and basic["basic_correct"] == len(filled) else 0
    gaps = []
    counts = []
    for item in report["items"]:
        if item["kind"] != "open" or item["outcome"] != "review":
            continue
        checks = _writing_checks(report, item)
        if not checks or len(checks) != len(item["criteria"]):
            continue
        name = "句子" if item["level"] == 3 else "段落"
        counts.append(f"{name}表达满足 {sum(checks)}/{len(checks)} 个要点")
        if all(checks):
            writing = max(writing, item["level"])
        else:
            gaps.append(item["criteria"][checks.index(False)])

    if higher:
        highest = LEVEL[max(higher)]
        missing = LEVEL[reading + 1]
        headline = f"已能完成部分 HSK {highest}阅读任务"
        basis = f"{highest}阅读达到了本卷要求，但{missing}证据不足，建议先复核{missing}题目。"
    elif not reading:
        answered = sum(i["skill"] == "reading" and i["outcome"] != "skipped"
                       for i in report["items"])
        if answered < 2:
            headline = "阅读作答不足，暂不估级"
        else:
            headline = "建议从 HSK 一级基础任务开始"
        basis = "本次还没有足够的一级阅读证据。"
    elif not writing or (reading > 2 and not counts):
        headline = f"阅读约为 HSK {LEVEL[reading]}"
        basis = "写作证据有限，建议先按阅读水平选择材料，另练书面表达。"
    else:
        start = min(reading, writing)
        headline = f"读写综合约为 HSK {LEVEL[start]}"
        basis = f"阅读达到{LEVEL[reading]}参考任务，写作已展示{LEVEL[writing]}任务中的能力。"
        if abs(reading - writing) >= 2:
            headline = f"读写练习建议从 HSK {LEVEL[start]}开始"
            basis += "两项表现有差距，分开选材更合适。"
    if completed:
        counts.insert(0, f"基础书写答对 {basic['basic_correct']}/{len(completed)} 题")
    if counts:
        basis += "，".join(counts) + "。"
    if reading == 4:
        basis += "本卷阅读最高测到四级。"
    return {
        "headline": headline, "basis": basis,
        "writing_focus": gaps[0] if gaps else None,
    }


def public_diagnosis(report):
    saved = report["diagnosis"]
    return {
        **{key: saved[key] for key in ("summary", "priority", "tasks", "created_at", "version")},
        "placement": placement(report),
    }
