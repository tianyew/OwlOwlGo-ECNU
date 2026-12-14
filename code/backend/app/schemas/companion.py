"""Assistant inputs: clients select actions, never help levels or reference answers."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StartPractice(StrictModel):
    request_id: UUID
    unit_id: str = Field(min_length=1, max_length=128)
    content_version: int = Field(strict=True, ge=1)


class PracticeEvent(StrictModel):
    event_id: UUID
    revision: int = Field(strict=True, ge=0)
    question_id: str = Field(min_length=1, max_length=128)
    action: Literal[
        "answer",
        "hint",
        "explain",
        "example",
        "scenario",
        "chat",
        "select_question",
        "pause",
        "new_topic",
    ]
    selected_index: int | None = Field(default=None, strict=True, ge=0)
    message: str = Field(default="", max_length=1000)

    @model_validator(mode="after")
    def action_fields(self):
        if (self.action == "answer") != (self.selected_index is not None):
            raise ValueError("Only answer requires selected_index")
        if self.action == "chat" and not self.message.strip():
            raise ValueError("Chat requires a message")
        if self.action != "chat" and self.message:
            raise ValueError("Only chat accepts a message")
        return self


class InterventionPreferences(StrictModel):
    version: int = Field(strict=True, ge=0)
    proactive_hints: bool = Field(strict=True)


class MemorySettingsUpdate(StrictModel):
    version: int = Field(strict=True, ge=0)
    enabled: bool = Field(strict=True)
    explanation_language: Literal["zh", "en"]
    show_pinyin: bool = Field(strict=True)
    more_examples: bool = Field(strict=True)
