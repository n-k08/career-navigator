import hashlib
import json
import math
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from . import models as m
from .intelligence import ONTOLOGY, analyze_resume, canonical, infer_job_requirements
from .matching import embed, score_match
from .schemas import JobInput


def serialize(record):
    result = {
        col.name: getattr(record, col.name)
        for col in record.__table__.columns
        if col.name not in ["password_hash", "storage_path", "token_hash", "vector_embedding"]
    }
    # SQLite drops timezone metadata; persisted timestamps are always UTC.
    return {
        key: value.replace(tzinfo=timezone.utc)
        if isinstance(value, datetime) and value.tzinfo is None
        else value
        for key, value in result.items()
    }


def owned(db: Session, model, entity_id: str, user_id: str):
    record = db.scalar(select(model).where(model.id == entity_id, model.user_id == user_id))
    if not record:
        raise HTTPException(404, "Item not found")
    return record


def ensure_skill(db, name):
    name = canonical(name)
    result = db.scalar(select(m.Skill).where(func.lower(m.Skill.name) == name.lower()))
    if result:
        return result
    result = m.Skill(name=name, aliases=ONTOLOGY.get(name, []))
    # Concurrent imports may discover the same global skill.
    from sqlalchemy.exc import IntegrityError

    try:
        with db.begin_nested():
            db.add(result)
            db.flush()
        return result
    except IntegrityError:
        return db.scalar(select(m.Skill).where(m.Skill.name == name))


def candidate_skills(db, user_id):
    return [
        {**serialize(cs), "name": skill.name}
        for cs, skill in db.execute(
            select(m.CandidateSkill, m.Skill)
            .join(m.Skill, m.Skill.id == m.CandidateSkill.skill_id)
            .where(m.CandidateSkill.user_id == user_id)
        ).all()
    ]


def profile_data(db, user_id):
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user_id))
    preference = db.scalar(select(m.Preference).where(m.Preference.user_id == user_id))
    return {
        **serialize(profile),
        "preferences": serialize(preference),
        "target_roles": list(db.scalars(select(m.TargetRole.title).where(m.TargetRole.user_id == user_id))),
        "skills": candidate_skills(db, user_id),
    }


def remember(db, user_id, kind, content, context=None):
    # Idempotent upsert by user, kind and context (workflow side effects share one transaction).
    context = context or {}
    candidates = db.scalars(
        select(m.CareerMemory).where(m.CareerMemory.user_id == user_id, m.CareerMemory.kind == kind)
    ).all()
    memory = next((x for x in candidates if x.context == context), None)
    vector = embed(content)
    if memory is None:
        memory = m.CareerMemory(
            user_id=user_id, kind=kind, content=content, context=context, embedding=vector
        )
        db.add(memory)
    else:
        memory.content = content
        memory.embedding = vector
    db.flush()
    if db.bind.dialect.name == "postgresql" and vector and len(vector) == 384:
        db.execute(
            text(
                "UPDATE career_memory SET vector_embedding=CAST(:v AS vector) WHERE id=:id AND user_id=:uid"
            ),
            {"v": json.dumps(vector), "id": memory.id, "uid": user_id},
        )
    return memory


def process_resume(db, user_id, resume_id):
    resume = owned(db, m.Resume, resume_id, user_id)
    analysis = analyze_resume(resume.text)
    resume.analysis = analysis
    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user_id))
    extracted = analysis["profile"]
    # Merge exact excerpts; users can correct parsed fields on the profile page.
    if extracted["name"]:
        profile.name = extracted["name"]
    for key in ["education", "experience", "projects", "certifications"]:
        setattr(profile, key, list(dict.fromkeys(getattr(profile, key) + extracted[key])))
    for item in analysis["skills"]:
        skill = ensure_skill(db, item["name"])
        cs = db.scalar(
            select(m.CandidateSkill).where(
                m.CandidateSkill.user_id == user_id, m.CandidateSkill.skill_id == skill.id
            )
        )
        if not cs:
            cs = m.CandidateSkill(
                user_id=user_id, skill_id=skill.id, status=item["status"], evidence=item["evidence"]
            )
            db.add(cs)
        else:
            if cs.status == "claimed" and item["status"] == "partial":
                cs.status = "partial"
            cs.evidence = list({e["text"]: e for e in (cs.evidence + item["evidence"])}.values())[:20]
    remember(db, user_id, "resume", resume.text[:20000], {"resume_id": resume_id})
    return {
        "resume_id": resume_id,
        "quality": analysis["quality"],
        "skills_extracted": len(analysis["skills"]),
        "inference": analysis["inference"],
    }


