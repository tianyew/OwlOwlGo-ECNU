"""Question-bank request bodies. Answers stay on the server."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.content.bank_rules import MAX_GENERATION_COUNT


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["approve", "return"]
    comment: str = ""
    expected_version: int = Field(ge=1)


class PublishRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)


class DisableRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=1, max_length=400)


class QuestionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(ge=1)
    question: dict[str, Any]


class SubmitReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
    expected_version: int = Field(ge=1)


class GenerationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
    standard_id: str
    level: str
    skill: str
    question_type: str
    knowledge_points: list[str] = Field(min_length=1, max_length=8)
    syllabus_references: list[str] = Field(min_length=1, max_length=8)
    count: int = Field(ge=1, le=MAX_GENERATION_COUNT)
    topic_ids: list[str] = Field(default_factory=list)
    unit_ids: list[str] = Field(default_factory=list)


class QuizAttemptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
    quiz_id: str = Field(min_length=1, max_length=80)
    count: int | None = Field(default=None, ge=1, le=10)


class AttemptDraft(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: int = Field(ge=0)
    answers: list[dict[str, Any]] = Field(default_factory=list)


class UnitStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    review_status: Literal["pending", "approved", "disabled"]
