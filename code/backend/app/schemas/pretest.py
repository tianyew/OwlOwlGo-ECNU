"""Request contracts for independently versioned pretest attempts."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StrictInt

TextAnswer = Annotated[str, Field(strict=True, max_length=400)]
Revision = Annotated[int, Field(strict=True, ge=0)]


class PretestRevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: Revision


class PretestDraft(PretestRevision):
    current: Revision
    answers: dict[str, StrictInt | TextAnswer | None] = Field(max_length=60)