def import_job(db, user_id, body: JobInput, source="Manual import"):
    fingerprint = hashlib.sha256(
        f"{body.company.lower().strip()}|{body.title.lower().strip()}|{body.location.lower().strip()}|{body.description.strip()}".encode()
    ).hexdigest()
    existing = db.scalar(select(m.Job).where(m.Job.user_id == user_id, m.Job.fingerprint == fingerprint))
    if existing:
        return existing, False
    company = db.scalar(select(m.Company).where(m.Company.name == body.company))
    if not company:
        from sqlalchemy.exc import IntegrityError

        try:
            with db.begin_nested():
                company = m.Company(name=body.company)
                db.add(company)
                db.flush()
        except IntegrityError:
            company = db.scalar(select(m.Company).where(m.Company.name == body.company))
    job = m.Job(
        user_id=user_id,
        company_id=company.id,
        fingerprint=fingerprint,
        source=source,
        **body.model_dump(exclude={"required_skills", "preferred_skills"}),
    )
    db.add(job)
    db.flush()
    if body.required_skills or body.preferred_skills:
        required, preferred = body.required_skills, body.preferred_skills
    else:
        required, preferred = infer_job_requirements(body.description)
    seen = set()
    for name, mandatory in [(x, True) for x in required] + [(x, False) for x in preferred]:
        if not name.strip():
            continue
        skill = ensure_skill(db, name)
        if skill.id not in seen:
            db.add(m.JobSkill(job_id=job.id, skill_id=skill.id, required=mandatory))
            seen.add(skill.id)
    remember(db, user_id, "job", f"{job.title}\n{job.description[:16000]}", {"job_id": job.id})
    db.commit()
    return job, True


def job_requirements(db, job_id):
    return [
        {"name": skill.name, "skill_id": skill.id, "required": js.required}
        for js, skill in db.execute(
            select(m.JobSkill, m.Skill)
            .join(m.Skill, m.Skill.id == m.JobSkill.skill_id)
            .where(m.JobSkill.job_id == job_id)
        )
    ]


def match_job(db, user_id, job_id):
    job = owned(db, m.Job, job_id, user_id)
    profile = profile_data(db, user_id)
    result = score_match(
        profile,
        profile["preferences"],
        profile["target_roles"],
        profile["skills"],
        job,
        job_requirements(db, job_id),
    )
    match = db.scalar(select(m.JobMatch).where(m.JobMatch.user_id == user_id, m.JobMatch.job_id == job_id))
    if not match:
        match = m.JobMatch(user_id=user_id, job_id=job_id, score=result["score"], breakdown=result)
        db.add(match)
    else:
        match.score = result["score"]
        match.breakdown = result
    db.execute(delete(m.SkillGap).where(m.SkillGap.user_id == user_id, m.SkillGap.job_id == job_id))
    for skill in result["skills"]:
        if skill["status"] != "demonstrated":
            db.add(
                m.SkillGap(
                    user_id=user_id,
                    job_id=job_id,
                    skill_id=skill["skill_id"],
                    status=skill["status"],
                    priority="High" if skill["required"] else "Medium",
                    recommendation=f"Build a small {skill['name']} project, include tests and explain your design decisions. Submit evidence for review.",
                )
            )
    db.flush()
    return result


def job_data(db, job):
    match = db.scalar(
        select(m.JobMatch).where(m.JobMatch.job_id == job.id, m.JobMatch.user_id == job.user_id)
    )
    return {
        **serialize(job),
        "requirements": job_requirements(db, job.id),
        "match": match.breakdown if match else None,
    }


def gaps_data(db, user_id):
    return [
        {**serialize(gap), "name": skill.name, "job_title": job.title, "company": job.company}
        for gap, skill, job in db.execute(
            select(m.SkillGap, m.Skill, m.Job)
            .join(m.Skill, m.Skill.id == m.SkillGap.skill_id)
            .join(m.Job, m.Job.id == m.SkillGap.job_id)
            .where(m.SkillGap.user_id == user_id)
            .order_by(m.SkillGap.priority, m.SkillGap.created_at)
        )
    ]


