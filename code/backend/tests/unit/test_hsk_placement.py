from copy import deepcopy

from app.domain.learner.pretest import BLUEPRINT, grade, public_report


def paper():
    answers = {
        q["id"]: q.get("answer", q.get("accepted", [q.get("sample")])[0])
        for q in BLUEPRINT["questions"]
    }
    report = grade(BLUEPRINT, answers)
    report["diagnosis"] = {
        "provider": "deepseek", "model": "private-model", "summary": "能读懂短文。",
        "priority": "R3", "tasks": [], "created_at": "today", "version": "hsk-rw-diagnosis-1",
    }
    return report


def test_old_review_keeps_its_data_and_uses_verified_writing_feedback():
    report = paper()
    original = deepcopy(report)
    public = public_report(report)["diagnosis"]
    assert public["placement"]["headline"] == "阅读约为 HSK 四级"
    assert "model" not in public and "provider" not in public
    assert report == original
    report["feedback"] = {"items": [{
        "question_id": "rw-w3-1",
        "checks": [{"criterion_id": f"criterion-{i}", "met": True} for i in (3, 1, 2)],
    }]}
    assert public_report(report)["diagnosis"]["placement"]["headline"] == "读写综合约为 HSK 三级"


def test_split_skills_surface_a_practice_level_and_the_missing_criterion():
    report = paper()
    report["diagnosis"]["writing_checks"] = {
        "rw-w3-1": [True, False, True], "rw-w4-1": [False, False, True],
    }
    estimate = public_report(report)["diagnosis"]["placement"]
    assert "从 HSK 二级开始" in estimate["headline"]
    assert "阅读达到四级" in estimate["basis"]
    assert estimate["writing_focus"] == "交代一起学习的地点"
    report["diagnosis"]["writing_checks"] = {f"rw-w{i}-1": [True] * 3 for i in (3, 4)}
    estimate = public_report(report)["diagnosis"]["placement"]
    assert estimate["headline"] == "读写综合约为 HSK 四级"
    assert "最高测到四级" in estimate["basis"]


def test_no_reading_evidence_does_not_assign_a_level():
    report = grade(BLUEPRINT, {q["id"]: None for q in BLUEPRINT["questions"]})
    report["diagnosis"] = paper()["diagnosis"]
    estimate = public_report(report)["diagnosis"]["placement"]
    assert "暂不估级" in estimate["headline"]
