"""Authenticated pretest attempts, original reports and optional writing feedback."""

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import User, same_origin
from app.db.repositories.learning import ProgressConflict, UnitSubmissionConflict, current_pretest
from app.domain.learner.hsk_placement import public_diagnosis
from app.domain.learner.pretest import BLUEPRINT, public_attempt, public_report
from app.integrations.llm.deepseek import AnalysisUnavailable
from app.schemas.pretest import PretestDraft, PretestRevision
from app.services.agents import hsk_diagnosis

router = APIRouter(prefix="/api/v1/learning/pretest", tags=["pretest"])


@router.get("/current")
def read_current(request: Request, user: User):
    repo = request.app.state.learning
    record = repo.get(user.id)
    attempt = current_pretest(record)
    return {
        "attempt": public_attempt(attempt) if attempt else None,
        "progress": repo.without_unit_history(record),
        "scope": BLUEPRINT["scope"],
        "total": len(BLUEPRINT["questions"]),
    }


@router.post("/current", dependencies=[Depends(same_origin)])
def start(request: Request, user: User):
    try:
        return request.app.state.learning.start_pretest(user.id)
    except UnitSubmissionConflict as exc:
        raise HTTPException(409, str(exc)) from None


def update(action, *args):
    try:
        return action(*args)
    except (ProgressConflict, UnitSubmissionConflict) as exc:
        raise HTTPException(409, str(exc)) from None
    except KeyError:
        raise HTTPException(404, "当前前测试卷不存在，请重新加载。") from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None


@router.put("/attempts/{attempt_id}/draft", dependencies=[Depends(same_origin)])
def save(attempt_id: str, body: PretestDraft, request: Request, user: User):
    return update(
        request.app.state.learning.save_pretest,
        user.id,
        attempt_id,
        body.revision,
        body.current,
        body.answers,
    )


@router.post("/attempts/{attempt_id}/submit", dependencies=[Depends(same_origin)])
def submit(attempt_id: str, body: PretestRevision, request: Request, user: User):
    return update(request.app.state.learning.submit_pretest, user.id, attempt_id, body.revision)


@router.get("/history")
def read_history(request: Request, user: User):
    return request.app.state.learning.pretest_history(user.id)


@router.get("/history/{attempt_id}")
def read_report(attempt_id: str, request: Request, user: User):
    try:
        return request.app.state.learning.get_pretest_report(user.id, attempt_id)
    except KeyError:
        raise HTTPException(404, "前测报告不存在。") from None


@router.post("/history/{attempt_id}/feedback", dependencies=[Depends(same_origin)])
def add_feedback(attempt_id: str, request: Request, user: User):
    repo = request.app.state.learning
    read_report(attempt_id, request, user)
    attempt = current_pretest(repo.get(user.id))
    if not attempt or attempt["id"] != attempt_id:
        raise HTTPException(409, "这份测评已经归档，请从历次前测查看。")
    report = attempt["result"]
    if report["feedback"] is not None:
        return public_report(report)
    try:
        feedback = request.app.state.writing_feedback.analyze(report)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    except AnalysisUnavailable:
        raise HTTPException(503, "写作反馈暂不可用，你仍可查看评分要点和示例。") from None
    return public_report(update(repo.save_pretest_feedback, user.id, attempt_id, feedback))


@router.post("/history/{attempt_id}/diagnosis", dependencies=[Depends(same_origin)])
def diagnose(attempt_id: str, request: Request, user: User):
    repo = request.app.state.learning
    report, token = update(repo.claim_diagnosis, user.id, attempt_id)
    if token is None:
        return public_diagnosis(report)
    try:
        diagnosis = hsk_diagnosis.analyze(request.app.state.writing_feedback.client, report)
    except (AnalysisUnavailable, ValueError) as exc:
        update(repo.finish_diagnosis, user.id, attempt_id, token, None)
        if isinstance(exc, ValueError):
            raise HTTPException(422, str(exc)) from None
        raise HTTPException(503, "AI 综合诊断暂不可用，前测成绩已保存。") from None
    saved = update(repo.finish_diagnosis, user.id, attempt_id, token, diagnosis)
    return public_diagnosis(saved)
