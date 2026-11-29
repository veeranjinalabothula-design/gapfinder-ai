from typing import Optional

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class PlanRequest(BaseModel):
    days_available: int = Field(ge=1, le=60)
    hours_per_day: float = Field(ge=0.5, le=16)


class QuizSubmission(BaseModel):
    quiz_id: str = Field(min_length=8, max_length=64)
    answers: dict[str, str]


class TutorRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    topic: Optional[str] = Field(default=None, max_length=200)
