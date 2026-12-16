"""Content, authoritative assessment submissions, profiles and AI feedback."""

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.dependencies import OptionalUser, User, same_origin
from app.core.errors import ApiError
from app.db.repositories.learning import (
    ProgressConflict,
    UnitSubmissionConflict,
    analysis_source,
    latest_results,
)
from app.domain.content.catalog import (
    CONTENT_VERSION,
    QUIZZES,
    get_quiz,
    public_catalog,
    public_questions,
)
from app.domain.learner.evidence import evidence
from app.domain.learner.profile import formal_records, latest_wrong
from app.domain.learner.study_focus import posttest_summary
from app.integrations.llm.deepseek import AnalysisUnavailable
from app.integrations.llm.prompts.assessment import PROMPT_VERSION
from app.schemas.content import AttemptDraft, QuizAttemptRequest
from app.schemas.learning import SaveProgress
from app.schemas.unit_quiz import LessonQuizRequest, ResetAssessment, SubmitUnitQuiz
from app.services import lesson_quiz, review_variants

router = APIRouter(prefix="/api/v1/learning", tags=["learning"])


def conflict(exc):
    return HTTPException(409, str(exc) or "另一页面更新了学习进度，请重新加载已保存进度后继续。")


@router.get("/curriculum")
def get_curriculum():
    return public_catalog()


@router.get("/progress")
def get_progress(request: Request, user: User):
    return request.app.state.learning.public_progress(user.id)


@router.put("/progress", dependencies=[Depends(same_origin)])
def save_progress(body: SaveProgress, request: Request, user: User):
    try:
        repo = request.app.state.learning
        return repo.without_unit_history(repo.save(user.id, body.state.model_dump(), body.revision))
    except ProgressConflict as exc:
        raise conflict(exc) from None


def quiz_payload(quiz_id, request, user):
    try:
        quiz = get_quiz(quiz_id)
    except KeyError:
        raise HTTPException(404, "测验不存在。") from None
    questions = public_questions(quiz_id)
    source = "catalog"
    pause_reason = None
    attempt_id = None
    if user and quiz["kind"] == "unit":
        overlay = request.app.state.questions.learner_unit_quiz(user.id, quiz)
        if overlay is not None:
            questions = overlay["questions"]
            source = "published_bank"
            pause_reason = overlay.get("pause_reason")
            attempt_id = overlay.get("attempt_id")
    if not questions:
        raise HTTPException(422, "当前测验没有可用题目。")
    record = request.app.state.learning.get(user.id) if user else None
    draft = record["state"].get("drafts", {}).get(quiz_id) if record else None
    if user and quiz["kind"] == "unit":
        snapshot = request.app.state.questions.snapshot_for(user.id, quiz_id)
        if snapshot and snapshot.get("draft"):
            draft = snapshot["draft"]
    return {
        **{key: quiz[key] for key in ("id", "kind", "title", "topic", "unit_index")},
        "content_version": CONTENT_VERSION,
        "questions": questions,
        "question_source": source,
        "attempt_id": attempt_id,
        "pause_reason": pause_reason,
        "total": len(questions),
        "result": latest_results(record).get(quiz_id) if record else None,
        "draft": draft,
        "unit_completed": bool(
            record
            and quiz["kind"] == "unit"
            and quiz["unit_index"] in record["state"]["completed"][quiz["topic"]]
        ),
    }


@router.get("/quizzes/{quiz_id}")
def read_quiz(quiz_id: str, request: Request, user: OptionalUser):
    return quiz_payload(quiz_id, request, user)


@router.post("/quizzes/{quiz_id}/lesson", dependencies=[Depends(same_origin)])
def open_lesson_quiz(quiz_id: str, body: LessonQuizRequest, request: Request, user: User):
    return lesson_quiz.open_quiz(request.app, user.id, quiz_id, body.lesson_id)


@router.post("/quiz-attempts", dependencies=[Depends(same_origin)])
def create_learning_attempt(body: QuizAttemptRequest, request: Request, user: User):
    from app.api.endpoints.content import create_quiz_attempt

    return create_quiz_attempt(body, request, user)


@router.get("/quiz-attempts/{attempt_id}")
def read_learning_attempt(attempt_id: str, request: Request, user: User):
    return request.app.state.questions.get_attempt(attempt_id, user.id)


@router.put("/quiz-attempts/{attempt_id}/draft", dependencies=[Depends(same_origin)])
def save_learning_attempt_draft(
    attempt_id: str, body: AttemptDraft, request: Request, user: User
):
    return request.app.state.questions.save_draft(attempt_id, user.id, body.model_dump())


