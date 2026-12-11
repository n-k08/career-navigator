"""Durable conditional LangGraph workflows. Every node has an idempotent database boundary."""

import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy
from sqlalchemy import select
from sqlalchemy.exc import OperationalError

from . import models as m
from .config import DATA_DIR, DATABASE_URL
from .db import SessionLocal

logger = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="careerpilot")
_locks = {}
_locks_guard = threading.Lock()
_pending = set()


def user_lock(user_id):
    with _locks_guard:
        return _locks.setdefault(user_id, threading.RLock())


class CareerState(TypedDict):
    user_id: str
    run_id: str
    trigger: str
    payload: dict
    plan: list[str]
    done: list[str]
    results: dict


PLANS = {
    "resume_uploaded": ["resume", "skill_gap", "learning"],
    "job_imported": ["discovery", "skill_gap", "learning"],
    "profile_updated": ["skill_gap", "learning"],
    "learning_updated": ["skill_gap", "learning"],
    "interview_completed": ["interview", "learning"],
    "application_prepared": ["application"],
}


@contextmanager
def checkpointer():
    if DATABASE_URL.startswith("postgresql"):
        from langgraph.checkpoint.postgres import PostgresSaver

        with PostgresSaver.from_conn_string(
            DATABASE_URL.replace("postgresql+psycopg://", "postgresql://")
        ) as saver:
            saver.setup()
            yield saver
    else:
        from langgraph.checkpoint.sqlite import SqliteSaver

        with SqliteSaver.from_conn_string(str(DATA_DIR / "checkpoints.sqlite")) as saver:
            yield saver


def execute_node(name, state):
    from . import services as svc

    with SessionLocal() as db:
        run = db.get(m.AgentRun, state["run_id"])
        if not run or not db.get(m.User, state["user_id"]):
            raise ValueError("Workflow owner no longer exists")
        # DB side effects and done markers commit together, protecting crash recovery.
        previous = run.state.get("results", {})
        if name in previous:
            return {
                "done": list(dict.fromkeys(state["done"] + [name])),
                "results": {**state["results"], name: previous[name]},
            }
        uid = state["user_id"]
        entity_id = state["payload"].get("entity_id")
        if name == "resume":
            result = svc.process_resume(db, uid, entity_id)
        elif name == "discovery":
            job = svc.owned(db, m.Job, entity_id, uid)
            result = {
                "job_id": job.id,
                "source": job.source,
                "deduplicated": True,
                "requirements": len(svc.job_requirements(db, job.id)),
            }
        elif name == "skill_gap":
            jobs = list(db.scalars(select(m.Job.id).where(m.Job.user_id == uid)))
            if state["trigger"] == "job_imported":
                jobs = [entity_id]
            for job_id in jobs:
                svc.match_job(db, uid, job_id)
            result = {"jobs_analyzed": len(jobs), "gaps": len(svc.gaps_data(db, uid))}
        elif name == "learning":
            if svc.gaps_data(db, uid):
                result = svc.create_roadmap(db, uid)
            else:
                result = {"skipped": "No skill gaps identified; import a job to generate a roadmap."}
        elif name == "interview":
            session = svc.owned(db, m.InterviewSession, entity_id, uid)
            result = {"session_id": session.id, "evaluation": session.evaluation}
            # Add a notification grounded in stored feedback, never a fabricated skill judgment.
            if session.evaluation.get("review_skills"):
                db.add(
                    m.Notification(
                        user_id=uid,
                        message="Interview preparation: review "
                        + ", ".join(session.evaluation["review_skills"]),
                    )
                )
        elif name == "application":
            result = svc.prepare_application(db, uid, entity_id)
        else:
            raise ValueError("Unknown agent")
        run.events = run.events + [
            {"agent": name, "status": "completed", "time": m.now().isoformat(), "summary": result}
        ]
        run.state = {"results": {**previous, name: result}}
        svc.remember(db, uid, "workflow", f"{name}: {result}", {"run_id": run.id, "agent": name})
        db.commit()
        return {
            "done": list(dict.fromkeys(state["done"] + [name])),
            "results": {**state["results"], name: result},
        }


def graph(saver):
    builder = StateGraph(CareerState)

    def route(state):
        return next((name for name in state["plan"] if name not in state["done"]), END)

    for name in ["resume", "discovery", "skill_gap", "learning", "interview", "application"]:
        builder.add_node(
            name,
            lambda state, agent=name: execute_node(agent, state),
            retry_policy=RetryPolicy(
                max_attempts=2, initial_interval=0.3, retry_on=(OperationalError, TimeoutError)
            ),
        )
        builder.add_conditional_edges(name, route)
    builder.add_conditional_edges(START, route)
    return builder.compile(checkpointer=saver)


def run_workflow(run_id):
    try:
        with SessionLocal() as db:
            run = db.get(m.AgentRun, run_id)
            if not run:
                return
            uid = run.user_id
        with user_lock(uid):
            with SessionLocal() as db:
                run = db.get(m.AgentRun, run_id)
                if not run or run.status == "completed":
                    return
                run.status = "running"
                db.commit()
                state = CareerState(
                    user_id=uid,
                    run_id=run.id,
                    trigger=run.trigger,
                    payload=run.payload,
                    plan=PLANS[run.trigger],
                    done=[],
                    results={},
                )
            with checkpointer() as saver:
                app = graph(saver)
                config = {"configurable": {"thread_id": f"{uid}:{run_id}"}, "recursion_limit": 12}
                snapshot = app.get_state(config)
                result = app.invoke(None if snapshot.next else state, config)
            with SessionLocal() as db:
                run = db.get(m.AgentRun, run_id)
                if run:
                    run.status = "completed"
                    run.state = result
                    run.error = None
                    db.commit()
    except Exception as exc:
        logger.error("Workflow %s failed (%s)", run_id, type(exc).__name__)
        with SessionLocal() as db:
            run = db.get(m.AgentRun, run_id)
            if run:
                run.status = "failed"
                run.error = getattr(exc, "detail", "Workflow interrupted. Review your input and retry.")
                db.commit()
    finally:
        with _locks_guard:
            _pending.discard(run_id)


def submit(run_id):
    with _locks_guard:
        if run_id in _pending:
            return
        _pending.add(run_id)
    _pool.submit(run_workflow, run_id)


def enqueue(db, user_id, trigger, payload):
    run = m.AgentRun(user_id=user_id, trigger=trigger, payload=payload, status="queued", events=[], state={})
    db.add(run)
    db.commit()
    submit(run.id)
    return run


def recover_workflows():
    with SessionLocal() as db:
        for run_id in db.scalars(select(m.AgentRun.id).where(m.AgentRun.status.in_(["queued", "running"]))):
            submit(run_id)


def delete_user_checkpoints(user_id):
    with SessionLocal() as db, checkpointer() as saver:
        for run_id in db.scalars(select(m.AgentRun.id).where(m.AgentRun.user_id == user_id)):
            saver.delete_thread(f"{user_id}:{run_id}")