RESOURCES = {
    "Python": ("Python tutorial", "https://docs.python.org/3/tutorial/"),
    "SQL": ("PostgreSQL tutorial", "https://www.postgresql.org/docs/current/tutorial.html"),
    "React": ("React Learn", "https://react.dev/learn"),
    "Docker": ("Docker containers learning path", "https://docs.docker.com/get-started/introduction/"),
    "Machine Learning": (
        "Google Machine Learning Crash Course",
        "https://developers.google.com/machine-learning/crash-course",
    ),
    "JavaScript": (
        "MDN Learn web development",
        "https://developer.mozilla.org/en-US/docs/Learn_web_development",
    ),
    "HTML": ("MDN Learn web development", "https://developer.mozilla.org/en-US/docs/Learn_web_development"),
    "CSS": ("MDN Learn web development", "https://developer.mozilla.org/en-US/docs/Learn_web_development"),
    "Git": ("GitHub Skills", "https://skills.github.com/"),
}


def create_roadmap(db, user_id, job_id=None):
    if job_id:
        owned(db, m.Job, job_id, user_id)
    gaps = [g for g in gaps_data(db, user_id) if not job_id or g["job_id"] == job_id]
    if not gaps:
        raise HTTPException(
            422, "Import and analyze a job first so your roadmap addresses real requirements."
        )
    roadmap = db.scalar(
        select(m.Roadmap)
        .where(m.Roadmap.user_id == user_id, m.Roadmap.job_id == job_id)
        .order_by(m.Roadmap.created_at.desc())
    )
    if not roadmap:
        roadmap = m.Roadmap(user_id=user_id, job_id=job_id, title="Your evidence-building roadmap")
        db.add(roadmap)
        db.flush()
    existing = set(
        db.scalars(select(m.LearningModule.skill_id).where(m.LearningModule.roadmap_id == roadmap.id))
    )
    profile = profile_data(db, user_id)
    budget = profile["preferences"]["hours_per_week"]
    ordered = sorted(gaps, key=lambda g: (g["priority"] != "High", g["status"] != "missing", g["name"]))
    added = 0
    for gap in ordered:
        if len(existing) >= 40:
            break
        if gap["skill_id"] in existing:
            continue
        title, url = RESOURCES.get(
            gap["name"], ("Developer Roadmaps — find the relevant topic", "https://roadmap.sh/")
        )
        module = m.LearningModule(
            user_id=user_id,
            roadmap_id=roadmap.id,
            skill_id=gap["skill_id"],
            week=1 + math.floor(len(existing) * 4 / budget),
            objective=f"Explain and apply {gap['name']} to a problem relevant to {gap['job_title']}.",
            prerequisites=["Basic programming fundamentals"]
            if gap["name"] not in ["Communication", "Leadership", "Collaboration"]
            else [],
            resources=[
                {
                    "title": title,
                    "url": url,
                    "verified_on": "2026-12-10",
                    "specific": gap["name"] in RESOURCES,
                }
            ],
            exercise=f"Create a small reproducible project using {gap['name']}. Include setup instructions, a test, and a short explanation of tradeoffs.",
            hours=4,
            criteria="Submit a project URL or detailed implementation notes, a test result, and an explanation. Self-reported completion adds partial evidence; it does not certify mastery.",
            quiz={
                "question": f"Describe a practical use of {gap['name']}, a tradeoff you considered, and how you tested your result.",
                "concepts": ["use", "tradeoff", "test"],
            },
        )
        db.add(module)
        existing.add(gap["skill_id"])
        added += 1
    db.flush()
    # Replan unfinished work when gaps, interview feedback or available study hours change.
    interview = db.scalar(
        select(m.InterviewSession)
        .where(m.InterviewSession.user_id == user_id, m.InterviewSession.status == "completed")
        .order_by(m.InterviewSession.updated_at.desc())
    )
    review = (
        {canonical(name) for name in interview.evaluation.get("review_skills", [])} if interview else set()
    )
    rank = {
        gap["skill_id"]: (
            gap["priority"] != "High",
            gap["status"] != "missing",
            gap["name"] not in review,
            index,
        )
        for index, gap in enumerate(ordered)
    }
    modules = list(
        db.scalars(
            select(m.LearningModule).where(
                m.LearningModule.roadmap_id == roadmap.id, m.LearningModule.user_id == user_id
            )
        )
    )
    completed = set(
        db.scalars(
            select(m.LearningProgress.module_id).where(
                m.LearningProgress.user_id == user_id, m.LearningProgress.completed.is_(True)
            )
        )
    )
    pending = sorted(
        [module for module in modules if module.id not in completed],
        key=lambda module: rank.get(module.skill_id, (True, True, True, 999)),
    )
    week, used = 1, 0
    for module in pending:
        if used and used + module.hours > budget:
            week, used = week + 1, 0
        module.week = week
        if module.hours >= budget:
            week += math.ceil(module.hours / budget)
            used = 0
        else:
            used += module.hours
    remember(
        db,
        user_id,
        "learning",
        f"Roadmap with {len(existing)} modules; {budget} hours/week.",
        {"roadmap_id": roadmap.id},
    )
    db.flush()
    return {"roadmap_id": roadmap.id, "modules_added": added}


