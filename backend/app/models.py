import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def now():
    return datetime.now(timezone.utc)


class Entity:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Owned(Entity):
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)


class User(Entity, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(254), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(Text)
    name: Mapped[str] = mapped_column(String(120))


class RefreshToken(Owned, Base):
    __tablename__ = "refresh_tokens"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Profile(Owned, Base):
    __tablename__ = "candidate_profiles"
    __table_args__ = (UniqueConstraint("user_id"),)
    name: Mapped[str] = mapped_column(String(120), default="")
    headline: Mapped[str] = mapped_column(String(240), default="")
    location: Mapped[str] = mapped_column(String(160), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    experience_years: Mapped[float] = mapped_column(Float, default=0)
    education: Mapped[list] = mapped_column(JSON, default=list)
    experience: Mapped[list] = mapped_column(JSON, default=list)
    projects: Mapped[list] = mapped_column(JSON, default=list)
    certifications: Mapped[list] = mapped_column(JSON, default=list)


class Preference(Owned, Base):
    __tablename__ = "career_preferences"
    __table_args__ = (UniqueConstraint("user_id"),)
    locations: Mapped[list] = mapped_column(JSON, default=list)
    remote: Mapped[bool] = mapped_column(Boolean, default=True)
    hours_per_week: Mapped[int] = mapped_column(Integer, default=6)
    weights: Mapped[dict] = mapped_column(
        JSON,
        default=lambda: {
            "required": 0.4,
            "preferred": 0.15,
            "experience": 0.15,
            "education": 0.1,
            "location": 0.1,
            "role": 0.1,
        },
    )


class TargetRole(Owned, Base):
    __tablename__ = "target_roles"
    title: Mapped[str] = mapped_column(String(160))


class Resume(Owned, Base):
    __tablename__ = "resumes"
    filename: Mapped[str] = mapped_column(String(250))
    storage_path: Mapped[str] = mapped_column(Text)
    text: Mapped[str] = mapped_column(Text)
    analysis: Mapped[dict] = mapped_column(JSON, default=dict)


class ResumeVersion(Owned, Base):
    __tablename__ = "resume_versions"
    resume_id: Mapped[str] = mapped_column(ForeignKey("resumes.id", ondelete="CASCADE"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    content: Mapped[str] = mapped_column(Text)
    suggestions: Mapped[list] = mapped_column(JSON, default=list)


class Skill(Entity, Base):
    __tablename__ = "skills"
    name: Mapped[str] = mapped_column(String(100), unique=True)
    aliases: Mapped[list] = mapped_column(JSON, default=list)


class CandidateSkill(Owned, Base):
    __tablename__ = "candidate_skills"
    __table_args__ = (UniqueConstraint("user_id", "skill_id"),)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(40), default="claimed")
    evidence: Mapped[list] = mapped_column(JSON, default=list)


class Company(Entity, Base):
    __tablename__ = "companies"
    name: Mapped[str] = mapped_column(String(200), unique=True)


class Job(Owned, Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("user_id", "fingerprint"),)
    company_id: Mapped[str | None] = mapped_column(ForeignKey("companies.id", ondelete="SET NULL"))
    company: Mapped[str] = mapped_column(String(200))
    title: Mapped[str] = mapped_column(String(200))
    location: Mapped[str] = mapped_column(String(200), default="")
    job_type: Mapped[str] = mapped_column(String(80), default="Full time")
    description: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(80), default="Manual import")
    fingerprint: Mapped[str] = mapped_column(String(64))
    min_experience: Mapped[float] = mapped_column(Float, default=0)
    education: Mapped[str] = mapped_column(String(200), default="")
    saved: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[str | None] = mapped_column(String(80))


class JobSkill(Entity, Base):
    __tablename__ = "job_skills"
    __table_args__ = (UniqueConstraint("job_id", "skill_id"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    required: Mapped[bool] = mapped_column(Boolean, default=True)


class JobMatch(Owned, Base):
    __tablename__ = "job_matches"
    __table_args__ = (UniqueConstraint("user_id", "job_id"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    score: Mapped[float] = mapped_column(Float)
    breakdown: Mapped[dict] = mapped_column(JSON)


class SkillGap(Owned, Base):
    __tablename__ = "skill_gaps"
    __table_args__ = (UniqueConstraint("user_id", "job_id", "skill_id"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(40))
    priority: Mapped[str] = mapped_column(String(20))
    recommendation: Mapped[str] = mapped_column(Text)


class Roadmap(Owned, Base):
    __tablename__ = "learning_roadmaps"
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))


class LearningModule(Owned, Base):
    __tablename__ = "learning_modules"
    roadmap_id: Mapped[str] = mapped_column(
        ForeignKey("learning_roadmaps.id", ondelete="CASCADE"), index=True
    )
    skill_id: Mapped[str] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    week: Mapped[int] = mapped_column(Integer)
    objective: Mapped[str] = mapped_column(Text)
    prerequisites: Mapped[list] = mapped_column(JSON, default=list)
    resources: Mapped[list] = mapped_column(JSON)
    exercise: Mapped[str] = mapped_column(Text)
    hours: Mapped[int] = mapped_column(Integer, default=4)
    criteria: Mapped[str] = mapped_column(Text)
    quiz: Mapped[dict] = mapped_column(JSON, default=dict)


class LearningProgress(Owned, Base):
    __tablename__ = "learning_progress"
    __table_args__ = (UniqueConstraint("user_id", "module_id"),)
    module_id: Mapped[str] = mapped_column(ForeignKey("learning_modules.id", ondelete="CASCADE"))
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    evidence: Mapped[str] = mapped_column(Text, default="")
    assessment: Mapped[dict] = mapped_column(JSON, default=dict)


class InterviewSession(Owned, Base):
    __tablename__ = "interview_sessions"
    role: Mapped[str] = mapped_column(String(160))
    category: Mapped[str] = mapped_column(String(80))
    difficulty: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(40), default="active")
    evaluation: Mapped[dict] = mapped_column(JSON, default=dict)


class InterviewQuestion(Owned, Base):
    __tablename__ = "interview_questions"
    session_id: Mapped[str] = mapped_column(
        ForeignKey("interview_sessions.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text)
    concepts: Mapped[list] = mapped_column(JSON)
    skill: Mapped[str] = mapped_column(String(100))


class InterviewAnswer(Owned, Base):
    __tablename__ = "interview_answers"
    __table_args__ = (UniqueConstraint("user_id", "question_id"),)
    question_id: Mapped[str] = mapped_column(ForeignKey("interview_questions.id", ondelete="CASCADE"))
    answer: Mapped[str] = mapped_column(Text)


class InterviewFeedback(Owned, Base):
    __tablename__ = "interview_feedback"
    __table_args__ = (UniqueConstraint("user_id", "answer_id"),)
    answer_id: Mapped[str] = mapped_column(ForeignKey("interview_answers.id", ondelete="CASCADE"))
    rubric: Mapped[dict] = mapped_column(JSON)
    feedback: Mapped[str] = mapped_column(Text)


class Application(Owned, Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("user_id", "job_id"),)
    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    resume_version_id: Mapped[str | None] = mapped_column(
        ForeignKey("resume_versions.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(40), default="Saved")
    notes: Mapped[str] = mapped_column(Text, default="")
    interview_at: Mapped[str | None] = mapped_column(String(80))
    follow_up_at: Mapped[str | None] = mapped_column(String(80))
    materials: Mapped[dict] = mapped_column(JSON, default=dict)


class ApplicationEvent(Owned, Base):
    __tablename__ = "application_events"
    application_id: Mapped[str] = mapped_column(ForeignKey("applications.id", ondelete="CASCADE"), index=True)
    text: Mapped[str] = mapped_column(Text)


class AgentRun(Owned, Base):
    __tablename__ = "agent_runs"
    trigger: Mapped[str] = mapped_column(String(80))
    status: Mapped[str] = mapped_column(String(40), default="queued")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    state: Mapped[dict] = mapped_column(JSON, default=dict)
    events: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(Text)


class CareerMemory(Owned, Base):
    __tablename__ = "career_memory"
    kind: Mapped[str] = mapped_column(String(80))
    content: Mapped[str] = mapped_column(Text)
    context: Mapped[dict] = mapped_column(JSON, default=dict)
    # Portable JSON embedding for local mode; PostgreSQL vector index is added in migration 0002.
    embedding: Mapped[list | None] = mapped_column(JSON)


class Notification(Owned, Base):
    __tablename__ = "notifications"
    message: Mapped[str] = mapped_column(Text)
    read: Mapped[bool] = mapped_column(Boolean, default=False)


Index("ix_agent_runs_recovery", AgentRun.status, AgentRun.created_at)
