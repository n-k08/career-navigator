from typing import Literal

from pydantic import BaseModel, Field, field_validator


class Register(BaseModel):
    email: str = Field(min_length=5, max_length=254, pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
    password: str = Field(min_length=10, max_length=128)
    name: str = Field(min_length=1, max_length=120)


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=128)


class ProfileInput(BaseModel):
    name: str = Field(max_length=120)
    headline: str = Field(default="", max_length=240)
    location: str = Field(default="", max_length=160)
    summary: str = Field(default="", max_length=5000)
    experience_years: float = Field(default=0, ge=0, le=70)
    education: list[str] = Field(default_factory=list, max_length=30)
    experience: list[str] = Field(default_factory=list, max_length=50)
    projects: list[str] = Field(default_factory=list, max_length=50)
    certifications: list[str] = Field(default_factory=list, max_length=50)
    target_roles: list[str] = Field(default_factory=list, max_length=10)
    locations: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=150)
    remote: bool = True
    hours_per_week: int = Field(default=6, ge=1, le=60)
    weights: dict[str, float] | None = None

    @field_validator("weights")
    @classmethod
    def validate_weights(cls, value):
        keys = {"required", "preferred", "experience", "education", "location", "role"}
        if value is not None and (
            set(value) != keys
            or any(v < 0 or v > 1 for v in value.values())
            or abs(sum(value.values()) - 1) > 0.001
        ):
            raise ValueError("Supply all six weights between 0 and 1 summing to 1")
        return value


class JobInput(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    company: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=30, max_length=50000)
    location: str = Field(default="", max_length=200)
    job_type: str = Field(default="Full time", max_length=80)
    url: str = Field(default="", max_length=2000)
    required_skills: list[str] = Field(default_factory=list, max_length=100)
    preferred_skills: list[str] = Field(default_factory=list, max_length=100)
    min_experience: float = Field(default=0, ge=0, le=50)
    education: str = Field(default="", max_length=200)

    @field_validator("url")
    @classmethod
    def safe_url(cls, value):
        if value and not value.startswith(("https://", "http://")):
            raise ValueError("Use an http or https URL")
        return value


class SearchInput(BaseModel):
    query: str = Field(default="", max_length=160)
    location: str = Field(default="", max_length=160)
    provider: Literal["stored", "arbeitnow"] = "stored"


class WorkflowInput(BaseModel):
    trigger: Literal[
        "resume_uploaded",
        "job_imported",
        "profile_updated",
        "learning_updated",
        "interview_completed",
        "application_prepared",
    ]
    entity_id: str | None = None


class RoadmapInput(BaseModel):
    job_id: str | None = None


class ProgressInput(BaseModel):
    completed: bool
    evidence: str = Field(default="", max_length=5000)
    quiz_answer: str = Field(default="", max_length=5000)


class InterviewInput(BaseModel):
    role: str = Field(min_length=2, max_length=160)
    category: Literal[
        "Technical",
        "Programming fundamentals",
        "Machine Learning",
        "Data Science",
        "SQL",
        "Python",
        "DSA",
        "DevOps",
        "Behavioral",
        "HR",
    ] = "Technical"
    difficulty: Literal["Beginner", "Intermediate", "Advanced"] = "Intermediate"


class AnswerInput(BaseModel):
    question_id: str
    answer: str = Field(min_length=5, max_length=10000)


STATUSES = Literal[
    "Saved", "Preparing", "Applied", "Assessment", "Interview", "Offer", "Rejected", "Withdrawn"
]


class ApplicationInput(BaseModel):
    job_id: str
    resume_version_id: str | None = None


class ApplicationUpdate(BaseModel):
    resume_version_id: str | None = None
    status: STATUSES | None = None
    notes: str | None = Field(default=None, max_length=10000)
    interview_at: str | None = None
    follow_up_at: str | None = None
    materials: dict[str, str] | None = None

    @field_validator("interview_at", "follow_up_at")
    @classmethod
    def valid_date(cls, value):
        if value:
            from datetime import datetime

            datetime.fromisoformat(value.replace("Z", "+00:00"))
        return value


class EventInput(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class OptimizeInput(BaseModel):
    job_id: str


class ExtractedProfile(BaseModel):
    name: str = ""
    education: list[str] = Field(default_factory=list)
    experience: list[str] = Field(default_factory=list)
    projects: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
