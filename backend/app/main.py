import hashlib
import logging
import threading
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models as m
from . import schemas as s
from .config import DATA_DIR
from .db import get_db
from .security import (
    DUMMY_PASSWORD_HASH,
    check_password,
    current_user,
    hash_password,
    issue_tokens,
    rotate_refresh,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("careerpilot")


@asynccontextmanager
async def lifespan(app):
    from pathlib import Path

    cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "migrations"))
    command.upgrade(cfg, "head")
    from .workflows import recover_workflows

    recover_workflows()
    yield


app = FastAPI(
    title="CareerPilot AI",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
    redoc_url=None,
)
import os  # noqa: E402

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)
_requests = defaultdict(deque)
_lock = threading.Lock()


@app.middleware("http")
async def request_guard(request: Request, call_next):
    # Bound process-local limiter; deployment proxy should enforce a shared limit too.
    if (
        request.headers.get("content-length", "0").isdigit()
        and int(request.headers.get("content-length", "0")) > 11 * 1024 * 1024
    ):
        return JSONResponse({"error": {"code": 413, "message": "Request exceeds 10 MB upload limit"}}, 413)
    host = request.client.host if request.client else "unknown"
    # Only enable this behind the private Compose proxy, which overwrites X-Real-IP.
    if os.getenv("TRUST_PROXY", "false") == "true":
        host = request.headers.get("x-real-ip", host)
    auth_path = request.url.path in ["/api/auth/login", "/api/auth/register"]
    key = (host, "auth" if auth_path else "api")
    from .limits import shared_limit

    over_shared_limit = await shared_limit(host, key[1], 15 if auth_path else 240)
    if over_shared_limit:
        return JSONResponse(
            {"error": {"code": 429, "message": "Too many requests. Try again in a minute."}},
            429,
            headers={"Retry-After": "60"},
        )
    with _lock:
        current = time.monotonic()
        # Evict expired keys as well as expired requests to bound memory.
        for old_key in list(_requests):
            if not _requests[old_key] or _requests[old_key][-1] < current - 60:
                del _requests[old_key]
        q = _requests[key]
        while q and q[0] < current - 60:
            q.popleft()
        if len(q) >= (15 if auth_path else 240):
            return JSONResponse(
                {"error": {"code": 429, "message": "Too many requests. Try again in a minute."}},
                429,
                headers={"Retry-After": "60"},
            )
        q.append(current)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(HTTPException)
async def http_error(request, exc):
    return JSONResponse({"error": {"code": exc.status_code, "message": exc.detail}}, exc.status_code)


@app.exception_handler(RequestValidationError)
async def validation_error(request, exc):
    return JSONResponse(
        {
            "error": {
                "code": 422,
                "message": "; ".join(f"{'.'.join(map(str, e['loc'][1:]))}: {e['msg']}" for e in exc.errors()),
            }
        },
        422,
    )


@app.exception_handler(Exception)
async def server_error(request, exc):
    logger.error("Request failed: %s (%s)", request.url.path, type(exc).__name__)
    return JSONResponse(
        {"error": {"code": 500, "message": "The request could not be completed. Please retry."}}, 500
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "CareerPilot AI"}


@app.post("/api/auth/register", status_code=201)
def register(body: s.Register, response: Response, db: Session = Depends(get_db)):
    user = m.User(
        email=body.email.strip().lower(), name=body.name.strip(), password_hash=hash_password(body.password)
    )
    db.add(user)
    try:
        db.flush()
        db.add_all([m.Profile(user_id=user.id, name=user.name), m.Preference(user_id=user.id)])
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with that email already exists")
    return issue_tokens(db, user, response)


@app.post("/api/auth/login")
def login(body: s.Login, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(m.User).where(m.User.email == body.email.strip().lower()))
    # Run the hash even for unknown users to reduce timing differences.
    valid = check_password(body.password, user.password_hash if user else DUMMY_PASSWORD_HASH)
    if not user or not valid:
        raise HTTPException(401, "Email or password is incorrect")
    return issue_tokens(db, user, response)


@app.post("/api/auth/refresh")
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    return rotate_refresh(db, request, response)


@app.post("/api/auth/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token_hash = hashlib.sha256(request.cookies.get("refresh_token", "").encode()).hexdigest()
    db.execute(delete(m.RefreshToken).where(m.RefreshToken.token_hash == token_hash))
    db.commit()
    response.delete_cookie("refresh_token", path="/api/auth")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: m.User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email}


@app.delete("/api/auth/me")
def delete_account(response: Response, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    # Share a workflow lock so a running agent cannot recreate deleted user state.
    from .workflows import delete_user_checkpoints, user_lock

    with user_lock(user.id):
        delete_user_checkpoints(user.id)
        files = db.scalars(select(m.Resume).where(m.Resume.user_id == user.id)).all()
        for resume in files:
            path = (DATA_DIR / "uploads" / resume.storage_path).resolve()
            if path.is_relative_to((DATA_DIR / "uploads").resolve()):
                path.unlink(missing_ok=True)
        db.execute(delete(m.User).where(m.User.id == user.id))
        db.commit()
    response.delete_cookie("refresh_token", path="/api/auth")
    return {"ok": True}


@app.get("/api/profile")
def get_profile(user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    from .services import profile_data

    return profile_data(db, user.id)


@app.put("/api/profile")
def update_profile(body: s.ProfileInput, user: m.User = Depends(current_user), db: Session = Depends(get_db)):
    from .services import ensure_skill, profile_data
    from .workflows import enqueue

    profile = db.scalar(select(m.Profile).where(m.Profile.user_id == user.id))
    for key in [
        "name",
        "headline",
        "location",
        "summary",
        "experience_years",
        "education",
        "experience",
        "projects",
        "certifications",
    ]:
        setattr(profile, key, getattr(body, key))
    pref = db.scalar(select(m.Preference).where(m.Preference.user_id == user.id))
    for key in ["locations", "remote", "hours_per_week"]:
        setattr(pref, key, getattr(body, key))
    if body.weights:
        pref.weights = body.weights
    db.execute(delete(m.TargetRole).where(m.TargetRole.user_id == user.id))
    db.add_all(
        [
            m.TargetRole(user_id=user.id, title=title.strip()[:160])
            for title in dict.fromkeys(body.target_roles)
            if title.strip()
        ]
    )
    existing = {
        x.skill_id: x for x in db.scalars(select(m.CandidateSkill).where(m.CandidateSkill.user_id == user.id))
    }
    requested = set()
    for name in body.skills:
        if not name.strip():
            continue
        skill = ensure_skill(db, name)
        requested.add(skill.id)
        if skill.id not in existing:
            db.add(m.CandidateSkill(user_id=user.id, skill_id=skill.id, status="claimed", evidence=[]))
    for skill_id, record in existing.items():
        if skill_id not in requested:
            db.delete(record)
    db.commit()
    run = enqueue(db, user.id, "profile_updated", {})
    result = profile_data(db, user.id)
    result["workflow_id"] = run.id
    return result


from .routes import router  # noqa: E402

app.include_router(router)