def submit(quiz_id, body, request, user):
    if body.lesson_id:
        lesson = request.app.state.lessons.ready(user.id, body.lesson_id)
        if not lesson or quiz_id != "unit-" + lesson["source"]["unit_id"]:
            raise ApiError(404, "未找到对应的课程正文。", "lesson_not_found")
    answers = {item.question_id: item.selected_index for item in body.answers}
    if len(answers) != len(body.answers):
        raise HTTPException(422, "请勿重复提交同一道题。")
    questions = request.app.state.questions
    snapshot = questions.frozen_quiz(user.id, quiz_id, body.lesson_id)
    if body.lesson_id and not snapshot:
        # Older clients opened the catalog or bank before attaching a lesson to their score.
        snapshot = questions.frozen_quiz(user.id, quiz_id)
    if snapshot and snapshot.get("status") == "paused":
        raise ApiError(422, snapshot.get("pause_reason") or "本题已停用。", "attempt_paused")
    repo = request.app.state.learning
    try:
        response = repo.submit_quiz(
            user.id,
            quiz_id,
            str(body.submission_id),
            body.content_version,
            answers,
            body.revision,
            quiz_snapshot=snapshot if snapshot and snapshot.get("questions") else None,
            lesson_id=body.lesson_id,
        )
    except KeyError:
        raise HTTPException(404, "测验不存在。") from None
    except (ProgressConflict, UnitSubmissionConflict) as exc:
        raise conflict(exc) from None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if snapshot and not repo.atomic_quiz_submission:
        questions.mark_submitted(user.id, quiz_id, response["result"], snapshot.get("lesson_id"))
    response["progress"] = repo.without_unit_history(response["progress"])
    return response


@router.post("/quizzes/{quiz_id}/submissions", dependencies=[Depends(same_origin)])
def submit_quiz(quiz_id: str, body: SubmitUnitQuiz, request: Request, user: User):
    return submit(quiz_id, body, request, user)


# Preserve the pilot URLs while covering all twenty units with the same rules.
@router.get("/units/{topic}/{index}/quiz")
def get_unit_quiz(topic: str, index: int, request: Request, user: User):
    return quiz_payload(f"unit-{topic}-{index}", request, user)


@router.post("/units/{topic}/{index}/submissions", dependencies=[Depends(same_origin)])
def submit_unit_quiz(topic: str, index: int, body: SubmitUnitQuiz, request: Request, user: User):
    return submit(f"unit-{topic}-{index}", body, request, user)


@router.post("/assessment/reset", dependencies=[Depends(same_origin)])
def reset_assessment(body: ResetAssessment, request: Request, user: User):
    repo = request.app.state.learning
    try:
        return repo.without_unit_history(repo.reset_assessment(user.id, body.revision))
    except ProgressConflict as exc:
        raise conflict(exc) from None


@router.get("/posttest-history")
def read_posttest_history(request: Request, user: User):
    record = request.app.state.learning.get(user.id)
    return [
        {key: result[key] for key in ("submission_id", "topic", "score", "created_at")}
        for result in reversed(formal_records(record["submissions"]))
        if result["kind"] == "posttest"
    ]


@router.get("/submissions/{submission_id}")
def read_submission(submission_id: str, request: Request, user: User):
    repo = request.app.state.learning
    record = repo.get(user.id)
    result = record["submissions"].get(submission_id)
    if result is None or result.get("provenance") == "legacy_answers":
        raise HTTPException(404, "找不到这次正式提交。")
    if result["kind"] != "posttest":
        raise HTTPException(422, "这次提交不是方向后测。")
    topic = result["topic"]
    progress = repo.without_unit_history(record)
    return {
        "result": result,
        "topic_completion": progress["topic_completion"].get(topic, False),
        "completed_units": len(record["state"]["completed"].get(topic, [])),
        "summary": posttest_summary(record["submissions"], result),
        "profile": progress["profile"],
    }


@router.get("/review-queue")
def read_review_queue(request: Request, user: User, targeted: bool = False):
    record = request.app.state.learning.get(user.id)
    return latest_wrong(record["submissions"], QUIZZES, targeted=targeted,
                        variants=record.get("variants"))


@router.post("/review-variants", dependencies=[Depends(same_origin)])
def open_review_variant(body: review_variants.VariantRequest, request: Request, user: User):
    return review_variants.open_variant(request.app.state, user.id, body)


@router.post("/review-variants/{variant_id}/answer", dependencies=[Depends(same_origin)])
def answer_review_variant(
    variant_id: str, body: review_variants.VariantAnswer, request: Request, user: User
):
    try:
        saved = request.app.state.learning.answer_variant(user.id, variant_id, body.selected_index)
    except UnitSubmissionConflict as exc:
        raise conflict(exc) from None
    if saved is None:
        raise ApiError(404, "未找到这道练习。", "variant_not_found")
    variant, profile = saved
    return {"variant": review_variants.public(variant), "profile": profile}


@router.get("/profile")
def get_profile(request: Request, user: User):
    return request.app.state.learning.public_progress(user.id)["profile"]


@router.post("/analysis", dependencies=[Depends(same_origin)])
def analyze(request: Request, user: User):
    repo = request.app.state.learning
    record = repo.get(user.id)
    if "assessment" not in latest_results(record):
        raise HTTPException(400, "请先完成前测，再进行学习分析。")
    if record["analysis"] is not None:
        return record["analysis"]
    try:
        result = request.app.state.agents.run(
            "assessment.report_requested", evidence(record["state"], PROMPT_VERSION)
        )
        return repo.save_analysis(user.id, analysis_source(record), result)
    except AnalysisUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    except ProgressConflict:
        raise HTTPException(409, "分析期间学习进度发生变化，请根据最新进度重新分析。") from None
