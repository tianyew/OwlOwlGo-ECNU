"""Independent assistant endpoints using the existing cookie and origin boundaries."""

from fastapi import APIRouter, Depends, Request
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from app.api.dependencies import User, same_origin
from app.schemas.companion import (
    InterventionPreferences,
    MemorySettingsUpdate,
    PracticeEvent,
    StartPractice,
)

router = APIRouter(prefix="/api/v1/learning", tags=["assistant"])


@router.post("/practice-sessions", dependencies=[Depends(same_origin)])
def start(body: StartPractice, request: Request, user: User):
    return request.app.state.companion.start(user.id, body.model_dump(mode="json"))


@router.get("/practice-sessions/current")
def current(unit_id: str, request: Request, user: User):
    return request.app.state.companion.current(user.id, unit_id)


@router.get("/practice-sessions/{session_id}")
def read(session_id: str, request: Request, user: User):
    return request.app.state.companion.read(user.id, session_id)


@router.post("/practice-sessions/{session_id}/events", dependencies=[Depends(same_origin)])
def event(session_id: str, body: PracticeEvent, request: Request, user: User):
    result = request.app.state.companion.event(user.id, session_id, body.model_dump(mode="json"))
    return JSONResponse(
        status_code=202 if result["pending"] else 200, content=jsonable_encoder(result)
    )


@router.get("/intervention-preferences")
def preferences(request: Request, user: User):
    return request.app.state.companion.preferences(user.id)


@router.put("/intervention-preferences", dependencies=[Depends(same_origin)])
def save_preferences(body: InterventionPreferences, request: Request, user: User):
    return request.app.state.companion.preferences(user.id, body.model_dump(mode="json"))


@router.get("/assistant-memory")
def memory(request: Request, user: User):
    request.app.state.companion.guard(user.id)
    return request.app.state.companion.memory.list(user.id, include_content=True)


@router.put("/assistant-memory/settings", dependencies=[Depends(same_origin)])
def memory_settings(body: MemorySettingsUpdate, request: Request, user: User):
    return request.app.state.companion.memory.settings(user.id, body.model_dump(mode="json"))


@router.delete("/assistant-memory", dependencies=[Depends(same_origin)])
def clear_memory(request: Request, user: User):
    return request.app.state.companion.memory.forget(user.id)


@router.delete("/assistant-memory/{item_id}", dependencies=[Depends(same_origin)])
def delete_memory(item_id: str, request: Request, user: User):
    return request.app.state.companion.memory.forget(user.id, item_id)
