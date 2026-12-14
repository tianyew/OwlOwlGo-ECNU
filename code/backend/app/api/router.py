"""HTTP router composition."""

from fastapi import APIRouter

from app.api.endpoints import (
    auth,
    companion,
    content,
    knowledge,
    learning,
    lessons,
    planning,
    pretest,
)

router = APIRouter()
router.include_router(auth.router)
router.include_router(learning.router)
router.include_router(planning.router)
router.include_router(knowledge.router)
router.include_router(pretest.router)
router.include_router(content.router)
router.include_router(companion.router)
router.include_router(lessons.router)
