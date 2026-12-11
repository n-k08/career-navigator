import io
import time
from types import SimpleNamespace

from docx import Document
from sqlalchemy import select

from app.db import SessionLocal
from app.intelligence import analyze_resume, extract_skills, infer_job_requirements
from app.matching import score_match
from app.models import AgentRun, CareerMemory, Job, User
from app.workflows import run_workflow


def document_bytes():
    doc = Document()
    for line in [
        "Avery Candidate",
        "avery@example.com",
        "Education",
        "BSc Computer Science, Example University",
        "Projects",
        "Built a Python REST API with SQL queries and tested error handling.",
        "Experience",
        "Developed a Python script for a student research project.",
        "Skills",
        "Python, SQL, Git",
    ]:
        doc.add_paragraph(line)
    stream = io.BytesIO()
    doc.save(stream)
    return stream.getvalue()


def wait_for_run(client, headers, run_id):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        result = client.get("/api/agents/workflow/" + run_id, headers=headers)
        assert result.status_code == 200, result.text
        run = result.json()
        if run["status"] in ["completed", "failed"]:
            assert run["status"] == "completed", run
            return run
        time.sleep(.5)
    raise AssertionError('Workflow exceeded 90 seconds')


def test_resume_parsing_and_honest_skills(client, account):
    headers = account["headers"]
    original_bytes = document_bytes()
    upload = client.post(
        "/api/resumes/upload",
        headers=headers,
        files={
            "file": (
                "resume.docx",
                original_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert upload.status_code == 201, upload.text
    run = wait_for_run(client, headers, upload.json()["workflow_id"])
    assert [e["agent"] for e in run["events"]] == ["resume", "skill_gap", "learning"]
    profile = client.get("/api/profile", headers=headers).json()
    assert profile["name"] == "Avery Candidate"
    assert profile["projects"] == ["Built a Python REST API with SQL queries and tested error handling."]
    assert all(s["status"] in ["claimed", "partial"] for s in profile["skills"])
    target = client.post(
        "/api/jobs/import",
        headers=headers,
        json={
            "title": "Python Engineer",
            "company": "Synthetic Resume Review Employer",
            "description": "Develop Python applications and deploy services with Docker containers.",
            "required_skills": ["Python", "Docker"],
        },
    ).json()
    wait_for_run(client, headers, target["workflow_id"])
    tailored = client.post(
        f"/api/resumes/{upload.json()['id']}/optimize", headers=headers, json={"job_id": target["id"]}
    )
    assert tailored.status_code == 200
    assert "TARGET ROLE\nPython Engineer" in tailored.json()["content"]
    assert "Docker" not in tailored.json()["content"]
    assert any("Docker" in hint for hint in tailored.json()["suggestions"])
    tracked = client.post("/api/applications", headers=headers, json={"job_id": target["id"]}).json()
    linked = client.put(
        "/api/applications/" + tracked["id"],
        headers=headers,
        json={"resume_version_id": tailored.json()["id"]},
    )
    assert linked.json()["resume_version_id"] == tailored.json()["id"]
    original = client.get(f"/api/resumes/{upload.json()['id']}/file", headers=headers)
    assert original.status_code == 200 and original.content == original_bytes
    assert (
        client.post(
            "/api/resumes/upload", headers=headers, files={"file": ("fake.pdf", b"not actually a PDF")}
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/resumes/upload", headers=headers, files={"file": ("resume.exe", b"%PDF- invalid")}
        ).status_code
        == 422
    )


def test_skill_aliases_and_weighted_matching():
    required, preferred = infer_job_requirements("Required: Python and SQL.\nPreferred: Docker and AWS.")
    assert set(required) == {"Python", "SQL"}
    assert set(preferred) == {"Docker", "AWS"}
    assert {"Docker", "Machine Learning", "Pandas", "REST APIs"} <= set(
        extract_skills("Containerization with scikit-learn, data manipulation and backend integration.")
    )
    analysis = analyze_resume(
        "Alex Candidate\nalex@example.com\nSkills\nPython\nProjects\nBuilt a Python project with a test."
    )
    assert analysis["skills"][0]["status"] == "partial"
    result = score_match(
        {"experience_years": 0, "education": []},
        {
            "weights": {
                "required": 1,
                "preferred": 0,
                "experience": 0,
                "education": 0,
                "location": 0,
                "role": 0,
            },
            "locations": [],
            "remote": False,
        },
        [],
        [{"name": "Python", "status": "claimed", "evidence": []}],
        SimpleNamespace(title="Developer", min_experience=0, education="", location="Remote"),
        [{"name": "Python", "required": True}, {"name": "Docker", "required": True}],
    )
    assert result["score"] == 20
    assert result["missing"] == ["Docker"]
    assert result["skills"][0]["credit"] == 0.4


def test_full_job_learning_interview_application_flow(client, account):
    h = account["headers"]
    client.put(
        "/api/profile",
        headers=h,
        json={
            "name": "Test Candidate",
            "skills": ["Python"],
            "target_roles": ["Backend Developer"],
            "experience_years": 1,
        },
    )
    body = {
        "title": "Backend Developer",
        "company": "A Real User-Provided Employer",
        "location": "Remote",
        "description": "Build Python APIs and ship them with Docker. Write SQL queries and reliable tests.",
        "required_skills": ["Python", "Docker", "SQL"],
        "preferred_skills": ["Testing"],
        "min_experience": 2,
    }
    imported = client.post("/api/jobs/import", headers=h, json=body)
    assert imported.status_code == 201, imported.text
    job_id = imported.json()["id"]
    run = wait_for_run(client, h, imported.json()["workflow_id"])
    assert [e["agent"] for e in run["events"]] == ["discovery", "skill_gap", "learning"]
    duplicate = client.post("/api/jobs/import", headers=h, json=body).json()
    assert duplicate["id"] == job_id and duplicate["created"] is False
    job = client.get("/api/jobs/" + job_id, headers=h).json()
    assert "Docker" in job["match"]["missing"]
    assert job["match"]["components"]["experience"]["score"] == 50
    assert client.post(f"/api/jobs/{job_id}/save", headers=h).json()["saved"] is True
    assert client.get("/api/jobs?saved=true", headers=h).json()[0]["id"] == job_id
    roadmap = client.get("/api/learning/roadmap", headers=h).json()[0]
    module = next(m for m in roadmap["modules"] if m["skill"] == "Docker")
    assert (
        client.put(
            f"/api/learning/modules/{module['id']}/progress", headers=h, json={"completed": True}
        ).status_code
        == 422
    )
    complete = client.put(
        f"/api/learning/modules/{module['id']}/progress",
        headers=h,
        json={
            "completed": True,
            "evidence": "Built a Dockerized API and tested it locally, see my repository notes.",
            "quiz_answer": "I used Docker for reproducible deployment because dependency isolation matters and tested the container health endpoint.",
        },
    )
    assert complete.status_code == 200, complete.text
    assert complete.json()["completed"] is True
    assert (
        next(s for s in client.get("/api/skills", headers=h).json() if s["name"] == "Docker")["status"]
        == "partial"
    )
    session = client.post(
        "/api/interviews/start",
        headers=h,
        json={"role": "Backend Developer", "category": "Python", "difficulty": "Advanced"},
    ).json()
    assert client.post(f"/api/interviews/{session['id']}/evaluate", headers=h).status_code == 422
    for _ in range(6):
        session = client.get("/api/interviews/" + session["id"], headers=h).json()
        question = next((q for q in session["questions"] if not q["answer"]), None)
        if question is None:
            break
        response = client.post(
            f"/api/interviews/{session['id']}/answer",
            headers=h,
            json={
                "question_id": question["id"],
                "answer": "For example, I test a lazy generator for memory use during iteration. Because exceptions and timeout behavior matter, I test a shared mutable default and use None instead.",
            },
        )
        assert response.status_code == 200, response.text
        assert (
            next(q for q in response.json()["questions"] if q["id"] == question["id"])["feedback"]["rubric"][
                "method"
            ]
            == "deterministic fallback"
        )
    evaluation = client.post(f"/api/interviews/{session['id']}/evaluate", headers=h)
    assert evaluation.status_code == 200, evaluation.text
    application = client.post("/api/applications", headers=h, json={"job_id": job_id}).json()
    # Await the application workflow, preserving all earlier agent side effects.
    runs = client.get("/api/agents/activity", headers=h).json()
    application_run = next(r for r in runs if r["trigger"] == "application_prepared")
    wait_for_run(client, h, application_run["id"])
    changed = client.put(
        "/api/applications/" + application["id"],
        headers=h,
        json={"status": "Interview", "notes": "Prepare API examples.", "interview_at": "2027-01-02T10:30:00"},
    )
    assert changed.status_code == 200
    assert changed.json()["materials"]["cover_letter"]
    assert len(changed.json()["events"]) == 2
    event = client.post(
        f"/api/applications/{application['id']}/events", headers=h, json={"text": "Confirmed interview time."}
    )
    assert event.status_code == 200
    overview = client.get("/api/dashboard/overview", headers=h).json()
    assert overview["counts"]["jobs"] == 1 and overview["learning"]["completed"] == 1
    assert len(overview["readiness"]["components"]) == 6
    # Idempotent graph replay must not duplicate node events or learning modules.
    run_workflow(application_run["id"])
    assert len(client.get("/api/agents/workflow/" + application_run["id"], headers=h).json()["events"]) == 1
    # New ORM session proves important state is in the database, not a request cache.
    with SessionLocal() as db:
        assert db.get(Job, job_id).description == body["description"]
        assert db.scalars(select(CareerMemory).where(CareerMemory.user_id == account["user"]["id"])).first()


def test_cross_user_document_job_application_isolation(client, account):
    h = account["headers"]
    upload = client.post(
        "/api/resumes/upload", headers=h, files={"file": ("resume.docx", document_bytes())}
    ).json()
    wait_for_run(client, h, upload["workflow_id"])
    job = client.post(
        "/api/jobs/import",
        headers=h,
        json={
            "title": "Engineer",
            "company": "Employer",
            "description": "Develop Python applications and write SQL queries with tests.",
        },
    ).json()
    wait_for_run(client, h, job["workflow_id"])
    other = client.post(
        "/api/auth/register",
        json={
            "name": "Second Tenant",
            "email": "isolation-flow@example.com",
            "password": "StrongPassword42!",
        },
    ).json()
    h2 = {"Authorization": "Bearer " + other["access_token"]}
    for path in [
        f"/resumes/{upload['id']}",
        f"/resumes/{upload['id']}/file",
        f"/jobs/{job['id']}",
        f"/agents/workflow/{upload['workflow_id']}",
    ]:
        assert client.get("/api" + path, headers=h2).status_code == 404
    assert client.post(f"/api/jobs/{job['id']}/match", headers=h2).status_code == 404
    assert client.post("/api/applications", headers=h2, json={"job_id": job["id"]}).status_code == 404
    assert client.get("/api/jobs", headers=h2).json() == []
    assert client.delete("/api/auth/me", headers=h).status_code == 200
    with SessionLocal() as db:
        assert db.get(User, account["user"]["id"]) is None
        assert db.scalars(select(AgentRun).where(AgentRun.user_id == account["user"]["id"])).first() is None
    assert client.get("/api/profile", headers=h).status_code == 401
