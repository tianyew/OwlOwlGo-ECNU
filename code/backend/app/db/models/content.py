"""MongoDB document shapes for learning content. IDs are UUID strings; no DBRefs."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

Level = Literal["unknown", "beginner", "basic", "intermediate"]
PlanStatus = Literal["candidate", "accepted", "history"]
ImportStatus = Literal["checked", "imported"]


class LearningPreferenceDoc(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_id: str
    version: int = Field(ge=0)
    goal: str
    self_reported_level: Level
    daily_minutes: int | None
    updated_at: datetime | None = None
    schema_version: int = 1


class StudyPlanDoc(BaseModel):
    """Embedded days/units live on this document; related users are matched in queries."""

    model_config = ConfigDict(extra="allow")
    plan_id: str
    user_id: str
    status: PlanStatus
    version: int | None = None
    topic_id: str
    goal: str
    daily_minutes: int
    source_versions: dict[str, Any]
    days: list[dict[str, Any]]
    units: list[dict[str, Any]]
    diff: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
    accepted_at: str | None = None
    policy_label: str | None = None
    request_id: str | None = None
    fingerprint: str | None = None
    accept_request_id: str | None = None
    explanation: dict[str, Any] | None = None
    schema_version: int = 1


ReviewStatus = Literal["draft", "pending", "approved", "returned", "disabled", "discarded"]
UnitReviewStatus = Literal["pending", "approved", "disabled"]
AttemptStatus = Literal["active", "submitted", "paused"]


class ContentQuestionDoc(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    author_id: str
    review_status: ReviewStatus
    published: bool = False
    version: int = Field(ge=1)
    source_kind: str
    schema_version: int = 1


class ContentGenerationDoc(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    user_id: str
    request_id: str
    status: str
    requested_count: int
    schema_version: int = 1


class ContentQuizAttemptDoc(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    user_id: str
    quiz_id: str
    status: AttemptStatus
    questions: list[dict[str, Any]]
    schema_version: int = 1


class ContentUnitDoc(BaseModel):
    model_config = ConfigDict(extra="allow")
    unit_id: str
    topic_id: str
    review_status: UnitReviewStatus
    duration_minutes: int
    schema_version: int = 1


class ContentImportBatchDoc(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    user_id: str
    request_id: str
    fingerprint: str
    status: ImportStatus
    total: int
    importable: int
    error_count: int
    duplicate_count: int
    missing_material: int
    issues: list[dict[str, Any]] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    created_at: str
    imported_count: int = 0
    schema_version: int = 1
