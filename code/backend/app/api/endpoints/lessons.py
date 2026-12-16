"""Private generated course prose, separate from formal quizzes and bank publishing."""

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from app.api.dependencies import User, same_origin
from app.schemas.lessons import GenerateLesson, SelectLesson
from app.services import lessons

router = APIRouter(prefix="/api/v1/learning/lessons", tags=["lessons"])


@router.get("/archive/{lesson_id}")
def archive_lesson(lesson_id: str, request: Request, user: User):
    return lessons.archive(request.app, user.id, lesson_id)


@router.put("/{unit_id}/selection", dependencies=[Depends(same_origin)])
def select_lesson(unit_id: str, body: SelectLesson, request: Request, user: User):
    return lessons.select(request.app, user.id, unit_id, body)


@router.get("/{unit_id}")
def read_lesson(unit_id: str, request: Request, user: User, plan_id: str = Query(max_length=80)):
    return lessons.read(request.app, user.id, unit_id, plan_id)


@router.post("/{unit_id}/generate", dependencies=[Depends(same_origin)])
def generate_lesson(unit_id: str, body: GenerateLesson, request: Request, user: User):
    result = lessons.generate(request.app, user.id, unit_id, body)
    return JSONResponse(status_code=202 if result["status"] == "running" else 200, content=result)
