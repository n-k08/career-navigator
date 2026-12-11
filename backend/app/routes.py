import asyncio
import json
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import models as m
from . import schemas as s
from . import services as svc
from .config import DATA_DIR
from .db import SessionLocal, get_db
from .intelligence import parse_document
from .security import current_user
from .workflows import enqueue, submit

router = APIRouter(prefix="/api")


@router.post("/resumes/upload", status_code=201)
@router.post("/profile/resume", status_code=201)
async def upload_resume(
    file: UploadFile = File(...), user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    content = await file.read(10 * 1024 * 1024 + 1)
    filename = Path((file.filename or "resume").replace("\\", "/")).name[:250]
    text = parse_document(content, filename)
    storage_name = f"{uuid.uuid4()}.{filename.rsplit('.', 1)[-1].lower()}"
    (DATA_DIR / "uploads").mkdir(exist_ok=True)
    path = DATA_DIR / "uploads" / storage_name
    path.write_bytes(content)
    resume = m.Resume(user_id=user.id, filename=filename, storage_path=storage_name, text=text, analysis={})
    db.add(resume)
    try:
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise
    run = enqueue(db, user.id, "resume_uploaded", {"entity_id": resume.id})
    return {**svc.serialize(resume), "workflow_id": run.id}


@router.get("/resumes")
def resumes(
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    return [
        svc.serialize(x)
        for x in db.scalars(
            select(m.Resume)
            .where(m.Resume.user_id == user.id)
            .order_by(m.Resume.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ]


@router.get("/resumes/{resume_id}")
def resume(resume_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.serialize(svc.owned(db, m.Resume, resume_id, user.id))


@router.get("/resumes/{resume_id}/file")
def resume_file(resume_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    resume = svc.owned(db, m.Resume, resume_id, user.id)
    path = DATA_DIR / "uploads" / resume.storage_path
    if not path.is_file():
        raise HTTPException(404, "Original file is unavailable")
    return FileResponse(
        path,
        filename=resume.filename,
        media_type="application/pdf"
        if resume.filename.lower().endswith(".pdf")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@router.delete("/resumes/{resume_id}")
def delete_resume(resume_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    from .workflows import checkpointer, user_lock

    with user_lock(user.id):
        resume = svc.owned(db, m.Resume, resume_id, user.id)
        path = DATA_DIR / "uploads" / resume.storage_path
        # Remove workflow snapshots and memory containing this resume's original text.
        for run in db.scalars(select(m.AgentRun).where(m.AgentRun.user_id == user.id)):
            if run.payload.get("entity_id") == resume_id:
                with checkpointer() as saver:
                    saver.delete_thread(f"{user.id}:{run.id}")
                db.delete(run)
        for memory in db.scalars(select(m.CareerMemory).where(m.CareerMemory.user_id == user.id)):
            if memory.context.get("resume_id") == resume_id:
                db.delete(memory)
        db.delete(resume)
        db.commit()
        path.unlink(missing_ok=True)
    return {
        "ok": True,
        "note": "Original and resume versions removed. Extracted profile entries remain editable in My Profile.",
    }


@router.post("/resumes/{resume_id}/analyze")
def analyze(resume_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    svc.owned(db, m.Resume, resume_id, user.id)
    return svc.serialize(enqueue(db, user.id, "resume_uploaded", {"entity_id": resume_id}))


@router.post("/resumes/{resume_id}/optimize")
def optimize(
    resume_id: str, body: s.OptimizeInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    result = svc.optimize_resume(db, user.id, resume_id, body.job_id)
    db.commit()
    return result


@router.get("/resumes/{resume_id}/versions")
def versions(resume_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    svc.owned(db, m.Resume, resume_id, user.id)
    return [
        svc.serialize(x)
        for x in db.scalars(
            select(m.ResumeVersion)
            .where(m.ResumeVersion.resume_id == resume_id, m.ResumeVersion.user_id == user.id)
            .order_by(m.ResumeVersion.created_at.desc())
        )
    ]


@router.post("/jobs/import", status_code=201)
def import_job(body: s.JobInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    job, created = svc.import_job(db, user.id, body)
    run = enqueue(db, user.id, "job_imported", {"entity_id": job.id}) if created else None
    return {**svc.job_data(db, job), "created": created, "workflow_id": run.id if run else None}


@router.post("/jobs/search")
def search(body: s.SearchInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    if body.provider != "stored":
        from .providers import PROVIDERS

        jobs = PROVIDERS[body.provider].search(body.query, body.location)
        return {
            "items": jobs,
            "source": "Arbeitnow",
            "note": "Public feed, primarily Europe. Import a listing to analyze it. Availability must be confirmed at the source.",
        }
    statement = select(m.Job).where(m.Job.user_id == user.id)
    if body.query:
        statement = statement.where(m.Job.title.icontains(body.query, autoescape=True))
    if body.location:
        statement = statement.where(m.Job.location.icontains(body.location, autoescape=True))
    return {"items": [svc.job_data(db, job) for job in db.scalars(statement.limit(100))]}


@router.get("/jobs")
def jobs(
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    saved: bool = False,
    experience: float | None = Query(None, ge=0),
    q: str = "",
):
    statement = select(m.Job).where(m.Job.user_id == user.id)
    if saved:
        statement = statement.where(m.Job.saved.is_(True))
    if experience is not None:
        statement = statement.where(m.Job.min_experience <= experience)
    if q:
        statement = statement.where(m.Job.title.icontains(q[:160], autoescape=True))
    items = [
        svc.job_data(db, job)
        for job in db.scalars(statement.order_by(m.Job.created_at.desc()).offset(offset).limit(limit))
    ]
    return sorted(items, key=lambda x: x["match"]["score"] if x["match"] else -1, reverse=True)


@router.get("/jobs/{job_id}")
def job(job_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.job_data(db, svc.owned(db, m.Job, job_id, user.id))


@router.post("/jobs/{job_id}/match")
def match(job_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    result = svc.match_job(db, user.id, job_id)
    db.commit()
    return result


@router.post("/jobs/{job_id}/save")
def save_job(job_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    job = svc.owned(db, m.Job, job_id, user.id)
    job.saved = not job.saved
    db.commit()
    return svc.job_data(db, job)


@router.get("/skills")
def skills(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.candidate_skills(db, user.id)


@router.get("/skill-gaps")
def skill_gaps(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.gaps_data(db, user.id)


@router.post("/skill-gaps/analyze")
def analyze_gaps(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.serialize(enqueue(db, user.id, "profile_updated", {}))


@router.get("/learning/roadmap")
def roadmap(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.roadmap_data(db, user.id)


@router.post("/learning/roadmap")
def generate_roadmap(
    body: s.RoadmapInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    result = svc.create_roadmap(db, user.id, body.job_id)
    db.commit()
    return result


@router.put("/learning/modules/{module_id}/progress")
def progress(
    module_id: str, body: s.ProgressInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    result = svc.update_progress(db, user.id, module_id, body)
    db.commit()
    enqueue(db, user.id, "learning_updated", {"entity_id": module_id})
    return result


@router.post("/interviews/start")
def start_interview(
    body: s.InterviewInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    from .interviews import start_interview

    result = start_interview(db, user.id, body)
    db.commit()
    return result


@router.get("/interviews/history")
def interview_history(
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
):
    return [
        svc.serialize(x)
        for x in db.scalars(
            select(m.InterviewSession)
            .where(m.InterviewSession.user_id == user.id)
            .order_by(m.InterviewSession.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ]


@router.get("/interviews/{session_id}")
def interview(session_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    from .interviews import interview_data

    return interview_data(db, user.id, session_id)


@router.post("/interviews/{session_id}/answer")
def answer(
    session_id: str, body: s.AnswerInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    from .interviews import answer_question

    result = answer_question(db, user.id, session_id, body)
    db.commit()
    return result


@router.post("/interviews/{session_id}/evaluate")
def evaluate(session_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    from .interviews import complete_interview

    result = complete_interview(db, user.id, session_id)
    db.commit()
    enqueue(db, user.id, "interview_completed", {"entity_id": session_id})
    return result


def application_data(db, app):
    return {
        **svc.serialize(app),
        "job": svc.job_data(db, svc.owned(db, m.Job, app.job_id, app.user_id)),
        "events": [
            svc.serialize(e)
            for e in db.scalars(
                select(m.ApplicationEvent)
                .where(m.ApplicationEvent.application_id == app.id, m.ApplicationEvent.user_id == app.user_id)
                .order_by(m.ApplicationEvent.created_at.desc())
            )
        ],
    }


@router.post("/applications", status_code=201)
def create_application(
    body: s.ApplicationInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)
):
    svc.owned(db, m.Job, body.job_id, user.id)
    if body.resume_version_id:
        svc.owned(db, m.ResumeVersion, body.resume_version_id, user.id)
    existing = db.scalar(
        select(m.Application).where(m.Application.user_id == user.id, m.Application.job_id == body.job_id)
    )
    if existing:
        return application_data(db, existing)
    app = m.Application(user_id=user.id, **body.model_dump())
    db.add(app)
    db.flush()
    db.add(m.ApplicationEvent(user_id=user.id, application_id=app.id, text="Opportunity added to tracker."))
    db.commit()
    enqueue(db, user.id, "application_prepared", {"entity_id": app.id})
    return application_data(db, app)


@router.get("/applications")
def applications(
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=100),
):
    return [
        application_data(db, x)
        for x in db.scalars(
            select(m.Application)
            .where(m.Application.user_id == user.id)
            .order_by(m.Application.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ]


@router.put("/applications/{application_id}")
def update_application(
    application_id: str,
    body: s.ApplicationUpdate,
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    app = svc.owned(db, m.Application, application_id, user.id)
    if body.resume_version_id:
        svc.owned(db, m.ResumeVersion, body.resume_version_id, user.id)
    if body.status and body.status != app.status:
        db.add(
            m.ApplicationEvent(
                user_id=user.id,
                application_id=app.id,
                text=f"Status changed from {app.status} to {body.status}.",
            )
        )
    for key, value in body.model_dump(exclude_unset=True).items():
        if key == "status" and value is None:
            continue
        if key in ["notes", "materials"] and value is None:
            continue
        setattr(app, key, value)
    db.commit()
    return application_data(db, app)


@router.post("/applications/{application_id}/events")
def application_event(
    application_id: str,
    body: s.EventInput,
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    svc.owned(db, m.Application, application_id, user.id)
    event = m.ApplicationEvent(user_id=user.id, application_id=application_id, text=body.text)
    db.add(event)
    db.commit()
    return svc.serialize(event)


@router.post("/agents/workflow")
def workflow(body: s.WorkflowInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    models = {
        "resume_uploaded": m.Resume,
        "job_imported": m.Job,
        "interview_completed": m.InterviewSession,
        "application_prepared": m.Application,
        "learning_updated": m.LearningModule,
    }
    if body.trigger in models:
        svc.owned(db, models[body.trigger], body.entity_id or "", user.id)
    return svc.serialize(enqueue(db, user.id, body.trigger, {"entity_id": body.entity_id}))


@router.get("/agents/activity")
def activity(
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
):
    return [
        svc.serialize(x)
        for x in db.scalars(
            select(m.AgentRun)
            .where(m.AgentRun.user_id == user.id)
            .order_by(m.AgentRun.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
    ]


@router.get("/agents/workflow/{run_id}")
def workflow_status(run_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.serialize(svc.owned(db, m.AgentRun, run_id, user.id))


@router.post("/agents/workflow/{run_id}/retry")
def retry_workflow(run_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    run = svc.owned(db, m.AgentRun, run_id, user.id)
    if run.status != "failed":
        raise HTTPException(409, "Only failed workflows can be retried")
    run.status = "queued"
    run.error = None
    db.commit()
    submit(run.id)
    return svc.serialize(run)


@router.get("/agents/workflow/{run_id}/events")
def workflow_events(run_id: str, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    svc.owned(db, m.AgentRun, run_id, user.id)

    async def stream():
        last = ""
        for _ in range(120):
            with SessionLocal() as session:
                run = session.scalar(
                    select(m.AgentRun).where(m.AgentRun.id == run_id, m.AgentRun.user_id == user.id)
                )
                if not run:
                    break
                data = json.dumps(jsonable_encoder(svc.serialize(run)))
                if data != last:
                    yield f"data: {data}\n\n"
                    last = data
                else:
                    yield ": heartbeat\n\n"
                if run.status in ["completed", "failed"]:
                    break
            await asyncio.sleep(1)

    return StreamingResponse(stream(), media_type="text/event-stream")


@router.get("/dashboard/readiness")
def readiness(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.readiness(db, user.id)


@router.get("/dashboard/recommendations")
def recommendations(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    records = db.execute(
        select(m.Job)
        .join(m.JobMatch, m.JobMatch.job_id == m.Job.id)
        .where(m.Job.user_id == user.id, m.JobMatch.user_id == user.id)
        .order_by(m.JobMatch.score.desc())
        .limit(5)
    ).scalars()
    return [svc.job_data(db, x) for x in records]


@router.get("/dashboard/overview")
def overview(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    roadmaps = svc.roadmap_data(db, user.id)
    modules = [mod for roadmap in roadmaps for mod in roadmap["modules"]]
    return {
        "readiness": svc.readiness(db, user.id),
        "counts": {
            model.__tablename__: db.scalar(
                select(func.count()).select_from(model).where(model.user_id == user.id)
            )
            for model in [m.Job, m.Resume, m.Application, m.InterviewSession]
        },
        "learning": {
            "total": len(modules),
            "completed": sum(bool(mod["progress"] and mod["progress"]["completed"]) for mod in modules),
        },
        "applications": applications(user, db, 0, 5),
        "recommendations": recommendations(user, db),
        "gaps": svc.gaps_data(db, user.id)[:8],
        "activity": activity(user, db, 0, 5),
        "notifications": [
            svc.serialize(x)
            for x in db.scalars(
                select(m.Notification)
                .where(m.Notification.user_id == user.id)
                .order_by(m.Notification.created_at.desc())
                .limit(10)
            )
        ],
    }


@router.get("/settings")
def settings(user: m.User = Depends(current_user)):
    from .llm import configuration

    return {
        **configuration(),
        "database": "PostgreSQL"
        if os.getenv("DATABASE_URL", "").startswith("postgresql")
        else "SQLite local development",
        "upload_limit_mb": 10,
    }


@router.get("/memory/search")
def memory_search(
    q: str = Query(min_length=2, max_length=300),
    user: m.User = Depends(current_user),
    db: Session = Depends(get_db),
):
    from sqlalchemy import text

    from .matching import embed, similarity

    vector = embed(q)
    if db.bind.dialect.name == "postgresql" and vector and len(vector) == 384:
        rows = (
            db.execute(
                text(
                    "SELECT id, kind, content, context FROM career_memory WHERE user_id=:uid AND vector_embedding IS NOT NULL ORDER BY vector_embedding <=> CAST(:v AS vector) LIMIT 5"
                ),
                {"uid": user.id, "v": json.dumps(vector)},
            )
            .mappings()
            .all()
        )
        return {"method": "pgvector cosine retrieval (384 dimensions)", "items": [dict(r) for r in rows]}
    memories = db.scalars(
        select(m.CareerMemory)
        .where(m.CareerMemory.user_id == user.id)
        .order_by(m.CareerMemory.updated_at.desc())
        .limit(200)
    ).all()
    ranked = sorted(
        [
            {
                "id": item.id,
                "kind": item.kind,
                "content": item.content,
                "similarity": similarity(q, item.content)[0],
            }
            for item in memories
        ],
        key=lambda item: item["similarity"],
        reverse=True,
    )[:5]
    return {"method": "Local text similarity fallback", "items": ranked}
