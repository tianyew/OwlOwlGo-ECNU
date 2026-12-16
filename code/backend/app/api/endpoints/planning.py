"""Learning preferences and candidate study plans. Does not call RAG or memory."""

from fastapi import APIRouter, Depends, Request

from app.api.dependencies import User, same_origin
from app.core.config import Settings
from app.core.errors import ApiError
from app.schemas.plans import AcceptRequest, ExplanationRequest, PlanPosition, ProposalRequest
from app.schemas.preferences import PreferencesUpdate
from app.services import planning as service

router = APIRouter(prefix="/api/v1/learning", tags=["planning"])


@router.get("/preferences")
def get_preferences(request: Request, user: User):
    return request.app.state.preferences.get(user.id)


@router.put("/preferences", dependencies=[Depends(same_origin)])
def put_preferences(body: PreferencesUpdate, request: Request, user: User):
    return request.app.state.preferences.save(user.id, body)


@router.get("/plans/current")
def current_plan(request: Request, user: User):
    return service.ensure_legacy(request.app, user.id)


@router.get("/plans/library")
def library(request: Request, user: User):
    return service.course_library(request.app, user.id)


@router.put("/plans/{plan_id}/position", dependencies=[Depends(same_origin)])
def position(plan_id: str, body: PlanPosition, request: Request, user: User):
    if not request.app.state.plans.set_position(user.id, plan_id, body.version, body.unit_id):
        raise ApiError(409, "当前计划已变化，请重新打开课程。", "plan_base_stale")
    return {"unit_id": body.unit_id}


@router.post("/plans/{plan_id}/restore", dependencies=[Depends(same_origin)])
def restore(plan_id: str, body: AcceptRequest, request: Request, user: User):
    return service.accept(request.app, user.id, plan_id, body, restore=True)


@router.get("/plans/{plan_id}")
def read_plan(plan_id: str, request: Request, user: User):
    plan = request.app.state.plans.get(user.id, plan_id)
    if plan is None:
        raise ApiError(404, "未找到该学习安排。", "plan_not_found")
    return service.public_plan(plan)


@router.post("/plans/proposals", dependencies=[Depends(same_origin)])
def create_proposal(body: ProposalRequest, request: Request, user: User):
    return service.propose(request.app, user.id, body)


@router.post("/plans/{plan_id}/explanation", dependencies=[Depends(same_origin)])
def create_explanation(
    plan_id: str, body: ExplanationRequest, request: Request, user: User
):
    settings = getattr(request.app.state, "settings", None) or Settings()
    return service.explain(request.app, user.id, plan_id, body, settings)


@router.post("/plans/{plan_id}/accept", dependencies=[Depends(same_origin)])
def accept_plan(plan_id: str, body: AcceptRequest, request: Request, user: User):
    return service.accept(request.app, user.id, plan_id, body)