def roadmap_data(db, user_id):
    result = []
    for roadmap in db.scalars(
        select(m.Roadmap).where(m.Roadmap.user_id == user_id).order_by(m.Roadmap.created_at.desc())
    ):
        modules = []
        for module, skill in db.execute(
            select(m.LearningModule, m.Skill)
            .join(m.Skill, m.Skill.id == m.LearningModule.skill_id)
            .where(m.LearningModule.roadmap_id == roadmap.id, m.LearningModule.user_id == user_id)
            .order_by(m.LearningModule.week, m.LearningModule.created_at)
        ):
            progress = db.scalar(
                select(m.LearningProgress).where(
                    m.LearningProgress.user_id == user_id, m.LearningProgress.module_id == module.id
                )
            )
            modules.append(
                {
                    **serialize(module),
                    "skill": skill.name,
                    "progress": serialize(progress) if progress else None,
                }
            )
        result.append({**serialize(roadmap), "modules": modules})
    return result


def update_progress(db, user_id, module_id, body):
    module = owned(db, m.LearningModule, module_id, user_id)
    if body.completed and (len(body.evidence.strip()) < 20 or len(body.quiz_answer.strip().split()) < 12):
        raise HTTPException(
            422,
            "Add at least 20 characters of project evidence and a reflection of at least 12 words before completing this module.",
        )
    progress = db.scalar(
        select(m.LearningProgress).where(
            m.LearningProgress.user_id == user_id, m.LearningProgress.module_id == module_id
        )
    )
    if not progress:
        progress = m.LearningProgress(user_id=user_id, module_id=module_id)
        db.add(progress)
    progress.completed = body.completed
    progress.evidence = body.evidence
    progress.assessment = {
        "reflection": body.quiz_answer,
        "review": "Self-reported evidence; not independently verified",
        "word_count": len(body.quiz_answer.split()),
    }
    cs = db.scalar(
        select(m.CandidateSkill).where(
            m.CandidateSkill.user_id == user_id, m.CandidateSkill.skill_id == module.skill_id
        )
    )
    if not cs:
        cs = m.CandidateSkill(user_id=user_id, skill_id=module.skill_id, status="claimed", evidence=[])
        db.add(cs)
    previous = [e for e in cs.evidence if e.get("module_id") != module_id]
    cs.evidence = previous + (
        [
            {
                "text": body.evidence,
                "source": "learning",
                "module_id": module_id,
                "verification": "self-reported",
            }
        ]
        if body.completed
        else []
    )
    cs.status = (
        "partial"
        if any(e.get("source") == "learning" or e.get("contextual") is True for e in cs.evidence)
        else "claimed"
    )
    db.flush()
    return serialize(progress)


def optimize_resume(db, user_id, resume_id, job_id):
    resume = owned(db, m.Resume, resume_id, user_id)
    job = owned(db, m.Job, job_id, user_id)
    match = match_job(db, user_id, job_id)
    suggestions = [
        f"Emphasize existing evidence for {name}; preserve factual wording." for name in match["matched"]
    ]
    suggestions += [
        f"Do not claim {name} until you have supporting experience or project evidence."
        for name in match["missing"]
    ]
    profile = profile_data(db, user_id)
    # Build an editable resume from saved facts; keep coaching notes out of the exported resume.
    import re

    contacts = list(
        dict.fromkeys(re.findall(r"[\w.+-]+@[\w.-]+\.[a-zA-Z]{2,}|https?://[^\s<>]+", resume.text))
    )
    sections = [profile["name"], profile["headline"], " · ".join(contacts), f"TARGET ROLE\n{job.title}"]
    if profile["summary"]:
        sections.append("PROFILE\n" + profile["summary"])
    aligned = [
        name
        for name in match["matched"]
        if any(canonical(s["name"]) == canonical(name) for s in profile["skills"])
    ]
    if aligned:
        sections.append("RELEVANT SKILLS\n" + " · ".join(aligned))
    order = (
        ["experience", "projects", "education", "certifications"]
        if profile["experience_years"]
        else ["projects", "experience", "education", "certifications"]
    )
    for key in order:
        if profile[key]:
            sections.append(key.upper() + "\n" + "\n".join(profile[key]))
    content = "\n\n".join(part for part in sections if part.strip())
    if not any(profile[key] for key in ["education", "experience", "projects"]):
        content = resume.text
    suggestions.append(
        "Review section grouping and formatting before submitting. This version uses only saved profile facts; skills remain self-reported."
    )
    version = m.ResumeVersion(
        user_id=user_id, resume_id=resume_id, job_id=job_id, content=content, suggestions=suggestions
    )
    db.add(version)
    db.flush()
    return serialize(version)


