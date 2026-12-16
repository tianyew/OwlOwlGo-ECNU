"""Bounded lesson output; generated prose never supplies formal scores or quiz answers."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]


class LessonModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class BilingualText(LessonModel):
    text: Text
    pinyin: Text
    translation: Text


class Vocabulary(LessonModel):
    word: Short
    pinyin: Short
    meaning: Short


class Grammar(LessonModel):
    explanation: Text
    examples: list[BilingualText] = Field(min_length=2, max_length=4)


class DialogueLine(BilingualText):
    speaker: Short


class Exercise(LessonModel):
    instruction: Text
    reference_answer: Text
    explanation: Text


class LessonContent(LessonModel):
    unit_id: Short
    overview: Text
    vocabulary: list[Vocabulary] = Field(min_length=3, max_length=10)
    grammar: Grammar
    passage: BilingualText
    dialogue: list[DialogueLine] = Field(min_length=4, max_length=10)
    exercises: list[Exercise] = Field(min_length=2, max_length=5)
    self_check: list[Short] = Field(min_length=2, max_length=5)


class GenerateLesson(LessonModel):
    plan_id: str = Field(min_length=1, max_length=80)
    request_id: str = Field(min_length=8, max_length=64)
    replace_lesson_id: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")


class SelectLesson(LessonModel):
    plan_id: str = Field(min_length=1, max_length=80)
    version: int = Field(ge=1)
    lesson_id: str = Field(pattern="^[a-f0-9]{64}$")
    current_lesson_id: str = Field(pattern="^[a-f0-9]{64}$")
