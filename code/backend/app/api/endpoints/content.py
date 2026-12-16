"""Question-bank upload, review, publish, AI drafts and coverage. Confirm never publishes."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, PlainTextResponse

from app.api.dependencies import User, same_origin
from app.core.config import Settings
from app.core.errors import ApiError
from app.domain.content.catalog import get_quiz, grade_quiz
from app.domain.content.import_validation import inspect_zip, template_csv, validate_csv
from app.domain.planning.unit_policy import UNITS
from app.schemas.auth import PublicUser
from app.schemas.content import (
    AttemptDraft,
    DisableRequest,
    GenerationRequest,
    PublishRequest,
    QuestionPatch,
    QuizAttemptRequest,
    ReviewRequest,
    SubmitReviewRequest,
    UnitStatusUpdate,
)
from app.schemas.unit_quiz import SubmitUnitQuiz

router = APIRouter(prefix="/api/v1/content", tags=["content"])


def require_importer(request: Request, user: User) -> PublicUser:
    allowed = {name.strip() for name in request.app.state.content_usernames if name.strip()}
    if user.username not in allowed:
        raise ApiError(403, "没有题库管理权限。", "forbidden")
    return user


Importer = Annotated[PublicUser, Depends(require_importer)]


@router.get("/access")
def access(request: Request, user: User):
    allowed = {name.strip() for name in request.app.state.content_usernames if name.strip()}
    can = user.username in allowed
    return {"can_import": can, "can_manage": can}


@router.get("/question-template")
def question_template(_user: Importer):
    return PlainTextResponse(template_csv(), media_type="text/csv; charset=utf-8")


@router.post("/imports", dependencies=[Depends(same_origin)])
async def create_import(
    request: Request,
    user: Importer,
    questions: Annotated[UploadFile, File()],
    request_id: Annotated[str, Form()],
    materials: Annotated[UploadFile | None, File()] = None,
):
    existing = request.app.state.content_imports.by_request(user.id, request_id)
    if existing:
        return JSONResponse(status_code=202, content=_summary(existing))
    raw = await questions.read()
    zip_names: set[str] = set()
    if materials is not None:
        try:
            zip_names = inspect_zip(await materials.read())
        except ValueError as exc:
            raise ApiError(422, str(exc), "invalid_zip") from None
    try:
        report = validate_csv(raw, zip_names)
    except ValueError as exc:
        raise ApiError(422, str(exc), "invalid_file") from None
    duplicate = request.app.state.content_imports.by_fingerprint(user.id, report.fingerprint)
    if duplicate:
        return JSONResponse(
            status_code=202,
            content={**_summary(duplicate), "duplicate_of": duplicate["id"]},
        )
    saved = request.app.state.content_imports.save(
        user.id,
        request_id,
        {
            "fingerprint": report.fingerprint,
            "total": report.total,
            "importable": report.importable,
            "error_count": report.error_count,
            "duplicate_count": report.duplicate_count,
            "missing_material": report.missing_material,
            "issues": [issue.__dict__ for issue in report.issues],
            "rows": report.rows,
        },
    )
    return JSONResponse(status_code=202, content=_summary(saved))


@router.get("/imports")
def list_imports(request: Request, user: Importer):
    batches = request.app.state.content_imports.list_for_user(user.id)
    return {"items": [_summary(item) for item in batches]}


@router.get("/imports/{batch_id}")
def read_import(batch_id: str, request: Request, user: Importer):
    batch = request.app.state.content_imports.get(batch_id, user.id)
    if batch is None:
        raise ApiError(404, "未找到该导入批次。", "import_not_found")
    rows = batch.get("rows") or []
    return {**_summary(batch), "status_detail": batch["status"], "row_count": len(rows)}


@router.get("/imports/{batch_id}/errors")
def import_errors(batch_id: str, request: Request, user: Importer):
    batch = request.app.state.content_imports.get(batch_id, user.id)
    if batch is None:
        raise ApiError(404, "未找到该导入批次。", "import_not_found")
    return {"id": batch["id"], "issues": batch["issues"]}


@router.post("/imports/{batch_id}/confirm", dependencies=[Depends(same_origin)])
def confirm_import(batch_id: str, request: Request, user: Importer):
    batch = request.app.state.content_imports.get(batch_id, user.id)
    if batch is None:
        raise ApiError(404, "未找到该导入批次。", "import_not_found")
    if batch["error_count"] or batch["duplicate_count"] or not batch.get("rows"):
        raise ApiError(422, "仍有未处理的错误或重复题，不能确认导入。", "unresolved_errors")
    confirmed = request.app.state.content_imports.confirm(batch_id, user.id)
    return {
        "id": confirmed["id"],
        "status": confirmed["status"],
        "imported_count": confirmed.get("imported_count", 0),
        "review_status": "pending",
        "published": False,
    }


@router.get("/questions")
def list_questions(
    request: Request,
    user: Importer,
    review_status: str | None = None,
    standard_id: str | None = None,
    level: str | None = None,
    skill: str | None = None,
    question_type: str | None = None,
    batch_id: str | None = None,
    source_kind: str | None = None,
    published: bool | None = Query(default=None),
):
    items = request.app.state.questions.list_questions(
        {
            "review_status": review_status,
            "standard_id": standard_id,
            "level": level,
            "skill": skill,
            "question_type": question_type,
            "batch_id": batch_id,
            "source_kind": source_kind,
            "published": published,
        }
    )
    return {"items": items, "total": len(items)}


@router.get("/questions/{question_id}")
def read_question(question_id: str, request: Request, user: Importer):
    doc = request.app.state.questions.get(question_id)
    if doc is None:
        raise ApiError(404, "未找到该题目。", "question_not_found")
    return doc


@router.post("/questions/{question_id}/review", dependencies=[Depends(same_origin)])
def review_question(question_id: str, body: ReviewRequest, request: Request, user: Importer):
    return request.app.state.questions.review(
        question_id, user.id, body.action, body.comment, body.expected_version
    )


@router.post("/questions/{question_id}/publish", dependencies=[Depends(same_origin)])
def publish_question(question_id: str, body: PublishRequest, request: Request, user: Importer):
    doc = request.app.state.questions.get(question_id)
    if doc is None:
        raise ApiError(404, "未找到该题目。", "question_not_found")
    if doc.get("version") != body.expected_version:
        raise ApiError(409, "题目版本已变化，请重新加载。", "version_conflict")
    return request.app.state.questions.publish(question_id, user.id)


@router.post("/questions/{question_id}/disable", dependencies=[Depends(same_origin)])
def disable_question(question_id: str, body: DisableRequest, request: Request, user: Importer):
    return request.app.state.questions.disable(question_id, user.id, body.reason)


@router.patch("/questions/{question_id}", dependencies=[Depends(same_origin)])
def patch_question(question_id: str, body: QuestionPatch, request: Request, user: Importer):
    return request.app.state.questions.patch(
        question_id, user.id, body.expected_version, body.question
    )


@router.post("/questions/{question_id}/submit-review", dependencies=[Depends(same_origin)])
def submit_question_review(
    question_id: str, body: SubmitReviewRequest, request: Request, user: Importer
):
    return request.app.state.questions.submit_review(question_id, user.id, body.expected_version)


@router.delete("/questions/{question_id}", dependencies=[Depends(same_origin)])
def discard_question(question_id: str, request: Request, user: Importer):
    return request.app.state.questions.discard(question_id, user.id)


@router.get("/coverage")
def coverage(request: Request, _user: Importer):
    return request.app.state.questions.coverage()


@router.post("/question-generations", dependencies=[Depends(same_origin)])
def create_generation(body: GenerationRequest, request: Request, user: Importer):
    settings = getattr(request.app.state, "settings", None) or Settings()
    try:
        return JSONResponse(
            status_code=202,
            content=request.app.state.questions.create_generation(
                user.id, body.model_dump(), settings
            ),
        )
    except ValueError as exc:
        raise ApiError(422, str(exc), "invalid_generation") from None


@router.get("/question-generations/{generation_id}")
def read_generation(generation_id: str, request: Request, user: Importer):
    return request.app.state.questions.get_generation(generation_id, user.id)


@router.patch("/question-candidates/{question_id}", dependencies=[Depends(same_origin)])
def patch_candidate(question_id: str, body: QuestionPatch, request: Request, user: Importer):
    return request.app.state.questions.patch(
        question_id, user.id, body.expected_version, body.question
    )


@router.post(
    "/question-candidates/{question_id}/submit-review",
    dependencies=[Depends(same_origin)],
)
def submit_candidate(
    question_id: str, body: SubmitReviewRequest, request: Request, user: Importer
):
    return request.app.state.questions.submit_review(question_id, user.id, body.expected_version)


@router.delete("/question-candidates/{question_id}", dependencies=[Depends(same_origin)])
def discard_candidate(question_id: str, request: Request, user: Importer):
    return request.app.state.questions.discard(question_id, user.id)


@router.get("/units")
def list_units(request: Request, _user: Importer):
    stored = {
        item["unit_id"]: item
        for item in request.app.state.content_db.content_units.find()
    }
    items = []
    for unit in UNITS.values():
        record = stored.get(unit.unit_id, {})
        items.append(
            {
                "unit_id": unit.unit_id,
                "topic_id": unit.topic_id,
                "title": unit.title,
                "goal": unit.goal,
                "duration_minutes": record.get("duration_minutes", unit.duration_minutes),
                "prerequisite_ids": list(unit.prerequisite_ids),
                "review_status": record.get("review_status", unit.review_status),
                "content_version": unit.content_version,
            }
        )
    return {"items": items}


@router.patch("/units/{unit_id}", dependencies=[Depends(same_origin)])
def update_unit(unit_id: str, body: UnitStatusUpdate, request: Request, user: Importer):
    if unit_id not in UNITS:
        raise ApiError(404, "未找到该课程单元。", "unit_not_found")
    now = datetime.now(UTC).isoformat()
    request.app.state.content_db.content_units.update_one(
        {"_id": unit_id},
        {
            "$set": {
                "review_status": body.review_status,
                "reviewer_id": user.id,
                "reviewed_at": now,
            }
        },
        upsert=True,
    )
    stored = request.app.state.content_db.content_units.find_one({"_id": unit_id})
    return {
        "unit_id": unit_id,
        "review_status": stored["review_status"],
        "reviewer_id": stored.get("reviewer_id"),
        "reviewed_at": stored.get("reviewed_at"),
    }


@router.post("/quiz-attempts", dependencies=[Depends(same_origin)])
def create_quiz_attempt(body: QuizAttemptRequest, request: Request, user: User):
    try:
        get_quiz(body.quiz_id)
    except KeyError:
        raise ApiError(404, "测验不存在。", "quiz_not_found") from None
    return request.app.state.questions.start_attempt(
        user.id, body.quiz_id, body.request_id, body.count
    )


@router.get("/quiz-attempts/{attempt_id}")
def read_quiz_attempt(attempt_id: str, request: Request, user: User):
    return request.app.state.questions.get_attempt(attempt_id, user.id)


@router.put("/quiz-attempts/{attempt_id}/draft", dependencies=[Depends(same_origin)])
def save_attempt_draft(attempt_id: str, body: AttemptDraft, request: Request, user: User):
    return request.app.state.questions.save_draft(attempt_id, user.id, body.model_dump())


@router.post("/quiz-attempts/{attempt_id}/submissions", dependencies=[Depends(same_origin)])
def submit_attempt(attempt_id: str, body: SubmitUnitQuiz, request: Request, user: User):
    attempt = request.app.state.questions.get_attempt(attempt_id, user.id)
    if attempt.get("lesson_id"):
        if body.lesson_id != attempt["lesson_id"]:
            raise ApiError(409, "试卷与正文版本不匹配。", "lesson_changed")
        from app.api.endpoints.learning import submit

        return submit(attempt["quiz_id"], body, request, user)
    snapshot = request.app.state.questions.frozen_quiz(user.id, attempt["quiz_id"])
    if snapshot is None:
        raise ApiError(404, "未找到该测验实例。", "attempt_not_found")
    if snapshot.get("status") == "paused":
        raise ApiError(422, snapshot.get("pause_reason") or "本题已停用。", "attempt_paused")
    answers = {item.question_id: item.selected_index for item in body.answers}
    try:
        result = grade_quiz(snapshot, answers)
        response = request.app.state.learning.submit_quiz(
            user.id,
            attempt["quiz_id"],
            str(body.submission_id),
            body.content_version,
            answers,
            body.revision,
            quiz_snapshot=snapshot,
        )
    except ValueError as exc:
        raise ApiError(422, str(exc), "invalid_answers") from None
    request.app.state.questions.mark_submitted(user.id, attempt["quiz_id"], result)
    response["progress"] = request.app.state.learning.without_unit_history(response["progress"])
    return response


def _summary(batch: dict) -> dict:
    return {
        "id": batch["id"],
        "status": batch["status"],
        "request_id": batch.get("request_id"),
        "total": batch["total"],
        "importable": batch["importable"],
        "error_count": batch["error_count"],
        "duplicate_count": batch["duplicate_count"],
        "missing_material": batch["missing_material"],
        "pending_review": batch.get("pending_review", 0),
        "can_confirm": batch["status"] == "checked"
        and batch["error_count"] == 0
        and batch["importable"] > 0,
        "batch_id": batch["id"],
    }
