"""N03 candidate and accepted study plans."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Topic = Literal["travel", "daily", "campus", "poetry"]


class ProposalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
    topic_id: Topic
    diagnosis_id: str = Field(min_length=1, max_length=80)
    preferences_version: int = Field(ge=1)
    base_plan_version: int = Field(ge=0)


class AcceptRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
    base_plan_version: int = Field(ge=0)
    revision: int = Field(ge=0)
    confirm_switch: bool = False


class PlanPosition(BaseModel):
    version: int = Field(ge=1)
    unit_id: str = Field(min_length=1, max_length=128)


class ExplanationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: str = Field(min_length=8, max_length=64)