def prepare_application(db, user_id, application_id):
    application = owned(db, m.Application, application_id, user_id)
    job = owned(db, m.Job, application.job_id, user_id)
    profile = profile_data(db, user_id)
    match = match_job(db, user_id, job.id)
    evidence = [e["text"] for item in match["skills"] for e in item["evidence"]][:3]
    supporting = (
        "\n".join("- " + x for x in dict.fromkeys(evidence))
        or profile["summary"]
        or "I would welcome an opportunity to discuss my background and learn more about the role."
    )
    materials = {
        "cover_letter": f"Dear {job.company} hiring team,\n\nI am interested in the {job.title} position.\n\n{supporting}\n\nI would appreciate the opportunity to discuss the position and your team's priorities.\n\nThank you for your consideration.\n{profile['name']}",
        "recruiter_email": f"Subject: Interest in {job.title}\n\nHello,\n\nI am interested in the {job.title} opportunity at {job.company}.\n\n{supporting}\n\nPlease let me know if there is a suitable next step to discuss this opportunity.\n\nRegards,\n{profile['name']}",
        "review_note": "Editable draft assembled from your saved evidence. Review all wording before exporting. Nothing has been sent.",
    }
    # Preserve user edits when a workflow is retried.
    if not application.materials:
        application.materials = materials
    remember(
        db,
        user_id,
        "application",
        f"{job.title} at {job.company}: materials ready for human review.",
        {"application_id": application.id},
    )
    return {"application_id": application.id, "approval": "human_review_required", "sent": False}


def readiness(db, user_id):
    profile = profile_data(db, user_id)
    from .matching import EVIDENCE_CREDIT

    skills = profile["skills"]
    resumes = db.scalars(select(m.Resume).where(m.Resume.user_id == user_id)).all()
    sessions = db.scalars(
        select(m.InterviewSession).where(
            m.InterviewSession.user_id == user_id, m.InterviewSession.status == "completed"
        )
    ).all()
    matches = list(db.scalars(select(m.JobMatch.score).where(m.JobMatch.user_id == user_id)))
    components = [
        {
            "name": "Technical skills",
            "score": round(100 * sum(EVIDENCE_CREDIT.get(x["status"], 0) for x in skills) / len(skills))
            if skills
            else 0,
            "explanation": f"{len(skills)} skills; average evidence credit (claimed 40%, partial 70%, demonstrated 100%).",
        },
        {
            "name": "Project evidence",
            "score": min(100, len(profile["projects"]) * 25),
            "explanation": f"{len(profile['projects'])} self-reported project entries × 25, capped at 100. Review quality separately.",
        },
        {
            "name": "Resume quality",
            "score": max([r.analysis.get("quality", 0) for r in resumes] or [0]),
            "explanation": "Best resume score: seven explicit document checks, equally weighted.",
        },
        {
            "name": "Relevant experience",
            "score": min(100, round(profile["experience_years"] / 3 * 100)),
            "explanation": f"{profile['experience_years']:g} self-reported years / 3-year reference, capped at 100.",
        },
        {
            "name": "Interview preparation",
            "score": round(sum(s.evaluation.get("score", 0) for s in sessions) / len(sessions))
            if sessions
            else 0,
            "explanation": f"Average practice rubric across {len(sessions)} completed sessions; subjective preparation indicator.",
        },
        {
            "name": "Target role alignment",
            "score": round(sum(matches) / len(matches)) if matches else 0,
            "explanation": f"Average explainable compatibility across {len(matches)} analyzed jobs.",
        },
    ]
    fields = [
        bool(profile[k])
        for k in [
            "name",
            "headline",
            "location",
            "summary",
            "education",
            "projects",
            "target_roles",
            "skills",
        ]
    ]
    return {
        "score": round(sum(x["score"] for x in components) / len(components)),
        "components": components,
        "profile_completion": round(sum(fields) / len(fields) * 100),
        "note": "Equal-weight preparation index, not a hiring prediction. Self-reported evidence is not independently verified.",
    }
