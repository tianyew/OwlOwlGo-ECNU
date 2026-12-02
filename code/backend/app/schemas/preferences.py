"""N01 learning preferences; independent from LearningState."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Level = Literal["unknown", "beginner", "basic", "intermediate"]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    goal: str
    self_reported_level: Level
    daily_minutes: int | None


class PreferencesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = Field(ge=0)
    goal: str
    self_reported_level: Level
    daily_minutes: int = Field(strict=True, ge=10, le=120)

    @field_validator("goal")
    @classmethod
    def strip_goal(cls, value: str) -> str:
        text = value.strip()
        if not 1 <= len(text) <= 200:
            raise ValueError("学习目标须为 1 到 200 字。")
        return text
