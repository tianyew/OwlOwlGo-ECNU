"""Learner choices, version references and a retry key. All grading is server-side."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class UnitAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_id: str = Field(min_length=1, max_length=80)
    selected_index: Annotated[int, Field(strict=True, ge=0, le=3)]


class LessonQuizRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lesson_id: str = Field(pattern="^[a-f0-9]{64}$")


class SubmitUnitQuiz(BaseModel):
    model_config = ConfigDict(extra="forbid")
    submission_id: UUID
    lesson_id: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    content_version: int = Field(strict=True, ge=1)
    revision: int = Field(strict=True, ge=0)
    answers: list[UnitAnswer] = Field(min_length=1, max_length=10)


class ResetAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(strict=True, ge=0)
